import os
import json
import secrets
import webbrowser
import requests
import base64
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, urlencode
from dotenv import load_dotenv

load_dotenv()

CLIENT_ID = os.getenv("ESI_CLIENT_ID")
CLIENT_SECRET = os.getenv("ESI_CLIENT_SECRET")
CALLBACK_URL = os.getenv("ESI_CALLBACK_URL")

SCOPES = [
    "esi-wallet.read_character_wallet.v1",
    "esi-universe.read_structures.v1",
    "esi-assets.read_assets.v1",
    "esi-markets.structure_markets.v1",
    "esi-industry.read_character_jobs.v1",
    "esi-markets.read_character_orders.v1",
]

auth_code = None


class CallbackHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        global auth_code
        params = parse_qs(urlparse(self.path).query)
        if "code" in params:
            auth_code = params["code"][0]
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Authentication successful! You can close this tab.")
        else:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b"No code found.")

    def log_message(self, format, *args):
        pass


def get_auth_url():
    params = {
        "response_type": "code",
        "redirect_uri": CALLBACK_URL,
        "client_id": CLIENT_ID,
        "scope": " ".join(SCOPES),
        "state": secrets.token_hex(16),
    }
    return "https://login.eveonline.com/v2/oauth/authorize?" + urlencode(params)


def exchange_code_for_token(code):
    credentials = base64.b64encode(f"{CLIENT_ID}:{CLIENT_SECRET}".encode()).decode()
    response = requests.post(
        "https://login.eveonline.com/v2/oauth/token",
        headers={
            "Authorization": f"Basic {credentials}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        data={
            "grant_type": "authorization_code",
            "code": code,
        },
    )
    return response.json()


def save_token(token_data):
    with open("data/token.json", "w") as f:
        json.dump(token_data, f, indent=2)
    print("Token saved to data/token.json")


def load_token():
    try:
        with open("data/token.json", "r") as f:
            return json.load(f)
    except FileNotFoundError:
        return None


def refresh_access_token(token_data):
    refresh_token = token_data.get("refresh_token")
    if not refresh_token:
        print("No refresh token found, re-authenticating...")
        return authenticate()

    credentials = base64.b64encode(f"{CLIENT_ID}:{CLIENT_SECRET}".encode()).decode()
    response = requests.post(
        "https://login.eveonline.com/v2/oauth/token",
        headers={
            "Authorization": f"Basic {credentials}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        data={
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        },
    )
    new_token = response.json()
    if "access_token" in new_token:
        save_token(new_token)
        print("Token refreshed successfully.")
        return new_token
    else:
        print("Refresh failed, re-authenticating...")
        return authenticate()


def authenticate():
    global auth_code
    print("Opening browser for Eve Online login...")
    webbrowser.open(get_auth_url())
    print("If browser didn't open, go to this URL:\n", get_auth_url())
    print("Waiting for you to log in...")
    HTTPServer(("localhost", 8080), CallbackHandler).handle_request()

    if auth_code:
        print("Code received, exchanging for token...")
        token_data = exchange_code_for_token(auth_code)
        if "access_token" in token_data:
            print("Authentication successful!")
            save_token(token_data)
            return token_data
        else:
            print("Token exchange failed:", token_data)
            return None
    else:
        print("No code received.")
        return None


if __name__ == "__main__":
    token = authenticate()
    if token:
        print("\nAccess Token:", token.get("access_token", "")[:30], "...")
        print("Expires In:", token.get("expires_in"), "seconds")
        print("Scopes:", token.get("scope"))