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
    
def score_to_tier(score: int) -> str:
    """Переводит оценку 0-10 в буквенный тир."""
    if score == 10:
        return "S"
    if score >= 8:
        return "A"
    if score >= 6:
        return "B"
    if score >= 4:
        return "C"
    return "D"


def normalize_rating_entry(song: str, raw_entry: Any) -> tuple[int, str]:
    """Поддерживает как новый формат {'score': 9, 'album': ...}, так и старый int."""
    if isinstance(raw_entry, dict):
        score = int(raw_entry.get("score", 0))
        album = str(raw_entry.get("album") or find_song_album(song))
        return score, album
    return int(raw_entry), find_song_album(song)


def build_tier_image(ratings: dict[str, Any], title: str, out_path: str = TIER_IMAGE) -> str:
    """Генерирует тир-лист с обложками альбомов рядом с каждой песней."""
    tiers_order = ["S", "A", "B", "C", "D"]
    tier_colors = {
        "S": (255, 115, 115),
        "A": (255, 180, 90),
        "B": (255, 225, 105),
        "C": (145, 220, 145),
        "D": (165, 185, 215),
    }

    grouped: dict[str, list[tuple[str, int, str]]] = {t: [] for t in tiers_order}
    for song, raw_entry in ratings.items():
        score, album = normalize_rating_entry(song, raw_entry)
        grouped[score_to_tier(score)].append((song, score, album))

    font_header = get_font(24, bold=True)
    font_tier = get_font(38, bold=True)
    font_song = get_font(19, bold=False)

    width = 1280
    header_height = 75
    left_col_w = 115
    cover_size = 56
    item_h = 68
    pad_x = 18
    pad_y = 14
    max_right_x = width - 30

    rows_layout: dict[str, list[list[tuple[str, int, str, int]]]] = {}
    row_heights: dict[str, int] = {}

    tmp_draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    for tier in tiers_order:
        items = grouped[tier]
        if not items:
            rows_layout[tier] = []
            row_heights[tier] = 96
            continue

        lines: list[list[tuple[str, int, str, int]]] = [[]]
        cur_x = left_col_w + 25
        for song, score, album in items:
            label = f"{song} ({score}/10)"
            text_w = int(tmp_draw.textlength(label, font=font_song))
            card_w = cover_size + 12 + text_w + 24
            if lines[-1] and cur_x + card_w > max_right_x:
                lines.append([])
                cur_x = left_col_w + 25
            lines[-1].append((song, score, album, card_w))
            cur_x += card_w + pad_x

        rows_layout[tier] = lines
        row_heights[tier] = max(96, len(lines) * item_h + pad_y * 2)

    total_height = header_height + sum(row_heights.values()) + 20
    img = Image.new("RGB", (width, total_height), (26, 26, 32))
    draw = ImageDraw.Draw(img)

    draw.text(
        (24, 22),
        f"{title}   |   S = 10/10   A = 8–9   B = 6–7   C = 4–5   D = 0–3",
        fill=(245, 245, 250),
        font=font_header,
    )

    cur_y = header_height
    for tier in tiers_order:
        rh = row_heights[tier]
        y0 = cur_y + 5
        y1 = cur_y + rh - 5

        draw.rectangle([18, y0, left_col_w, y1], fill=tier_colors[tier])
        tier_bbox = draw.textbbox((0, 0), tier, font=font_tier)
        tw = tier_bbox[2] - tier_bbox[0]
        th = tier_bbox[3] - tier_bbox[1]
        draw.text(
            (18 + (left_col_w - 18 - tw) // 2, y0 + (y1 - y0 - th) // 2 - 4),
            tier,
            fill=(20, 20, 24),
            font=font_tier,
        )

        draw.rectangle([left_col_w + 6, y0, width - 18, y1], fill=(42, 42, 50), outline=(72, 72, 84), width=2)

        if not rows_layout[tier]:
            draw.text(
                (left_col_w + 28, y0 + (y1 - y0) // 2 - 12),
                "Пока нет песен в этом тире",
                fill=(145, 145, 160),
                font=font_song,
            )
        else:
            line_y = y0 + pad_y
            for line in rows_layout[tier]:
                card_x = left_col_w + 24
                for song, score, album, card_w in line:
                    draw.rounded_rectangle(
                        [card_x, line_y, card_x + card_w - 8, line_y + cover_size + 6],
                        radius=8,
                        fill=(58, 58, 68),
                    )
                    cover = get_album_cover(album, song_hint=song, size=cover_size)
                    img.paste(cover, (card_x + 3, line_y + 3))

                    label = f"{song} ({score}/10)"
                    draw.text((card_x + cover_size + 12, line_y + 18), label, fill=(242, 242, 248), font=font_song)
                    card_x += card_w + pad_x
                line_y += item_h

        cur_y += rh

    img.save(out_path)
    return out_path
def main_menu() -> types.ReplyKeyboardMarkup:
    """Главное меню бота."""
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row("💿 Альбомы и синглы SOAD", "📊 Мои оценки")
    kb.row("🖼 Собрать тир-лист", "⚙️ Настройки")
    return kb


@bot.message_handler(commands=["start", "help"])
def start_cmd(message: telebot.types.Message) -> None:
    """Стартовое сообщение."""
    get_user_store(message.from_user.id)
    text = (
        "Привет! Выбирай любой альбом System of a Down, слушай отрывок трека,"
        " ставь оценку от *0 до 10* и собирай *тир-лист*."
    )
    bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=main_menu())


@bot.message_handler(func=lambda m: m.text == "💿 Альбомы и синглы SOAD")
def albums_cmd(message: telebot.types.Message) -> None:
    """Показывает список всех альбомов и синглов."""
    markup = types.InlineKeyboardMarkup()
    for idx, album in enumerate(ALBUM_NAMES):
        markup.add(types.InlineKeyboardButton(text=album, callback_data=f"a|{idx}"))
    bot.send_message(message.chat.id, "Выбери альбом или раздел:", reply_markup=markup)


@bot.callback_query_handler(func=lambda c: c.data.startswith("a|"))
def album_songs_cb(call: telebot.types.CallbackQuery) -> None:
    """Показывает песни выбранного альбома с текущими оценками."""
    try:
        alb_idx = int(call.data.split("|", 1)[1])
        album = ALBUM_NAMES[alb_idx]
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "Некорректный выбор альбома.")
        return

    songs = ALBUMS.get(album, [])
    ratings: dict[str, Any] = get_user_store(call.from_user.id).get("ratings", {})

    markup = types.InlineKeyboardMarkup()
    for song_idx, song in enumerate(songs):
        if song in ratings:
            score, _ = normalize_rating_entry(song, ratings[song])
            mark = f" [{score}/10]"
        else:
            mark = ""
        markup.add(types.InlineKeyboardButton(text=f"{song}{mark}", callback_data=f"t|{alb_idx}|{song_idx}"))

    bot.answer_callback_query(call.id)
    bot.send_message(call.message.chat.id, f"*{album}* — выбери песню:", parse_mode="Markdown", reply_markup=markup)


