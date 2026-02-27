from flask import Flask, render_template, request, jsonify
from modules.auth import load_token, refresh_access_token, authenticate
from modules.market import REGIONS, get_item_market_history
from modules.wallet import get_wallet_balance
from modules.miners import get_ore_market_prices, get_ore_static_list
from modules.mer import get_mining_history

app = Flask(__name__)


def get_token():
    token = load_token()
    if token:
        return refresh_access_token(token)
    return authenticate()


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


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
