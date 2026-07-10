import json
import re
from pathlib import Path

DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)

DRINKS_FILE = DATA_DIR / "drinks.json"

DEFAULT_DRINKS = [
    {"id": "cola", "name": "Cola"},
    {"id": "fanta", "name": "Fanta"},
    {"id": "sprite", "name": "Sprite"},
    {"id": "wasser", "name": "Wasser"},
    {"id": "saft", "name": "Saft"},
    {"id": "gin", "name": "Gin"},
    {"id": "tonic", "name": "Tonic"},
    {"id": "vodka", "name": "Vodka"},
]


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower())
    return slug.strip("-") or "drink"


def load_drinks():
    if not DRINKS_FILE.exists():
        save_drinks(DEFAULT_DRINKS)
        return list(DEFAULT_DRINKS)
    try:
        return json.loads(DRINKS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return list(DEFAULT_DRINKS)


def save_drinks(drinks):
    DRINKS_FILE.write_text(json.dumps(drinks, indent=2), encoding="utf-8")


def find_or_create_drink(name: str):
    drinks = load_drinks()
    normalized = name.strip().lower()
    for drink in drinks:
        if drink["name"].strip().lower() == normalized:
            return drink

    base_id = _slugify(name)
    drink_id = base_id
    suffix = 2
    existing_ids = {d["id"] for d in drinks}
    while drink_id in existing_ids:
        drink_id = f"{base_id}-{suffix}"
        suffix += 1

    drink = {"id": drink_id, "name": name.strip()}
    drinks.append(drink)
    save_drinks(drinks)
    return drink
