from flask import Flask, render_template, request, jsonify
from modules.auth import load_token, refresh_access_token, authenticate
from modules.market import (
    search_type_id,
    get_type_name,
    get_multi_region_summary,
    REGIONS,
)

app = Flask(__name__)

def get_token():
    token = load_token()
    if token:
        return refresh_access_token(token)
    return authenticate()


@app.route("/")
def index():
    return render_template("index.html", regions=list(REGIONS.keys()))


@app.route("/api/search")
def search():
    item_name = request.args.get("item", "").strip()
    if not item_name:
        return jsonify({"error": "No item name provided"})

    token = get_token()
    type_id = search_type_id(item_name, token)

    if not type_id:
        return jsonify({"error": f"Item '{item_name}' not found"})

    name = get_type_name(type_id)
    summary = get_multi_region_summary(type_id)

    return jsonify({
        "type_id": type_id,
        "name": name,
        "regions": summary,
    })


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)