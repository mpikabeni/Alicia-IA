"""Envoie les autocollants d'Alicia sur Telegram et crée le pack.

Usage (sur ton ordinateur ou sur Render, dans le dossier alicia_stickers) :
    pip install httpx
    TELEGRAM_BOT_TOKEN=... ADMIN_USER_ID=... python upload_stickers.py

TELEGRAM_BOT_TOKEN : le token de ton bot (celui d'Alicia)
ADMIN_USER_ID  : ton ID Telegram (le propriétaire du pack). Tu dois avoir déjà
                 écrit au bot au moins une fois.
Le nom du pack doit finir par _by_<username_du_bot> : c'est ajouté automatiquement.
"""
import json, os, sys
import httpx

TOKEN = (os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("BOT_TOKEN") or "").strip()
OWNER = int(os.getenv("ADMIN_USER_ID", "0") or 0)
BOT_USERNAME = os.getenv("BOT_USERNAME", "im_a_aliciabot").strip().lstrip("@").lower()
PACK_BASE = os.getenv("PACK_NAME", "alicia_v2").strip().lower()
TITLE = os.getenv("PACK_TITLE", "Alicia")

if not TOKEN or not OWNER:
    sys.exit("Définis TELEGRAM_BOT_TOKEN et ADMIN_USER_ID avant de lancer le script.")

HERE = os.path.dirname(os.path.abspath(__file__))
items = []
with open(os.path.join(HERE, "emojis.txt"), encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if line:
            fname, emoji = line.split(" ", 1)
            items.append((fname, emoji.strip()))

name = f"{PACK_BASE}_by_{BOT_USERNAME}"
api = f"https://api.telegram.org/bot{TOKEN}"

stickers = [{"sticker": f"attach://s{i}", "format": "static", "emoji_list": [e]}
            for i, (_, e) in enumerate(items)]
files = {f"s{i}": (fname, open(os.path.join(HERE, "stickers", fname), "rb"), "image/webp")
         for i, (fname, _) in enumerate(items)}

r = httpx.post(f"{api}/createNewStickerSet",
               data={"user_id": OWNER, "name": name, "title": TITLE,
                     "stickers": json.dumps(stickers)},
               files=files, timeout=120)
data = r.json()
if data.get("ok"):
    print("✅ Pack créé : https://t.me/addstickers/" + name)
    print("Dans le bot, envoie ensuite :  /addpack auto https://t.me/addstickers/" + name)
else:
    print("Erreur Telegram :", data.get("description"))
    if "already occupied" in str(data.get("description", "")):
        print("Ce nom existe déjà : relance avec PACK_NAME=alicia2 (par exemple).")
