from flask import Flask, render_template, request, jsonify
import time
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from modules.auth import load_token, refresh_access_token, authenticate
from modules.market import REGIONS, get_item_market_history, get_market_orders, summarize_orders
from modules.wallet import get_wallet_balance
from modules.miners import get_ore_market_prices, get_ore_static_list, get_ore_type_meta, get_type_volume
from modules.mer import get_mining_history, get_mer_status

app = Flask(__name__)
_raw_movers_cache = {}
_raw_grid_cache = {}
_raw_family_cache = {}
RAW_MOVER_TTL_SECONDS = 300
RAW_GRID_TTL_SECONDS = 300


def get_token():
    token = load_token()
    if token:
        return refresh_access_token(token)
    return authenticate()


def _region_lookup(name):
    lookup = {full.split(" (")[0]: (full, region_id) for full, region_id in REGIONS.items()}
    return lookup.get(name, lookup["Jita"])


def _build_raw_material_snapshot(ore, region_id, region_full, quantity=1000):
    history = get_item_market_history(ore["type_id"], region_id)
    orders = get_market_orders(ore["type_id"], region_id)
    summary = summarize_orders(orders, quantity=quantity) or {}

    depth_sell = summary.get("depth_sell")
    highest_buy = summary.get("highest_buy")

    current_buy_unit = None
    buy_1k_total = None

    if depth_sell and depth_sell.get("filled", 0) > 0:
        current_buy_unit = depth_sell.get("avg_price")
        if depth_sell.get("fully_filled"):
            buy_1k_total = depth_sell.get("total_return")
        else:
            filled = depth_sell.get("filled") or 0
            total_return = depth_sell.get("total_return") or 0
            current_buy_unit = (total_return / filled) if filled else current_buy_unit
    elif highest_buy is not None:
        current_buy_unit = highest_buy
        buy_1k_total = highest_buy * quantity

    previous_average = None
    traded_value = None
    if history:
        latest = history[-1]
        volume = latest.get("volume") or 0
        average = latest.get("average")
        if volume > 0 and average is not None:
            traded_value = round(volume * average, 2)
        if len(history) > 1:
            previous_average = history[-2].get("average")

    raw_volume = ore.get("volume") or get_type_volume(ore["type_id"]) or None
    price_per_m3 = round(current_buy_unit / raw_volume, 2) if current_buy_unit is not None and raw_volume else None
    day_over_day_pct = None
    if current_buy_unit is not None and previous_average is not None and previous_average > 0:
        day_over_day_pct = round(((current_buy_unit - previous_average) / previous_average) * 100, 2)

    return {
        "type_id": ore.get("type_id"),
        "family_name": ore.get("family_name"),
        "ore_name": ore.get("ore_name"),
        "variant": ore.get("variant"),
        "variant_label": ore.get("variant_label"),
        "region_name": region_full,
        "volume_m3_per_unit": raw_volume,
        "buy_1k_total": round(buy_1k_total, 2) if buy_1k_total is not None else None,
        "buy_unit_price": round(current_buy_unit, 2) if current_buy_unit is not None else None,
        "buy_m3_price": price_per_m3,
        "flow": traded_value,
        "day_over_day_pct": day_over_day_pct,
    }


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/wallet")
def wallet():
    token = get_token()
    balance = get_wallet_balance(token)
    if balance is None:
        return jsonify({"error": "Could not fetch wallet balance"})
    return jsonify({"balance": balance})


@app.route("/api/ore_static")
def ore_static():
    return jsonify({"ores": get_ore_static_list()})


@app.route("/api/miner_prices")
def miner_prices():
    return jsonify({"ores": get_ore_market_prices()})


@app.route("/api/mining_history")
def mining_history():
    try:
        months = int(request.args.get("months", "24"))
    except ValueError:
        months = 24
    return jsonify(get_mining_history(months=months))


@app.route("/api/mer_status")
def mer_status():
    return jsonify(get_mer_status())


@app.route("/api/ore_market_history")
def ore_market_history():
    type_id = request.args.get("type_id", "").strip()
    region_id = request.args.get("region_id", "").strip()
    if not type_id or not region_id:
        return jsonify({"error": "type_id and region_id are required"})
    try:
        type_id = int(type_id)
        region_id = int(region_id)
    except ValueError:
        return jsonify({"error": "Invalid type_id or region_id"})
    history = get_item_market_history(type_id, region_id)
    return jsonify({"history": history})


@app.route("/api/ore_type_meta")
def ore_type_meta():
    type_id = request.args.get("type_id", "").strip()
    if not type_id:
        return jsonify({"available": False, "error": "type_id is required"})
    try:
        type_id = int(type_id)
    except ValueError:
        return jsonify({"available": False, "error": "Invalid type_id"})
    return jsonify(get_ore_type_meta(type_id))