@bot.callback_query_handler(func=lambda c: c.data.startswith("t|"))
def track_detail_cb(call: telebot.types.CallbackQuery) -> None:
    """Отправляет превью трека из API и запрашивает оценку 0..10."""
    try:
        _, alb_raw, song_raw = call.data.split("|", 2)
        alb_idx = int(alb_raw)
        song_idx = int(song_raw)
        album = ALBUM_NAMES[alb_idx]
        song = ALBUMS[album][song_idx]
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "Некорректный выбор трека.")
        return

    bot.answer_callback_query(call.id, "Загружаю трек...")

    preview_url = ""
    try:
        info = fetch_track_info(song, album)
        preview_url = info.get("preview_url", "")
    except RuntimeError as exc:
        bot.send_message(call.message.chat.id, f"⚠️ {exc}")

    caption = f"🎸 *{song}*\nРаздел: _{album}_\nПоставь оценку от *0* до *10*:"
    if preview_url:
        try:
            audio_bytes = requests.get(preview_url, timeout=10).content
            bot.send_audio(
                call.message.chat.id,
                audio_bytes,
                title=song,
                performer="System of a Down",
                caption=caption,
                parse_mode="Markdown",
            )
        except Exception:
            bot.send_message(call.message.chat.id, f"{caption}\n🎧 Превью: {preview_url}", parse_mode="Markdown")
    else:
        bot.send_message(call.message.chat.id, f"{caption}\n_(Превью для этого трека API не вернуло)_", parse_mode="Markdown")

    pending_ratings[call.from_user.id] = {"album": album, "song": song}

