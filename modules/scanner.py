import requests
import os
from dotenv import load_dotenv
from modules.market import (
    get_market_orders,
    calculate_fill_cost,
    calculate_sell_return,
    REGIONS,
)

load_dotenv()

BASE_URL = os.getenv("ESI_BASE_URL")

_type_cache = {}
_group_cache = {}
_category_cache = {}
THE_FORGE = 10000002

# ── Compressed Ore Item List ───────────────────────────────────────────────
COMPRESSED_ORES = {
    # Highsec (Simple tier)
    "Compressed Veldspar":    62516,
    "Compressed Scordite":    62520,
    "Compressed Pyroxeres":   62524,
    "Compressed Plagioclase": 62528,
    "Compressed Mordunium":   75275,
    # Lowsec (Coherent tier)
    "Compressed Omber":       62532,
    "Compressed Kernite":     62536,
    "Compressed Jaspet":      62540,
    "Compressed Hemorphite":  62544,
    "Compressed Hedbergite":  62548,
    "Compressed Ytirium":     75279,
    # Nullsec (Variegated tier)
    "Compressed Gneiss":      62552,
    "Compressed Dark Ochre":  62556,
    "Compressed Crokite":     62560,
    # Nullsec (Complex tier)
    "Compressed Bistot":      62564,
    "Compressed Arkonor":     62568,
    "Compressed Spodumain":   62572,
    "Compressed Eifyrium":    75283,
    "Compressed Ducinium":    75287,
    # Special
    "Compressed Mercoxit":    62586,
    # Pochven
    "Compressed Bezdnacine":  62576,
    "Compressed Rakovene":    62579,
    "Compressed Talassonite": 62582,
    # Misc / newer ores
    "Compressed Griemeer":    82316,
    "Compressed Hezorime":    82312,
    "Compressed Kylixium":    82300,
    "Compressed Nocxite":     82304,
    "Compressed Ueganite":    82308,
    # 2025 addition
    "Compressed Prismaticite": 90307,
}

ORE_TIERS = {
    "Compressed Veldspar":     "Highsec",
    "Compressed Scordite":     "Highsec",
    "Compressed Pyroxeres":    "Highsec",
    "Compressed Plagioclase":  "Highsec",
    "Compressed Mordunium":    "Highsec",
    "Compressed Omber":        "Lowsec",
    "Compressed Kernite":      "Lowsec",
    "Compressed Jaspet":       "Lowsec",
    "Compressed Hemorphite":   "Lowsec",
    "Compressed Hedbergite":   "Lowsec",
    "Compressed Ytirium":      "Lowsec",
    "Compressed Gneiss":       "Nullsec",
    "Compressed Dark Ochre":   "Nullsec",
    "Compressed Crokite":      "Nullsec",
    "Compressed Bistot":       "Nullsec",
    "Compressed Arkonor":      "Nullsec",
    "Compressed Spodumain":    "Nullsec",
    "Compressed Eifyrium":     "Nullsec",
    "Compressed Ducinium":     "Nullsec",
    "Compressed Mercoxit":     "Nullsec",
    "Compressed Bezdnacine":   "Pochven",
    "Compressed Rakovene":     "Pochven",
    "Compressed Talassonite":  "Pochven",
    "Compressed Griemeer":     "Special",
    "Compressed Hezorime":     "Special",
    "Compressed Kylixium":     "Special",
    "Compressed Nocxite":      "Special",
    "Compressed Ueganite":     "Special",
    "Compressed Prismaticite": "Special",
}

# Categories to exclude from scanner results
EXCLUDED_CATEGORIES = {
    2,   # Celestial (stars, planets, moons)
    3,   # Station
    4,   # Material (raw garbage-type items)
    11,  # Entities (NPC drops/junk)
    63,  # Infantry (Dust items)
}


def get_type_info(type_id):
    """Fetch and cache full type info including group, category, and market group."""
    if type_id in _type_cache:
        return _type_cache[type_id]

    response = requests.get(f"{BASE_URL}/universe/types/{type_id}/")
    if response.status_code != 200:
        return None

    data = response.json()
    _type_cache[type_id] = data
    return data


def get_group_info(group_id):
    """Fetch and cache group info."""
    if group_id in _group_cache:
        return _group_cache[group_id]

    response = requests.get(f"{BASE_URL}/universe/groups/{group_id}/")
    if response.status_code != 200:
        return None

    data = response.json()
    _group_cache[group_id] = data
    return data


