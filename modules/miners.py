import requests
import os
from dotenv import load_dotenv
from modules.scanner import COMPRESSED_ORES, ORE_TIERS
from modules.market import REGIONS

load_dotenv()

BASE_URL = os.getenv("ESI_BASE_URL")

_volume_cache = {}

# Static location data: where each ore is found in New Eden
# sec: security space types accessible
# type: how you find it (Belt = regular asteroid belt, Anom = ore anomaly, etc.)
# note: extra context shown in UI
ORE_LOCATIONS = {
    "Compressed Veldspar":     {"sec": ["HS"],           "type": "Belt"},
    "Compressed Scordite":     {"sec": ["HS"],           "type": "Belt"},
    "Compressed Pyroxeres":    {"sec": ["HS"],           "type": "Belt",     "note": "Amarr space"},
    "Compressed Plagioclase":  {"sec": ["HS"],           "type": "Belt",     "note": "Caldari space"},
    "Compressed Mordunium":    {"sec": ["HS"],           "type": "Anom"},
    "Compressed Omber":        {"sec": ["LS"],           "type": "Belt",     "note": "Minmatar"},
    "Compressed Kernite":      {"sec": ["LS"],           "type": "Belt",     "note": "Gallente"},
    "Compressed Jaspet":       {"sec": ["LS"],           "type": "Belt"},
    "Compressed Hemorphite":   {"sec": ["LS"],           "type": "Belt",     "note": "Amarr"},
    "Compressed Hedbergite":   {"sec": ["LS"],           "type": "Belt",     "note": "Caldari"},
    "Compressed Ytirium":      {"sec": ["LS"],           "type": "Anom"},
    "Compressed Gneiss":       {"sec": ["NS", "WH"],     "type": "Anom"},
    "Compressed Dark Ochre":   {"sec": ["NS", "WH"],     "type": "Anom"},
    "Compressed Crokite":      {"sec": ["NS", "WH"],     "type": "Anom"},
    "Compressed Bistot":       {"sec": ["NS", "WH"],     "type": "Anom"},
    "Compressed Arkonor":      {"sec": ["NS", "WH"],     "type": "Anom"},
    "Compressed Spodumain":    {"sec": ["NS"],           "type": "Anom"},
    "Compressed Eifyrium":     {"sec": ["NS"],           "type": "Anom"},
    "Compressed Ducinium":     {"sec": ["NS"],           "type": "Anom"},
    "Compressed Mercoxit":     {"sec": ["NS"],           "type": "Anom",     "note": "Deep Core"},
    "Compressed Bezdnacine":   {"sec": ["Pochven"],      "type": "Belt"},
    "Compressed Rakovene":     {"sec": ["Pochven"],      "type": "Belt"},
    "Compressed Talassonite":  {"sec": ["Pochven"],      "type": "Belt"},
    "Compressed Griemeer":     {"sec": ["NS"],           "type": "Sov-Anom"},
    "Compressed Hezorime":     {"sec": ["NS"],           "type": "Sov-Anom"},
    "Compressed Kylixium":     {"sec": ["NS"],           "type": "Anom"},
    "Compressed Nocxite":      {"sec": ["NS", "LS"],     "type": "Anom"},
    "Compressed Ueganite":     {"sec": ["NS"],           "type": "Anom"},
    "Compressed Prismaticite": {"sec": ["LS", "NS"],     "type": "Special"},
}

# Short hub names for display
HUB_SHORT = {
    "Jita (The Forge)":       "Jita",
    "Amarr (Domain)":         "Amarr",
    "Dodixie (Sinq Laison)":  "Dodixie",
    "Rens (Heimatar)":        "Rens",
    "Hek (Metropolis)":       "Hek",
}


def get_ore_static_list():
    """
    Returns static ore metadata with no ESI or DB calls.
    Used to populate the ore table immediately on page load.
    """
    result = []
    for ore_name, type_id in COMPRESSED_ORES.items():
        loc = ORE_LOCATIONS.get(ore_name, {})
        result.append({
            "name": ore_name,
            "short_name": ore_name.replace("Compressed ", ""),
            "type_id": type_id,
            "tier": ORE_TIERS.get(ore_name, "Unknown"),
            "sec": loc.get("sec", []),
            "mine_type": loc.get("type", ""),
            "note": loc.get("note", ""),
        })
    return result


def get_type_volume(type_id):
    """Fetch and cache the volume (m³) for a compressed ore unit."""
    if type_id in _volume_cache:
        return _volume_cache[type_id]
    resp = requests.get(f"{BASE_URL}/universe/types/{type_id}/")
    volume = resp.json().get("volume", 0) if resp.status_code == 200 else 0
    _volume_cache[type_id] = volume
    return volume


def get_ore_market_prices():
    """
    Fetch the lowest sell price for every compressed ore across all 5 trade hubs.
    Returns a list of ore dicts sorted by ISK/m³ descending (best value first).
    """
    results = []

    for ore_name, type_id in COMPRESSED_ORES.items():
        tier = ORE_TIERS.get(ore_name, "Unknown")
        loc = ORE_LOCATIONS.get(ore_name, {"sec": [], "type": ""})
        volume = get_type_volume(type_id)

        hub_prices = {}
        for region_name, region_id in REGIONS.items():
            resp = requests.get(
                f"{BASE_URL}/markets/{region_id}/orders/",
                params={"type_id": type_id, "order_type": "sell"},
            )
            if resp.status_code == 200:
                orders = resp.json()
                sell_prices = [o["price"] for o in orders if not o.get("is_buy_order", True)]
                if sell_prices:
                    hub_prices[region_name] = min(sell_prices)

        # Best hub = wherever the market sell price is highest
        # (indicates stronger demand / higher market value for the miner)
        best_hub_full = max(hub_prices, key=hub_prices.get) if hub_prices else None
        best_price = hub_prices.get(best_hub_full) if best_hub_full else None
        best_hub = HUB_SHORT.get(best_hub_full, best_hub_full) if best_hub_full else None

        jita_price = hub_prices.get("Jita (The Forge)")

        isk_per_m3 = round(best_price / volume, 2) if (best_price and volume and volume > 0) else None

        # Build hub_prices with short names for the frontend
        hub_prices_short = {HUB_SHORT.get(k, k): v for k, v in hub_prices.items()}

        results.append({
            "name": ore_name,
            "short_name": ore_name.replace("Compressed ", ""),
            "tier": tier,
            "volume": volume,
            "sec": loc.get("sec", []),
            "mine_type": loc.get("type", ""),
            "note": loc.get("note", ""),
            "hub_prices": hub_prices_short,
            "best_price": best_price,
            "best_hub": best_hub,
            "jita_price": jita_price,
            "isk_per_m3": isk_per_m3,
        })

    # Sort by ISK/m³ descending; ores with no market data go to the bottom
    results.sort(key=lambda x: x["isk_per_m3"] or 0, reverse=True)
    return results