@bot.message_handler(func=lambda m: m.from_user.id in pending_ratings)
def receive_rating(message: telebot.types.Message) -> None:
    """Обрабатывает ввод оценки от 0 до 10."""
    raw = (message.text or "").strip().replace(",", ".")
    try:
        score = int(float(raw))
        if not (0 <= score <= 10):
            raise ValueError()
    except ValueError:
        bot.send_message(message.chat.id, "❌ Введи целое число от *0* до *10*.", parse_mode="Markdown")
        return

    target = pending_ratings.pop(message.from_user.id)
    song = target["song"]
    album = target["album"]
    set_song_rating(message.from_user.id, song, album, score)
    bot.send_message(
        message.chat.id,
        f"✅ Оценка для *{song}*: *{score}/10* (тир *{score_to_tier(score)}*).",
        parse_mode="Markdown",
    )


@bot.message_handler(func=lambda m: m.text == "📊 Мои оценки")
def my_ratings_cmd(message: telebot.types.Message) -> None:
    """Показывает список всех оценённых песен."""
    ratings: dict[str, Any] = get_user_store(message.from_user.id).get("ratings", {})
    if not ratings:
        bot.send_message(
            message.chat.id,
            "Ты ещё не оценила ни одной песни. Зайди в *💿 Альбомы и синглы SOAD*.",
            parse_mode="Markdown",
        )
        return

    lines = ["📊 *Твои оценки:*"]
    for idx, (song, raw_entry) in enumerate(ratings.items(), start=1):
        score, album = normalize_rating_entry(song, raw_entry)
        lines.append(f"{idx}. {song} ({album}) — *{score}/10* (тир {score_to_tier(score)})")
    bot.send_message(message.chat.id, "\n".join(lines), parse_mode="Markdown")


@bot.message_handler(func=lambda m: m.text == "🖼 Собрать тир-лист")
def tierlist_cmd(message: telebot.types.Message) -> None:
    """Генерирует и отправляет картинку тир-листа с обложками."""
    store = get_user_store(message.from_user.id)
    ratings: dict[str, Any] = store.get("ratings", {})
    if not ratings:
        bot.send_message(
            message.chat.id,
            "Сначала оцени хотя бы пару песен в разделе *💿 Альбомы и синглы SOAD*.",
            parse_mode="Markdown",
        )
        return

    bot.send_message(message.chat.id, "⏳ Собираю тир-лист с обложками альбомов...")
    title = str(store.get("tier_title", "SOAD Tier List"))
    try:
        img_path = build_tier_image(ratings, title)
        with open(img_path, "rb") as photo:
            bot.send_photo(message.chat.id, photo, caption="Твой тир-лист готов!")
    except Exception as exc:
        bot.send_message(message.chat.id, f"⚠️ Не удалось собрать картинку тир-листа: {exc}")


@bot.message_handler(func=lambda m: m.text == "⚙️ Настройки")
def settings_cmd(message: telebot.types.Message) -> None:
    """Показывает настройки и команду смены заголовка тир-листа."""
    store = get_user_store(message.from_user.id)
    title = store.get("tier_title", "SOAD Tier List")
    count = len(store.get("ratings", {}))
    text = (
        f"⚙️ *Настройки:*\n"
        f"• Заголовок тир-листа: *{title}*\n"
        f"• Оценённых песен: *{count}*\n\n"
        "Поменять заголовок: `/set_title Мой топ SOAD`"
    )
    bot.send_message(message.chat.id, text, parse_mode="Markdown")


@bot.message_handler(commands=["set_title"])
def set_title_cmd(message: telebot.types.Message) -> None:
    """Сохраняет заголовок тир-листа."""
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        bot.send_message(message.chat.id, "Пример: `/set_title Мои любимые треки`", parse_mode="Markdown")
        return

    all_data = load_data()
    key = str(message.from_user.id)
    if key not in all_data:
        all_data[key] = {"ratings": {}, "tier_title": "SOAD Tier List"}
    all_data[key]["tier_title"] = parts[1].strip()[:40]
    save_data(all_data)
    bot.send_message(message.chat.id, "✅ Заголовок тир-листа обновлён.")


if __name__ == "__main__":
    if not TOKEN.strip():
        print("Укажи токен бота.")
    else:
        print("Бот запущен...")
        bot.infinity_polling(skip_pending=True)
