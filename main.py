from modules.auth import load_token, refresh_access_token, authenticate
from modules.market import get_market_orders, summarize_orders

if __name__ == "__main__":
    token = load_token()
    if token:
        token = refresh_access_token(token)
    else:
        token = authenticate()

    # Tritanium type_id is always 34
    item_name = "Tritanium"
    type_id = 34

    orders = get_market_orders(type_id)
    summary = summarize_orders(orders)

    print(f"\n--- {item_name} Market Summary (The Forge / Jita) ---")
    for key, value in summary.items():
        print(f"  {key}: {value:,.2f}" if isinstance(value, float) else f"  {key}: {value:,}")