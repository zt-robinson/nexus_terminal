import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from dotenv import load_dotenv

from modules.market import REGIONS

load_dotenv()

BASE_URL = os.getenv("ESI_BASE_URL")
COMPRESSED_UNITS_PER_ITEM = 100

_type_id_cache = {}
_type_info_cache = {}
_market_price_cache = {}
_esi_session = requests.Session()
_esi_session.trust_env = False

MARKET_PRICE_TTL_SECONDS = 300
MARKET_PRICE_WORKERS = 24
REQUEST_TIMEOUT_SECONDS = 20

HUB_SHORT = {
    "Jita (The Forge)": "Jita",
    "Amarr (Domain)": "Amarr",
    "Dodixie (Sinq Laison)": "Dodixie",
    "Rens (Heimatar)": "Rens",
    "Hek (Metropolis)": "Hek",
}


ORE_FAMILIES = {
    "Veldspar": {
        "tier": "Highsec",
        "sec": ["HS"],
        "type": "Belt",
        "variants": ["Veldspar", "Veldspar II-Grade", "Veldspar III-Grade", "Veldspar IV-Grade", "Banidine"],
    },
    "Scordite": {
        "tier": "Highsec",
        "sec": ["HS"],
        "type": "Belt",
        "variants": ["Scordite", "Scordite II-Grade", "Scordite III-Grade", "Scordite IV-Grade"],
    },
    "Pyroxeres": {
        "tier": "Highsec",
        "sec": ["HS"],
        "type": "Belt",
        "variants": ["Pyroxeres", "Pyroxeres II-Grade", "Pyroxeres III-Grade", "Pyroxeres IV-Grade", "Augumene"],
    },
    "Plagioclase": {
        "tier": "Highsec",
        "sec": ["HS"],
        "type": "Belt",
        "variants": ["Plagioclase", "Plagioclase II-Grade", "Plagioclase III-Grade", "Plagioclase IV-Grade"],
    },
    "Mordunium": {
        "tier": "Highsec",
        "sec": ["HS"],
        "type": "Anom",
        "variants": ["Mordunium", "Mordunium II-Grade", "Mordunium III-Grade", "Mordunium IV-Grade"],
    },
    "Omber": {
        "tier": "Lowsec",
        "sec": ["LS"],
        "type": "Belt",
        "note": "Minmatar",
        "variants": ["Omber", "Omber II-Grade", "Omber III-Grade", "Omber IV-Grade", "Mercium"],
    },
    "Kernite": {
        "tier": "Lowsec",
        "sec": ["LS"],
        "type": "Belt",
        "note": "Gallente",
        "variants": ["Kernite", "Kernite II-Grade", "Kernite III-Grade", "Kernite IV-Grade", "Lyavite"],
    },
    "Jaspet": {
        "tier": "Lowsec",
        "sec": ["LS"],
        "type": "Belt",
        "variants": ["Jaspet", "Jaspet II-Grade", "Jaspet III-Grade", "Jaspet IV-Grade", "Pithix"],
    },
    "Hemorphite": {
        "tier": "Lowsec",
        "sec": ["LS"],
        "type": "Belt",
        "note": "Amarr",
        "variants": ["Hemorphite", "Hemorphite II-Grade", "Hemorphite III-Grade", "Hemorphite IV-Grade"],
    },
    "Hedbergite": {
        "tier": "Lowsec",
        "sec": ["LS"],
        "type": "Belt",
        "note": "Caldari",
        "variants": ["Hedbergite", "Hedbergite II-Grade", "Hedbergite III-Grade", "Hedbergite IV-Grade"],
    },
    "Ytirium": {
        "tier": "Lowsec",
        "sec": ["LS"],
        "type": "Anom",
        "variants": ["Ytirium", "Ytirium II-Grade", "Ytirium III-Grade", "Ytirium IV-Grade"],
    },
    "Gneiss": {
        "tier": "Nullsec",
        "sec": ["NS", "WH"],
        "type": "Anom",
        "variants": ["Gneiss", "Gneiss II-Grade", "Gneiss III-Grade", "Gneiss IV-Grade", "Green Arisite"],
    },
    "Dark Ochre": {
        "tier": "Nullsec",
        "sec": ["NS", "WH"],
        "type": "Anom",
        "variants": ["Dark Ochre", "Dark Ochre II-Grade", "Dark Ochre III-Grade", "Dark Ochre IV-Grade", "Oeryl"],
    },
    "Crokite": {
        "tier": "Nullsec",
        "sec": ["NS", "WH"],
        "type": "Anom",
        "variants": ["Crokite", "Crokite II-Grade", "Crokite III-Grade", "Crokite IV-Grade", "Geodite"],
    },
    "Bistot": {
        "tier": "Nullsec",
        "sec": ["NS", "WH"],
        "type": "Anom",
        "variants": ["Bistot", "Bistot II-Grade", "Bistot III-Grade", "Bistot IV-Grade"],
    },
    "Arkonor": {
        "tier": "Nullsec",
        "sec": ["NS", "WH"],
        "type": "Anom",
        "variants": ["Arkonor", "Arkonor II-Grade", "Arkonor III-Grade", "Arkonor IV-Grade", "Polygypsum"],
    },
    "Spodumain": {
        "tier": "Nullsec",
        "sec": ["NS"],
        "type": "Anom",
        "variants": ["Spodumain", "Spodumain II-Grade", "Spodumain III-Grade", "Spodumain IV-Grade"],
    },
    "Eifyrium": {
        "tier": "Special",
        "sec": ["NS"],
        "type": "Anom",
        "variants": ["Eifyrium", "Eifyrium II-Grade", "Eifyrium III-Grade", "Eifyrium IV-Grade"],
    },
    "Ducinium": {
        "tier": "Special",
        "sec": ["NS"],
        "type": "Anom",
        "variants": ["Ducinium", "Ducinium II-Grade", "Ducinium III-Grade", "Ducinium IV-Grade"],
    },
    "Mercoxit": {
        "tier": "Nullsec",
        "sec": ["NS"],
        "type": "Anom",
        "note": "Deep Core",
        "variants": ["Mercoxit", "Mercoxit II-Grade", "Mercoxit III-Grade", "Zuthrine"],
    },
    "Bezdnacine": {
        "tier": "Pochven",
        "sec": ["Pochven"],
        "type": "Belt",
        "variants": ["Bezdnacine", "Bezdnacine II-Grade", "Bezdnacine III-Grade"],
    },
    "Rakovene": {
        "tier": "Pochven",
        "sec": ["Pochven"],
        "type": "Belt",
        "variants": ["Rakovene", "Rakovene II-Grade", "Rakovene III-Grade", "Nesosilicate Rakovene"],
    },
    "Talassonite": {
        "tier": "Pochven",
        "sec": ["Pochven"],
        "type": "Belt",
        "variants": ["Talassonite", "Talassonite II-Grade", "Talassonite III-Grade"],
    },
    "Griemeer": {
        "tier": "Special",
        "sec": ["NS"],
        "type": "Sov-Anom",
        "variants": ["Griemeer", "Griemeer II-Grade", "Griemeer III-Grade", "Griemeer IV-Grade"],
    },
    "Hezorime": {
        "tier": "Special",
        "sec": ["NS"],
        "type": "Sov-Anom",
        "variants": ["Hezorime", "Hezorime II-Grade", "Hezorime III-Grade", "Hezorime IV-Grade"],
    },
    "Kylixium": {
        "tier": "Special",
        "sec": ["NS"],
        "type": "Anom",
        "variants": ["Kylixium", "Kylixium II-Grade", "Kylixium III-Grade", "Kylixium IV-Grade"],
    },
    "Nocxite": {
        "tier": "Special",
        "sec": ["NS", "LS"],
        "type": "Anom",
        "variants": ["Nocxite", "Nocxite II-Grade", "Nocxite III-Grade", "Nocxite IV-Grade"],
    },
    "Ueganite": {
        "tier": "Special",
        "sec": ["NS"],
        "type": "Anom",
        "variants": ["Ueganite", "Ueganite II-Grade", "Ueganite III-Grade", "Ueganite IV-Grade"],
    },
    "Prismaticite": {
        "tier": "Special",
        "sec": ["LS", "NS"],
        "type": "Special",
        "variants": ["Prismaticite"],
    },
}


