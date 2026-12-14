from io import BytesIO
import json
import os
import re
from typing import Any
from PIL import Image, ImageDraw, ImageFont
import requests
import telebot
from telebot import types

TOKEN = os.getenv("BOT_TOKEN", "9166460418:AAH2VhkacHTYlliuZLfe497ySFaRgaQggw4")
DATA_FILE = "ratings_data.json"
TIER_IMAGE = "tierlist.png"
COVERS_DIR = "covers"
ITUNES_URL = "https://itunes.apple.com/search"

# Все 5 студийных альбомов + синглы и каверы System of a Down
ALBUMS: dict[str, list[str]] = {
    "System of a Down (1998)": [
        "Suite-Pee",
        "Know",
        "Sugar",
        "Suggestions",
        "Spiders",
        "DDevil",
        "Soil",
        "War?",
        "Mind",
        "Peephole",
        "CUBErt",
        "Darts",
        "P.L.U.C.K.",
    ],
    "Toxicity (2001)": [
        "Prison Song",
        "Needles",
        "Deer Dance",
        "Jet Pilot",
        "X",
        "Chop Suey!",
        "Bounce",
        "Forest",
        "ATWA",
        "Science",
        "Shimmy",
        "Toxicity",
        "Psycho",
        "Aerials",
    ],
    "Steal This Album! (2002)": [
        "Chic 'N' Stu",
        "Innervision",
        "Bubbles",
        "Boom!",
        "Nüguns",
        "A.D.D. (American Dream Denial)",
        "Mr. Jack",
        "I-E-A-I-A-I-O",
        "36",
        "Pictures",
        "Highway Song",
        "Fuck the System",
        "Ego Brain",
        "Thetawaves",
        "Roulette",
        "Streamline",
    ],
    "Mezmerize (2005)": [
        "Soldier Side - Intro",
        "B.Y.O.B.",
        "Revenga",
        "Cigaro",
        "Radio/Video",
        "This Cocaine Makes Me Feel Like I'm on This Song",
        "Violent Pornography",
        "Question!",
        "Sad Statue",
        "Old School Hollywood",
        "Lost in Hollywood",
    ],
    "Hypnotize (2005)": [
        "Attack",
        "Dreaming",
        "Kill Rock 'n Roll",
        "Hypnotize",
        "Stealing Society",
        "Tentative",
        "U-Fig",
        "Holy Mountains",
        "Vicinity of Obscenity",
        "She's Like Heroin",
        "Lonely Day",
        "Soldier Side",
    ],
    "Синглы и каверы": [
        "Protect the Land",
        "Genocidal Humanoidz",
        "The Metro",
        "Snowblind",
        "Shame",
        "Marmalade",
        "Storaged",
        "Johnny",
    ],
}

ALBUM_NAMES: list[str] = list(ALBUMS.keys())

bot = telebot.TeleBot(TOKEN)
# Состояние ожидания оценки: {user_id: {"album": ..., "song": ...}}
pending_ratings: dict[int, dict[str, str]] = {}

def load_data() -> dict[str, Any]:
    """Загружает оценки и настройки пользователей из JSON."""
    if not os.path.exists(DATA_FILE):
        return {}
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)
            return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_data(data: dict[str, Any]) -> None:
    """Сохраняет оценки и настройки пользователей в JSON."""
    with open(DATA_FILE, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)


def get_user_store(user_id: int) -> dict[str, Any]:
    """Возвращает профиль пользователя с оценками и настройками."""
    all_data = load_data()
    key = str(user_id)
    if key not in all_data:
        all_data[key] = {"ratings": {}, "tier_title": "SOAD Tier List"}
        save_data(all_data)
    return all_data[key]


def set_song_rating(user_id: int, song: str, album: str, score: int) -> None:
    """Сохраняет оценку песни (0-10) и её альбом для пользователя."""
    all_data = load_data()
    key = str(user_id)
    if key not in all_data:
        all_data[key] = {"ratings": {}, "tier_title": "SOAD Tier List"}
    all_data[key]["ratings"][song] = {"score": score, "album": album}
    save_data(all_data)


def find_song_album(song_name: str) -> str:
    """Находит альбом песни по локальному словарю дискографии."""
    for album_name, tracks in ALBUMS.items():
        if song_name in tracks:
            return album_name
    return "System of a Down"
