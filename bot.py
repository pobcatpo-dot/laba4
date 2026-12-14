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