def build_ore_entries():
    entries = []
    for family_name, family in ORE_FAMILIES.items():
        for raw_name in family["variants"]:
            common = {
                "ore_name": raw_name,
                "family_name": family_name,
                "base_name": family_name,
                "tier": family["tier"],
                "sec": family.get("sec", []),
                "mine_type": family.get("type", ""),
                "note": family.get("note", ""),
            }

            entries.append({
                **common,
                "name": raw_name,
                "display_name": raw_name,
                "short_name": raw_name,
                "variant": "raw",
                "variant_label": "Raw",
                "units_per_market_item": 1,
            })

            entries.append({
                **common,
                "name": f"Compressed {raw_name}",
                "display_name": f"{raw_name} (Compressed)",
                "short_name": f"{raw_name} (Compressed)",
                "variant": "compressed",
                "variant_label": "Compressed",
                "units_per_market_item": COMPRESSED_UNITS_PER_ITEM,
            })

    return entries


ORE_ENTRIES = build_ore_entries()


def resolve_type_ids(names):
    unresolved = [name for name in names if name not in _type_id_cache]
    if not unresolved:
        return

    try:
        resp = _esi_session.post(
            f"{BASE_URL}/universe/ids/",
            json=unresolved,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except requests.RequestException:
        return
    if resp.status_code != 200:
        return

    for item in resp.json().get("inventory_types", []):
        if "name" in item and "id" in item:
            _type_id_cache[item["name"]] = item["id"]


def get_type_id(name):
    if name in _type_id_cache:
        return _type_id_cache[name]
    resolve_type_ids([name])
    return _type_id_cache.get(name)


def get_type_info(type_id):
    if type_id in _type_info_cache:
        return _type_info_cache[type_id]

    try:
        resp = _esi_session.get(
            f"{BASE_URL}/universe/types/{type_id}/",
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except requests.RequestException:
        return None
    if resp.status_code != 200:
        return None

    data = resp.json()
    _type_info_cache[type_id] = data
    return data


def get_type_volume(type_id):
    info = get_type_info(type_id)
    return info.get("volume", 0) if info else 0


def get_ore_static_list():
    resolve_type_ids([entry["name"] for entry in ORE_ENTRIES])

    result = []
    for entry in ORE_ENTRIES:
        type_id = get_type_id(entry["name"])
        payload = dict(entry)
        payload["type_id"] = type_id
        result.append(payload)

    return result


def get_ore_type_meta(type_id):
    if not type_id:
        return {"available": False}

    info = get_type_info(type_id)
    if not info:
        return {"available": False}

    return {
        "available": True,
        "type_id": type_id,
        "name": info.get("name"),
        "description": info.get("description", ""),
        "icon_url": f"https://images.evetech.net/types/{type_id}/icon?size=64",
    }


def get_region_sell_price(type_id, region_id):
    cache_key = (type_id, region_id)
    cached = _market_price_cache.get(cache_key)
    now = time.time()
    if cached and now - cached["ts"] < MARKET_PRICE_TTL_SECONDS:
        return cached["price"]

    try:
        resp = _esi_session.get(
            f"{BASE_URL}/markets/{region_id}/orders/",
            params={"type_id": type_id, "order_type": "sell"},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except requests.RequestException:
        return None
    if resp.status_code != 200:
        return None

    orders = [o for o in resp.json() if not o.get("is_buy_order", True)]
    if not orders:
        _market_price_cache[cache_key] = {"ts": now, "price": None}
        return None

    price = min(o["price"] for o in orders)
    _market_price_cache[cache_key] = {"ts": now, "price": price}
    return price


def get_ore_market_prices():
    """
    ESI market order price is already quoted per listed market item.

    For compressed ore, one market item represents 100 raw ore units. All returned prices
    are normalized back to a raw-unit basis so raw and compressed variants can be compared
    directly. `market_unit_best_price` remains the literal listed sell price.
    """
    static_ores = [ore for ore in get_ore_static_list() if ore.get("type_id")]
    raw_volume_by_variant = {}
    for ore in static_ores:
        if ore["variant"] == "raw":
            raw_volume_by_variant[ore["ore_name"]] = get_type_volume(ore["type_id"])

    region_prices_by_type = {}
    with ThreadPoolExecutor(max_workers=MARKET_PRICE_WORKERS) as executor:
        future_map = {}
        for ore in static_ores:
            for region_name, region_id in REGIONS.items():
                future = executor.submit(get_region_sell_price, ore["type_id"], region_id)
                future_map[future] = (ore["type_id"], region_name)

        for future in as_completed(future_map):
            type_id, region_name = future_map[future]
            try:
                price = future.result()
            except Exception:
                price = None
            if price is None:
                continue
            region_prices_by_type.setdefault(type_id, {})[region_name] = price

    results = []
    for ore in static_ores:
        type_id = ore["type_id"]
        market_item_volume = get_type_volume(type_id)
        raw_volume = raw_volume_by_variant.get(ore["ore_name"], market_item_volume)
        units_per_market_item = ore["units_per_market_item"]

        market_unit_prices = region_prices_by_type.get(type_id, {})
        normalized_prices = {}
        for region_name, market_price in market_unit_prices.items():
            normalized_prices[region_name] = market_price / units_per_market_item

        best_hub_full = max(normalized_prices, key=normalized_prices.get) if normalized_prices else None
        best_price = normalized_prices.get(best_hub_full) if best_hub_full else None
        best_hub = HUB_SHORT.get(best_hub_full, best_hub_full) if best_hub_full else None
        jita_price = normalized_prices.get("Jita (The Forge)")
        market_unit_best_price = market_unit_prices.get(best_hub_full) if best_hub_full else None

        isk_per_m3 = None
        if best_price is not None and raw_volume and raw_volume > 0:
            isk_per_m3 = round(best_price / raw_volume, 2)

        hub_prices_short = {HUB_SHORT.get(k, k): round(v, 4) for k, v in normalized_prices.items()}

        results.append({
            "type_id": type_id,
            "name": ore["name"],
            "display_name": ore["display_name"],
            "short_name": ore["short_name"],
            "ore_name": ore["ore_name"],
            "family_name": ore["family_name"],
            "base_name": ore["base_name"],
            "variant": ore["variant"],
            "variant_label": ore["variant_label"],
            "tier": ore["tier"],
            "sec": ore["sec"],
            "mine_type": ore["mine_type"],
            "note": ore["note"],
            "volume": raw_volume,
            "market_item_volume": market_item_volume,
            "units_per_market_item": units_per_market_item,
            "hub_prices": hub_prices_short,
            "best_price": round(best_price, 4) if best_price is not None else None,
            "best_hub": best_hub,
            "jita_price": round(jita_price, 4) if jita_price is not None else None,
            "isk_per_m3": isk_per_m3,
            "market_unit_best_price": round(market_unit_best_price, 4) if market_unit_best_price is not None else None,
        })

    results.sort(
        key=lambda x: ((x["isk_per_m3"] or 0), x["variant"] == "raw", x["short_name"]),
        reverse=True,
    )
    return results