def get_category_name(category_id):
    """Fetch and cache category name."""
    if category_id in _category_cache:
        return _category_cache[category_id]

    response = requests.get(f"{BASE_URL}/universe/categories/{category_id}/")
    if response.status_code != 200:
        return "Unknown"

    name = response.json().get("name", "Unknown")
    _category_cache[category_id] = name
    return name


def get_item_label(type_id):
    """
    Returns (name, category_name, group_name) for display,
    or None if the item should be filtered out.
    """
    type_info = get_type_info(type_id)
    if not type_info:
        return None

    # Filter: must be published and have a market group
    if not type_info.get("published", False):
        return None
    if not type_info.get("market_group_id"):
        return None

    name = type_info.get("name", f"Unknown ({type_id})")
    group_id = type_info.get("group_id")
    if not group_id:
        return name, "Unknown", "Unknown"

    group_info = get_group_info(group_id)
    if not group_info:
        return name, "Unknown", "Unknown"

    category_id = group_info.get("category_id")
    group_name = group_info.get("name", "Unknown")

    # Filter excluded categories
    if category_id in EXCLUDED_CATEGORIES:
        return None

    category_name = get_category_name(category_id)
    return name, category_name, group_name


def get_top_volume_types(region_id=THE_FORGE, limit=150):
    """
    Get the most actively traded type IDs in a region by recent history volume.
    Filters to only published items with market groups.
    """
    url = f"{BASE_URL}/markets/{region_id}/types/"
    response = requests.get(url)
    if response.status_code != 200:
        return []

    type_ids = response.json()
    volumes = []

    for type_id in type_ids[:600]:
        hist_resp = requests.get(
            f"{BASE_URL}/markets/{region_id}/history/",
            params={"type_id": type_id}
        )
        if hist_resp.status_code != 200:
            continue
        history = hist_resp.json()
        if not history:
            continue
        latest = history[-1]
        volumes.append((type_id, latest.get("volume", 0)))

    volumes.sort(key=lambda x: x[1], reverse=True)
    return [t[0] for t in volumes[:limit]]


def find_opportunities(budget, quantity=None, top_n=150):
    """
    Scan top-volume items across all regions.
    Returns top opportunities sorted by ROI, filtered and labeled.
    """
    type_ids = get_top_volume_types(limit=top_n)
    region_names = list(REGIONS.keys())
    opportunities = []

    for type_id in type_ids:
        # Get label and filter in one step
        label_result = get_item_label(type_id)
        if label_result is None:
            continue

        item_name, category_name, group_name = label_result

        # Fetch orders for this item in all regions
        all_orders = {}
        for region_name, region_id in REGIONS.items():
            orders = get_market_orders(type_id, region_id)
            if orders:
                all_orders[region_name] = orders

        if len(all_orders) < 2:
            continue

        for buy_region, buy_orders in all_orders.items():
            sell_orders_sorted = sorted(
                [o for o in buy_orders if not o["is_buy_order"]],
                key=lambda o: o["price"]
            )
            if not sell_orders_sorted:
                continue

            cheapest = sell_orders_sorted[0]["price"]
            if cheapest <= 0:
                continue

            max_affordable = int(budget / cheapest)
            if max_affordable < 1:
                continue

            scan_qty = quantity if quantity else max_affordable
            scan_qty = min(scan_qty, max_affordable)

            buy_result = calculate_fill_cost(buy_orders, scan_qty)
            if not buy_result:
                continue

            if buy_result["total_cost"] > budget:
                affordable_qty = int(budget / buy_result["avg_price"])
                if affordable_qty < 1:
                    continue
                buy_result = calculate_fill_cost(buy_orders, affordable_qty)
                if not buy_result:
                    continue

            for sell_region, sell_orders in all_orders.items():
                if sell_region == buy_region:
                    continue

                sell_result = calculate_sell_return(sell_orders, buy_result["filled"])
                if not sell_result:
                    continue

                usable_qty = min(buy_result["filled"], sell_result["filled"])
                if usable_qty < 1:
                    continue

                buy_final = calculate_fill_cost(buy_orders, usable_qty)
                sell_final = calculate_sell_return(sell_orders, usable_qty)
                if not buy_final or not sell_final:
                    continue

                profit = sell_final["total_return"] - buy_final["total_cost"]
                if profit <= 0:
                    continue

                roi = profit / buy_final["total_cost"]

                opportunities.append({
                    "type_id": type_id,
                    "name": item_name,
                    "category": category_name,
                    "group": group_name,
                    "buy_region": buy_region,
                    "sell_region": sell_region,
                    "quantity": usable_qty,
                    "buy_avg": round(buy_final["avg_price"], 4),
                    "sell_avg": round(sell_final["avg_price"], 4),
                    "capital_required": round(buy_final["total_cost"], 2),
                    "gross_return": round(sell_final["total_return"], 2),
                    "profit": round(profit, 2),
                    "roi": round(roi * 100, 2),
                    "profit_per_unit": round(sell_final["avg_price"] - buy_final["avg_price"], 4),
                    "buy_fully_filled": buy_final["fully_filled"],
                    "sell_fully_filled": sell_final["fully_filled"],
                })

    opportunities.sort(key=lambda x: x["roi"], reverse=True)
    return opportunities[:10]


