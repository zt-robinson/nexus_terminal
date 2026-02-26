import requests
import os
from dotenv import load_dotenv

load_dotenv()

BASE_URL = os.getenv("ESI_BASE_URL")

REGIONS = {
    "Jita (The Forge)": 10000002,
    "Amarr (Domain)": 10000043,
    "Dodixie (Sinq Laison)": 10000032,
    "Rens (Heimatar)": 10000030,
    "Hek (Metropolis)": 10000042,
}


def search_type_id(item_name, token=None):
    """Search for an item's type_id by name using ESI universe/ids."""
    url = f"{BASE_URL}/universe/ids/"
    response = requests.post(
        url,
        json=[item_name],
        headers={"Content-Type": "application/json"},
    )
    data = response.json()
    results = data.get("inventory_types", [])
    return results[0]["id"] if results else None


def get_type_name(type_id):
    """Get the name of an item by type_id."""
    url = f"{BASE_URL}/universe/types/{type_id}/"
    response = requests.get(url)
    return response.json().get("name", f"Unknown ({type_id})")


def get_market_orders(type_id, region_id):
    """Fetch all buy and sell orders for a given item in a region."""
    url = f"{BASE_URL}/markets/{region_id}/orders/"
    params = {"type_id": type_id, "order_type": "all"}
    response = requests.get(url, params=params)
    if response.status_code != 200:
        return []
    return response.json()


def summarize_orders(orders):
    """Summarize buy and sell orders into useful price points."""
    buy_orders = [o for o in orders if o["is_buy_order"]]
    sell_orders = [o for o in orders if not o["is_buy_order"]]

    if not buy_orders and not sell_orders:
        return None

    summary = {}

    if sell_orders:
        sell_prices = [o["price"] for o in sell_orders]
        summary["lowest_sell"] = min(sell_prices)
        summary["sell_volume"] = sum(o["volume_remain"] for o in sell_orders)

    if buy_orders:
        buy_prices = [o["price"] for o in buy_orders]
        summary["highest_buy"] = max(buy_prices)
        summary["buy_volume"] = sum(o["volume_remain"] for o in buy_orders)

    if buy_orders and sell_orders:
        summary["spread"] = summary["lowest_sell"] - summary["highest_buy"]
        summary["spread_pct"] = round(
            (summary["spread"] / summary["lowest_sell"]) * 100, 2
        )

    return summary


def get_multi_region_summary(type_id):
    """Get price summary across all major trade hubs."""
    results = {}
    for region_name, region_id in REGIONS.items():
        orders = get_market_orders(type_id, region_id)
        summary = summarize_orders(orders)
        results[region_name] = summary
    return results