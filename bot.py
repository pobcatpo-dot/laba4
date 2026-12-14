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

def sanitize_filename(name: str) -> str:
    """Превращает название альбома в безопасное имя файла."""
    return re.sub(r"[^a-zA-Z0-9а-яА-Я_-]+", "_", name).strip("_") or "cover"


def get_font(size: int, bold: bool = False) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    """Загружает крупный системный шрифт с поддержкой кириллицы и латиницы."""
    candidates = (
        ["arialbd.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
        if bold
        else ["arial.ttf", "segoeui.ttf", "DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def fetch_track_info(song_name: str, album_name: str) -> dict[str, str]:
    """Получает превью аудио и URL обложки трека/альбома через iTunes API."""
    clean_album = re.sub(r"\s*\(\d{4}\)$", "", album_name)
    search_query = (
        f"System of a Down {song_name}"
        if "Синглы" in album_name
        else f"System of a Down {song_name} {clean_album}"
    )
    params = {
        "term": search_query,
        "media": "music",
        "entity": "song",
        "limit": 5,
    }
    try:
        resp = requests.get(ITUNES_URL, params=params, timeout=10)
        resp.raise_for_status()
        results = resp.json().get("results", [])
    except (requests.RequestException, ValueError) as exc:
        raise RuntimeError(f"Ошибка запроса к API: {exc}") from exc

    for item in results:
        artist = str(item.get("artistName", "")).lower()
        if "system of a down" in artist:
            artwork = str(item.get("artworkUrl100", "")).replace("100x100bb", "200x200bb")
            return {
                "track": str(item.get("trackName", song_name)),
                "album": str(item.get("collectionName", clean_album)),
                "preview_url": str(item.get("previewUrl", "")),
                "artwork_url": artwork,
            }
    return {"track": song_name, "album": clean_album, "preview_url": "", "artwork_url": ""}


def get_album_cover(album_name: str, song_hint: str = "", size: int = 56) -> Image.Image:
    """Возвращает обложку альбома (из кеша или скачивает через API)."""
    os.makedirs(COVERS_DIR, exist_ok=True)
    cache_key = f"{album_name}_{song_hint}" if "Синглы" in album_name and song_hint else album_name
    cache_path = os.path.join(COVERS_DIR, f"{sanitize_filename(cache_key)}.png")

    if os.path.exists(cache_path):
        try:
            with Image.open(cache_path) as cached:
                return cached.convert("RGB").resize((size, size), Image.Resampling.LANCZOS)
        except OSError:
            pass

    query_song = song_hint or (ALBUMS.get(album_name, ["Toxicity"])[0])
    try:
        info = fetch_track_info(query_song, album_name)
        art_url = info.get("artwork_url", "")
        if art_url:
            img_bytes = requests.get(art_url, timeout=10).content
            with Image.open(BytesIO(img_bytes)) as downloaded:
                cover = downloaded.convert("RGB").resize((size, size), Image.Resampling.LANCZOS)
                cover.save(cache_path)
                return cover
    except Exception:
        pass

    fallback = Image.new("RGB", (size, size), (85, 85, 100))
    draw = ImageDraw.Draw(fallback)
    draw.rectangle([0, 0, size - 1, size - 1], outline=(140, 140, 160), width=2)
    draw.text((10, size // 2 - 8), "SOAD", fill=(240, 240, 245), font=get_font(12, bold=True))
    return fallback
    
