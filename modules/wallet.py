import requests
import os
from dotenv import load_dotenv

load_dotenv()

BASE_URL = os.getenv("ESI_BASE_URL")


def get_character_id(token):
    """Decode character ID from ESI token verification."""
    response = requests.get(
        "https://login.eveonline.com/oauth/verify",
        headers={"Authorization": f"Bearer {token['access_token']}"},
    )
    if response.status_code == 200:
        return response.json().get("CharacterID")
    return None


def get_wallet_balance(token):
    """Fetch the character's current wallet balance in ISK."""
    char_id = get_character_id(token)
    if not char_id:
        return None

    response = requests.get(
        f"{BASE_URL}/characters/{char_id}/wallet/",
        headers={"Authorization": f"Bearer {token['access_token']}"},
    )
    if response.status_code == 200:
        return response.json()
    return None