def find_ore_opportunities(budget, quantity=None):
    """
    Scan all compressed ores across all regions for cross-region arbitrage.
    Uses the hardcoded COMPRESSED_ORES list — no dynamic volume discovery needed.
    Returns top opportunities sorted by ROI.
    """
    region_names = list(REGIONS.keys())
    opportunities = []

    for item_name, type_id in COMPRESSED_ORES.items():
        tier = ORE_TIERS.get(item_name, "Unknown")

        all_orders = {}
        for region_name, region_id in REGIONS.items():
            orders = get_market_orders(type_id, region_id)
            if orders:
                all_orders[region_name] = orders

        if len(all_orders) < 2:
            continue

        for buy_region, buy_orders in all_orders.items():
            sell_orders_sorted = sorted(
                [o for o in buy_orders if not o["is_buy_order"]],
                key=lambda o: o["price"]
            )
            if not sell_orders_sorted:
                continue

            cheapest = sell_orders_sorted[0]["price"]
            if cheapest <= 0:
                continue

            max_affordable = int(budget / cheapest)
            if max_affordable < 1:
                continue

            scan_qty = quantity if quantity else max_affordable
            scan_qty = min(scan_qty, max_affordable)

            buy_result = calculate_fill_cost(buy_orders, scan_qty)
            if not buy_result:
                continue

            if buy_result["total_cost"] > budget:
                affordable_qty = int(budget / buy_result["avg_price"])
                if affordable_qty < 1:
                    continue
                buy_result = calculate_fill_cost(buy_orders, affordable_qty)
                if not buy_result:
                    continue

            for sell_region, sell_orders in all_orders.items():
                if sell_region == buy_region:
                    continue

                sell_result = calculate_sell_return(sell_orders, buy_result["filled"])
                if not sell_result:
                    continue

                usable_qty = min(buy_result["filled"], sell_result["filled"])
                if usable_qty < 1:
                    continue

                buy_final = calculate_fill_cost(buy_orders, usable_qty)
                sell_final = calculate_sell_return(sell_orders, usable_qty)
                if not buy_final or not sell_final:
                    continue

                profit = sell_final["total_return"] - buy_final["total_cost"]
                if profit <= 0:
                    continue

                roi = profit / buy_final["total_cost"]

                opportunities.append({
                    "type_id": type_id,
                    "name": item_name,
                    "category": tier,
                    "group": "Compressed Ore",
                    "buy_region": buy_region,
                    "sell_region": sell_region,
                    "quantity": usable_qty,
                    "buy_avg": round(buy_final["avg_price"], 4),
                    "sell_avg": round(sell_final["avg_price"], 4),
                    "capital_required": round(buy_final["total_cost"], 2),
                    "gross_return": round(sell_final["total_return"], 2),
                    "profit": round(profit, 2),
                    "roi": round(roi * 100, 2),
                    "profit_per_unit": round(sell_final["avg_price"] - buy_final["avg_price"], 4),
                    "buy_fully_filled": buy_final["fully_filled"],
                    "sell_fully_filled": sell_final["fully_filled"],
                })

    opportunities.sort(key=lambda x: x["roi"], reverse=True)
    return opportunities[:10]