@app.route("/api/raw_material_movers")
def raw_material_movers():
    try:
        limit = int(request.args.get("limit", "12"))
    except ValueError:
        limit = 12
    limit = max(1, min(limit, 60))
    mode = request.args.get("mode", "family_top").strip().lower()
    form = request.args.get("form", "raw").strip().lower()
    if form not in {"raw", "compressed", "all"}:
        form = "all"

    region_name = request.args.get("region", "Jita").strip()
    region_lookup = {full.split(" (")[0]: (full, region_id) for full, region_id in REGIONS.items()}
    region_full, region_id = region_lookup.get(region_name, region_lookup["Jita"])

    now = time.time()
    cache_key = f"{region_full}:{mode}:{form}"
    cached = _raw_movers_cache.get(cache_key)
    if cached and now - cached["ts"] < RAW_MOVER_TTL_SECONDS:
        return jsonify({"region": region_full, "mode": mode, "form": form, "movers": cached["payload"][:limit]})

    # Intraday pace baseline using 48 fixed UTC half-hour ticks.
    # Tick index uses the most recently completed half-hour bucket:
    # 00:30 -> 1/48, 01:00 -> 2/48, ..., 23:30 -> 47/48.
    # We compare today's current totals against yesterday's close scaled by this ratio.
    now_utc = datetime.now(timezone.utc)
    seconds_since_midnight = (
        now_utc.hour * 3600 + now_utc.minute * 60 + now_utc.second
    )
    tick_count = 48
    tick_index = max(0, min(tick_count - 1, seconds_since_midnight // 1800))
    tick_ratio = tick_index / tick_count

    static_ores = [ore for ore in get_ore_static_list() if ore.get("type_id")]

    def build_mover(ore):
        family = ore.get("family_name")
        if not family:
            return None
        history = get_item_market_history(ore["type_id"], region_id)
        if not history:
            return None

        latest = history[-1]
        previous = history[-2] if len(history) > 1 else None
        latest_date_raw = latest.get("date")
        latest_is_today_utc = False
        if latest_date_raw:
            try:
                latest_is_today_utc = datetime.strptime(latest_date_raw, "%Y-%m-%d").date() == now_utc.date()
            except ValueError:
                latest_is_today_utc = False
        volume = latest.get("volume") or 0
        average_price = latest.get("average")
        if volume <= 0 or average_price is None:
            return None

        previous_volume = (previous or {}).get("volume") or 0
        previous_average = (previous or {}).get("average")
        traded_value = volume * average_price
        previous_traded_value = (previous_volume * previous_average) if previous_volume > 0 and previous_average is not None else None

        market_item_volume = get_type_volume(ore["type_id"]) or 0
        traded_m3 = (volume * market_item_volume) if market_item_volume > 0 else None

        def pct_change(current, prior):
            if prior is None or prior <= 0:
                return None
            return round(((current - prior) / prior) * 100, 2)

        def pct_change_paced(current, prior):
            if prior is None or prior <= 0:
                return None
            paced_prior = prior * tick_ratio
            if paced_prior <= 0:
                return None
            return round(((current - paced_prior) / paced_prior) * 100, 2)

        # Use paced comparisons only when latest row represents a same-day partial.
        # If latest row is already a closed daily candle (common ESI case), use normal DoD.
        pct_flow_vol = pct_change_paced if latest_is_today_utc else pct_change

        return {
            "type_id": ore.get("type_id"),
            "family_name": ore.get("family_name"),
            "ore_name": ore.get("ore_name"),
            "form": ore.get("variant"),
            "form_label": ore.get("variant_label"),
            "region_name": region_full,
            "market_item_volume": market_item_volume if market_item_volume > 0 else None,
            "date": latest.get("date"),
            "volume": volume,
            "traded_m3": round(traded_m3, 2) if traded_m3 is not None else None,
            "average_price": round(average_price, 2),
            "average_price_per_m3": round(average_price / market_item_volume, 2) if market_item_volume > 0 else None,
            "traded_value": round(traded_value, 2),
            "volume_change_pct": pct_flow_vol(volume, previous_volume),
            "traded_m3_change_pct": pct_flow_vol(traded_m3, (previous_volume * market_item_volume) if previous and market_item_volume > 0 else None) if traded_m3 is not None else None,
            "average_price_change_pct": pct_change(average_price, previous_average),
            "average_price_per_m3_change_pct": pct_change((average_price / market_item_volume) if market_item_volume > 0 else None, (previous_average / market_item_volume) if previous and previous_average is not None and market_item_volume > 0 else None) if market_item_volume > 0 else None,
            "traded_value_change_pct": pct_flow_vol(traded_value, previous_traded_value),
            "pace_tick_ratio": tick_ratio,
            "pace_tick_index": tick_index,
            "flow_vol_change_mode": "paced" if latest_is_today_utc else "daily_close",
        }

    selected = []
    if mode == "family_top":
        by_family = {}
        for ore in static_ores:
            family = ore.get("family_name")
            variant = ore.get("variant")
            if not family or not variant:
                continue
            if form != "all" and variant != form:
                continue
            by_family.setdefault(family, []).append(ore)
        selected = [ore for family_ores in by_family.values() for ore in family_ores]
    else:
        selected = static_ores

    movers = []
    with ThreadPoolExecutor(max_workers=16) as pool:
        future_map = {pool.submit(build_mover, ore): ore for ore in selected if ore.get("type_id")}
        for future in as_completed(future_map):
            try:
                row = future.result()
            except Exception:
                continue
            if row:
                movers.append(row)

    if mode == "family_top":
        top_by_family = {}
        for row in movers:
            family = row.get("family_name")
            if not family:
                continue
            current = top_by_family.get(family)
            if current is None or (row.get("traded_value") or 0) > (current.get("traded_value") or 0):
                top_by_family[family] = row
        movers = list(top_by_family.values())

    movers.sort(key=lambda item: (item["traded_value"], item["volume"]), reverse=True)
    _raw_movers_cache[cache_key] = {"ts": now, "payload": movers}
    return jsonify({"region": region_full, "mode": mode, "form": form, "movers": movers[:limit]})


@app.route("/api/raw_material_board")
def raw_material_board():
    region_name = request.args.get("region", "Jita").strip()
    region_full, region_id = _region_lookup(region_name)

    now = time.time()
    cached = _raw_grid_cache.get(region_full)
    if cached and now - cached["ts"] < RAW_GRID_TTL_SECONDS:
        return jsonify({"region": region_full, "cards": cached["payload"]})

    base_raw_ores = [
        ore for ore in get_ore_static_list()
        if ore.get("type_id")
        and ore.get("variant") == "raw"
        and ore.get("ore_name") == ore.get("family_name")
    ]

    cards = []
    with ThreadPoolExecutor(max_workers=10) as pool:
        future_map = {
            pool.submit(_build_raw_material_snapshot, ore, region_id, region_full): ore
            for ore in base_raw_ores
        }
        for future in as_completed(future_map):
            try:
                snapshot = future.result()
            except Exception:
                continue
            cards.append(snapshot)

    cards.sort(key=lambda item: item["family_name"])
    _raw_grid_cache[region_full] = {"ts": now, "payload": cards}
    return jsonify({"region": region_full, "cards": cards})


@app.route("/api/raw_material_family")
def raw_material_family():
    family = request.args.get("family", "").strip()
    region_name = request.args.get("region", "Jita").strip()
    mode = request.args.get("mode", "raw").strip()
    if mode not in {"raw", "compressed"}:
        mode = "raw"
    if not family:
        return jsonify({"error": "family is required"})

    region_full, region_id = _region_lookup(region_name)
    cache_key = f"{region_full}:{family}:{mode}"
    now = time.time()
    cached = _raw_family_cache.get(cache_key)
    if cached and now - cached["ts"] < RAW_GRID_TTL_SECONDS:
        return jsonify({"region": region_full, "family": family, "mode": mode, "variants": cached["payload"]})

    family_ores = [
        ore for ore in get_ore_static_list()
        if ore.get("type_id")
        and ore.get("family_name") == family
        and ore.get("variant") == mode
    ]

    variants = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        future_map = {
            pool.submit(_build_raw_material_snapshot, ore, region_id, region_full): ore
            for ore in family_ores
        }
        for future in as_completed(future_map):
            ore = future_map[future]
            try:
                snapshot = future.result()
            except Exception:
                continue
            snapshot["short_name"] = ore.get("ore_name")
            variants.append(snapshot)

    order_lookup = {ore.get("ore_name"): idx for idx, ore in enumerate(family_ores)}
    variants.sort(key=lambda item: order_lookup.get(item["ore_name"], 999))
    _raw_family_cache[cache_key] = {"ts": now, "payload": variants}
    return jsonify({"region": region_full, "family": family, "mode": mode, "variants": variants})


@app.route("/api/market_snapshot")
def market_snapshot():
    type_id = request.args.get("type_id", "").strip()
    region_id = request.args.get("region_id", "").strip()
    try:
        min_volume = int(request.args.get("min_volume", "1000"))
    except ValueError:
        min_volume = 1000
    min_volume = max(0, min_volume)
    if not type_id or not region_id:
        return jsonify({"error": "type_id and region_id are required"})
    try:
        type_id = int(type_id)
        region_id = int(region_id)
    except ValueError:
        return jsonify({"error": "Invalid type_id or region_id"})

    orders = get_market_orders(type_id, region_id)
    summary = summarize_orders(orders) or {}
    filtered = [o for o in orders if (o.get("volume_remain") or 0) >= min_volume]
    order_pool = filtered if filtered else orders

    sells = sorted(
        [o for o in order_pool if not o.get("is_buy_order")],
        key=lambda o: o.get("price", 0),
    )[:5]
    buys = sorted(
        [o for o in order_pool if o.get("is_buy_order")],
        key=lambda o: o.get("price", 0),
        reverse=True,
    )[:5]

    def pack(order):
        return {
            "price": order.get("price"),
            "volume_remain": order.get("volume_remain"),
            "location_id": order.get("location_id"),
        }

    return jsonify({
        "summary": summary,
        "min_volume": min_volume,
        "sells": [pack(o) for o in sells],
        "buys": [pack(o) for o in buys],
    })


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
