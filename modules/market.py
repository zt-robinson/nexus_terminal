import requests
import os
from dotenv import load_dotenv

load_dotenv()

BASE_URL = os.getenv("ESI_BASE_URL")
_esi_session = requests.Session()
_esi_session.trust_env = False

REGIONS = {
    "Jita (The Forge)": 10000002,
    "Amarr (Domain)": 10000043,
    "Dodixie (Sinq Laison)": 10000032,
    "Rens (Heimatar)": 10000030,
    "Hek (Metropolis)": 10000042,
}

_station_cache = {}


def get_station_name(location_id):
    if location_id in _station_cache:
        return _station_cache[location_id]
    if location_id < 64000000:
        url = f"{BASE_URL}/universe/stations/{location_id}/"
        response = _esi_session.get(url)
        if response.status_code == 200:
            name = response.json().get("name", f"Unknown Station ({location_id})")
        else:
            name = f"Unknown Station ({location_id})"
    else:
        name = f"Player Structure ({location_id})"
    _station_cache[location_id] = name
    return name


def search_type_id(item_name, token=None):
    url = f"{BASE_URL}/universe/ids/"
    response = _esi_session.post(
        url,
        json=[item_name],
        headers={"Content-Type": "application/json"},
    )
    data = response.json()
    results = data.get("inventory_types", [])
    return results[0]["id"] if results else None


def get_type_name(type_id):
    url = f"{BASE_URL}/universe/types/{type_id}/"
    response = _esi_session.get(url)
    return response.json().get("name", f"Unknown ({type_id})")


def get_market_orders(type_id, region_id):
    url = f"{BASE_URL}/markets/{region_id}/orders/"
    params = {"type_id": type_id, "order_type": "all"}
    response = _esi_session.get(url, params=params)
    if response.status_code != 200:
        return []
    return response.json()


def calculate_fill_cost(orders, quantity):
    """
    Walk sell orders low to high, filling quantity like a shopping cart.
    Returns avg price, total cost, and whether the order was fully filled.
    """
    sell_orders = sorted(
        [o for o in orders if not o["is_buy_order"]],
        key=lambda o: o["price"]
    )

    remaining = quantity
    total_cost = 0.0
    filled = 0

    for order in sell_orders:
        if remaining <= 0:
            break
        take = min(remaining, order["volume_remain"])
        total_cost += take * order["price"]
        filled += take
        remaining -= take

    if filled == 0:
        return None

    return {
        "filled": filled,
        "requested": quantity,
        "total_cost": total_cost,
        "avg_price": total_cost / filled,
        "fully_filled": filled >= quantity,
    }


def calculate_sell_return(orders, quantity):
    """
    Walk buy orders high to low, selling into them.
    Returns avg price, total return, and whether the order was fully filled.
    """
    buy_orders = sorted(
        [o for o in orders if o["is_buy_order"]],
        key=lambda o: o["price"],
        reverse=True
    )

    remaining = quantity
    total_return = 0.0
    filled = 0

    for order in buy_orders:
        if remaining <= 0:
            break
        take = min(remaining, order["volume_remain"])
        total_return += take * order["price"]
        filled += take
        remaining -= take

    if filled == 0:
        return None

    return {
        "filled": filled,
        "requested": quantity,
        "total_return": total_return,
        "avg_price": total_return / filled,
        "fully_filled": filled >= quantity,
    }


def summarize_orders(orders, quantity=None):
    buy_orders = [o for o in orders if o["is_buy_order"]]
    sell_orders = [o for o in orders if not o["is_buy_order"]]

    if not buy_orders and not sell_orders:
        return None

    summary = {}

    if sell_orders:
        best_sell = min(sell_orders, key=lambda o: o["price"])
        summary["lowest_sell"] = best_sell["price"]
        summary["lowest_sell_station"] = get_station_name(best_sell["location_id"])
        summary["lowest_sell_location_id"] = best_sell["location_id"]
        summary["lowest_sell_qty"] = best_sell["volume_remain"]
        summary["sell_volume"] = sum(o["volume_remain"] for o in sell_orders)

    if buy_orders:
        best_buy = max(buy_orders, key=lambda o: o["price"])
        summary["highest_buy"] = best_buy["price"]
        summary["highest_buy_station"] = get_station_name(best_buy["location_id"])
        summary["highest_buy_location_id"] = best_buy["location_id"]
        summary["highest_buy_qty"] = best_buy["volume_remain"]
        summary["buy_volume"] = sum(o["volume_remain"] for o in buy_orders)

    # Raw spread (single best orders)
    if buy_orders and sell_orders:
        summary["spread"] = summary["lowest_sell"] - summary["highest_buy"]
        summary["spread_pct"] = round(
            (summary["spread"] / summary["lowest_sell"]) * 100, 2
        )

    if quantity and quantity > 0:
        fill = calculate_fill_cost(orders, quantity)
        sell_ret = calculate_sell_return(orders, quantity)
        summary["depth_buy"] = fill
        summary["depth_sell"] = sell_ret

        # Depth-weighted spread and same-region arbitrage profit
        if fill and sell_ret:
            depth_spread = sell_ret["avg_price"] - fill["avg_price"]
            usable_qty = min(fill["filled"], sell_ret["filled"])
            profit = (sell_ret["avg_price"] - fill["avg_price"]) * usable_qty

            summary["depth_spread"] = round(depth_spread, 4)
            summary["depth_spread_pct"] = round(
                (depth_spread / fill["avg_price"]) * 100, 2
            ) if fill["avg_price"] > 0 else 0
            summary["same_region_profit"] = round(profit, 2)
            summary["same_region_qty"] = usable_qty

    return summary


def get_item_market_history(type_id, region_id):
    """
    Fetch daily market history (OHLCV) for a type in a given region.
    Returns up to ~395 days of daily records, no auth required.
    """
    resp = _esi_session.get(
        f"{BASE_URL}/markets/{region_id}/history/",
        params={"type_id": type_id},
    )
    if resp.status_code != 200:
        return []
    return resp.json()


def get_multi_region_summary(type_id, quantity=None):
    all_orders = {}
    results = {}

    for region_name, region_id in REGIONS.items():
        orders = get_market_orders(type_id, region_id)
        all_orders[region_name] = orders
        summary = summarize_orders(orders, quantity=quantity)
        results[region_name] = summary

    # Cross-region arbitrage: for each pair, find best buy-in / sell-out profit
    if quantity:
        cross = []
        region_names = list(all_orders.keys())
        for i, buy_region in enumerate(region_names):
            for sell_region in region_names:
                if buy_region == sell_region:
                    continue
                buy_result = calculate_fill_cost(all_orders[buy_region], quantity)
                sell_result = calculate_sell_return(all_orders[sell_region], quantity)
                if not buy_result or not sell_result:
                    continue
                usable = min(buy_result["filled"], sell_result["filled"])
                profit = (sell_result["avg_price"] - buy_result["avg_price"]) * usable
                if profit > 0:
                    cross.append({
                        "buy_region": buy_region,
                        "sell_region": sell_region,
                        "buy_avg": round(buy_result["avg_price"], 4),
                        "sell_avg": round(sell_result["avg_price"], 4),
                        "profit_per_unit": round(sell_result["avg_price"] - buy_result["avg_price"], 4),
                        "usable_qty": usable,
                        "total_profit": round(profit, 2),
                        "buy_cost": round(buy_result["total_cost"], 2),
                        "sell_return": round(sell_result["total_return"], 2),
                    })

        cross.sort(key=lambda x: x["total_profit"], reverse=True)
        results["__cross_region__"] = cross[:5]  # top 5 opportunities

    return results