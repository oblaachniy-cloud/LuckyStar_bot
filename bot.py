"""
Lucky Star Bot ⭐
Фан-бот: милота, мемы, мини-игры, экономика, модерация.
Переменные окружения: BOT_TOKEN (обязательно), DATA_PATH (необязательно).
"""
import asyncio
import hashlib
import html
import json
import logging
import os
import random
import time
from datetime import datetime, timedelta, timezone

import aiohttp
from aiogram import BaseMiddleware, Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatMemberStatus, ParseMode
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    BotCommand,
    CallbackQuery,
    ChatPermissions,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    Message,
)

logging.basicConfig(level=logging.INFO)

TOKEN = os.environ["BOT_TOKEN"]
DATA_PATH = os.environ.get("DATA_PATH", "data.json")

HUG_COOLDOWN = 15 * 60       # 15 минут
PET_COOLDOWN = 3 * 60 * 60   # 3 часа

router = Router()


# =====================================================================
#  ДАННЫЕ (монеты, инвентарь, список участников чатов)
# =====================================================================
def load_data() -> dict:
    try:
        with open(DATA_PATH, encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        raw = {}
    if "users" not in raw:  # старый формат
        raw = {"users": raw, "chats": {}}
    raw.setdefault("chats", {})
    return raw


db: dict = load_data()


def save_data() -> None:
    try:
        with open(DATA_PATH, "w", encoding="utf-8") as f:
            json.dump(db, f, ensure_ascii=False)
    except Exception:
        logging.exception("Не удалось сохранить данные")


def get_user(uid: int) -> dict:
    u = db["users"].setdefault(str(uid), {})
    u.setdefault("coins", 0)
    u.setdefault("last_pet", 0)
    u.setdefault("last_hug", 0)
    u.setdefault("hugs", 0)
    u.setdefault("items", {})
    return u


def remember(chat_id: int, user) -> None:
    chat = db["chats"].setdefault(str(chat_id), {})
    if chat.get(str(user.id)) != user.full_name:
        chat[str(user.id)] = user.full_name
        save_data()


class Track(BaseMiddleware):
    """Запоминает, кто пишет в группах (нужно для /who)."""

    async def __call__(self, handler, event, data):
        try:
            if (
                event.chat.type in ("group", "supergroup")
                and event.from_user
                and not event.from_user.is_bot
            ):
                remember(event.chat.id, event.from_user)
        except Exception:
            pass
        return await handler(event, data)


router.message.outer_middleware(Track())


# =====================================================================
#  ТЕКСТЫ И КОНТЕНТ
# =====================================================================
CHARS = {
    "konata": {"name": "Коната", "tag": "izumi_konata", "emoji": "🎮"},
    "kagami": {"name": "Кагами", "tag": "hiiragi_kagami", "emoji": "💢"},
    "tsukasa": {"name": "Цукаса", "tag": "hiiragi_tsukasa", "emoji": "🌷"},
    "miyuki": {"name": "Миюки", "tag": "takara_miyuki", "emoji": "🌸"},
}

ALIASES = {
    "коната": "konata", "konata": "konata",
    "кагами": "kagami", "kagami": "kagami",
    "цукаса": "tsukasa", "tsukasa": "tsukasa",
    "миюки": "miyuki", "miyuki": "miyuki",
}

MILOTA_HEADERS = [
    "🌸 Порция милоты", "☁️ Минутка уюта", "🍓 Мимими-время",
    "✨ Доза тепла", "🫧 Уютный момент", "🌈 Кусочек радости",
]

MILOTA_SCENES = {
    "konata": [
        "Коната обещала себе «прилечь на минутку» после уроков. Проснулась уже утром, а ахоге довольно торчит 🌱",
        "Коната обменяла чоколя-корнет на спойлер и осталась в полном восторге. Друг тоже 🥐",
        "Коната делает вид, что внимательно слушает урок, а сама мысленно проходит босса 🎮",
        "Коната увидела скидку на любимую игру и запрыгала так, что чуть не потеряла ахоге ✨",
        "Коната сорок минут рассказывает Кагами, почему аниме это искусство. Кагами всё ещё держится 🎨",
        "Коната засыпает прямо за партой и улыбается во сне. Наверное, ей снится корнет 😴",
    ],
    "kagami": [
        "Кагами делает вид, что ей всё равно, а сама третий раз проверяет телефон: вдруг Коната написала 💢",
        "Кагами ворчит «я не цундере!» и при этом заботливо поправляет Конате воротник 🎀",
        "Кагами на диете, но один маленький кусочек торта «не считается» 🍰",
        "Кагами тайком читает любимую книгу и делает вид, что ничего не было 📚",
        "Кагами злится на шутки Конаты, но улыбку спрятать не получилось 😤💕",
        "Кагами тихо радуется хорошей оценке и чуть-чуть задирает нос ✨",
    ],
    "tsukasa": [
        "Цукаса печёт печенье: половину роняет, вторую съедает от волнения. Счастья всё равно полные карманы 🍪",
        "Цукаса зевает на уроке и прикрывает рот ладошкой. Не получилось, зато выглядит очень мило 🥱",
        "Цукаса обнимает плюшевую игрушку и шепчет ей секреты. Игрушка никому не расскажет 🧸",
        "Цукаса путает расписание, но улыбается так, что никто не может сердиться 🌷",
        "Цукаса рисует сердечки на полях тетради и делает вид, что это формулы ✏️💗",
        "Цукаса тихонько берёт Кагами за рукав. Ей просто приятно, что сестра рядом 🫶",
    ],
    "miyuki": [
        "Миюки объясняет что-то очень научное, все кивают, понимает только она. Зато как красиво! 🔬",
        "Миюки в очередной раз потерялась, но спокойно улыбается: «Это тоже маршрут» 🗺️",
        "Миюки аккуратно складывает зонтик, пока остальные бегут от дождя ☔",
        "Миюки смотрит на сладости: диета и желание сражаются, как в финальном бою 🍩",
        "Миюки случайно говорит что-то очень милое и сама смущается 🌸",
        "Миюки читает книгу под деревом, ветер перелистывает страницы так красиво, что хоть рисуй 📖",
    ],
    "all": [
        "Девочки обедают вместе: Коната ворует корнет, Кагами возмущается, Цукаса смеётся, Миюки наливает чай 🍵",
        "Закат красит небо розовым. Четыре подруги идут домой и молчат, и это самое уютное молчание 🌇",
        "Коната предлагает «ещё одну партию», и все соглашаются, потому что отказать ей невозможно 🎲",
        "Дождливый день: четыре зонтика, три смеха и одна потерявшаяся Миюки ☔",
        "Кагами притворяется строгой, Цукаса делает вид, что верит, Коната делает вид, что не замечает. Идеальный вечер 🌙",
    ],
}

CHARACTERS = [
    ("Коната Идзуми", "Ленивая отаку с ахоге. Живёт играми и аниме, спит на уроках, обожает чоколя-корнет 🥐"),
    ("Кагами Хиираги", "Серьёзная отличница-цундере. Ворчит на всех, но очень заботливая 💢"),
    ("Цукаса Хиираги", "Младшая близняшка Кагами. Мягкая, рассеянная и безумно милая 🌷"),
    ("Миюки Такара", "Умница в очках. Добрая, элегантная, чуточку не от мира сего 🌸"),
]

BALL = [
    "Да, конечно! ✨", "Однозначно да!", "Скорее всего да 👍", "Звёзды говорят: да 🌟",
    "Пока не ясно, спроси позже 🔮", "Лучше не рассчитывай 🤔", "Мой ответ — нет ❌",
    "Даже Кагами бы сказала «нет» 💢", "Коната бы ответила, но она уснула 😴",
]

ROASTS = [
    "{t} спит на уроках лучше, чем сама Коната 😴",
    "{t}, ты как Wi-Fi в метро: все видят, но подключиться не могут 📶",
    "У {t} уровень мотивации как у Конаты в понедельник утром 🛌",
    "{t} ориентируется на местности хуже Миюки 🗺️",
    "{t} роняет вещи так, будто тренируется с Цукасой 🍪",
    "{t} врёт, что «ещё одну серию и спать», уже третий сезон подряд 📺",
    "Мозг {t} сейчас: «Загрузка... 99%... ошибка» 🥴",
    "{t} ворчит больше, чем Кагами, а милоты — как у Цукасы 💢🌷",
]

COMPLIMENTS = [
    "{t}, ты милее чоколя-корнета! 🥐",
    "{t}, рядом с тобой даже Кагами не может ворчать 💕",
    "{t}, у тебя ахоге мощнее, чем у Конаты! 🌱",
    "{t}, ты как новая серия любимого аниме: все ждут 🌟",
    "{t}, с тобой уютнее, чем в кружке с Цукасой 🫶",
    "{t}, ты умничка уровня Миюки! 🌸",
]

EXCUSES = [
    "Моя домашка превратилась в чоколя-корнет, и я её съел(а) 🥐",
    "Я учился(ась), но тут вышла новая серия, и это был вопрос чести 📺",
    "Ахоге подсказало мне, что сегодня делать ничего не надо 🌱",
    "Кот съел... а, нет, у меня нет кота. Но он бы съел 🐈",
    "Я был(а) заблокирован(а) в ванной, как Миюки в лабиринте 🗺️",
    "Я делал(а) домашку, но она была на том устройстве, которое не заряжено 🔋",
    "Меня отвлекла игра. Надеюсь, вы понимаете 🎮",
]

FORTUNES = [
    "Сегодня тебя ждёт неожиданный чоколя-корнет 🥐",
    "Не откладывай дела на потом... хотя Коната бы так и сделала 😴",
    "Кто-то сегодня скажет тебе «бака!», и это будет комплимент 💢",
    "День хорош для сна. Точнее, для дневного сна 🛌",
    "Тебя ждёт тёплая встреча с кем-то милым 🌷",
    "Сегодня удача на твоей стороне, особенно в играх 🎮",
    "Остерегайся спойлеров, они повсюду 📺",
    "Ты найдёшь потерянную вещь там, где меньше всего ждёшь 🔍",
]

ANIME = [
    "Azumanga Daioh — школьные будни и смешные девчонки 🏫",
    "K-On! — музыкальный клуб, чай и сладости 🎸",
    "Nichijou — абсурдный юмор на максимум 🤪",
    "Konosuba — приключения с самыми бесполезными героями 🧙",
    "Barakamon — уют, деревня и мило до слёз 🌾",
    "Non Non Biyori — спокойная жизнь в деревне 🌻",
    "Gintama — комедия, которая слишком хороша 🍓",
    "Bocchi the Rock! — смешно и трогательно 🎸",
    "Hyouka — детективы в школьном клубе 🔎",
    "One Punch Man — один удар и всё 👊",
]

FIGHT_MOVES = [
    ("бросает чоколя-корнетом", 8, 20),
    ("делает ахоге-атаку", 10, 22),
    ("включает аниме на всю громкость", 5, 15),
    ("зачитывает конспект Миюки вслух", 12, 25),
    ("кричит «бака!»", 6, 18),
    ("спойлерит финал сериала", 10, 20),
    ("подкрадывается с подушкой Цукасы", 7, 17),
]

VS_REASONS = [
    "потому что съел(а) последний корнет 🥐",
    "потому что у него(неё) ахоге мощнее 🌱",
    "потому что соперник уснул прямо посреди боя 😴",
    "потому что Кагами сказала «бака», и все испугались 💢",
    "потому что победитель знает все спойлеры 📺",
    "потому что это судьба ⭐",
]

METERS = {
    "tsundere": ("Уровень цундере", "💢"),
    "otaku": ("Уровень отаку", "🎮"),
    "lazy": ("Уровень лени", "😴"),
    "ahoge": ("Мощность ахоге", "🌱"),
    "kawaii": ("Уровень милоты", "🌸"),
}

ACTIONS = {
    "pat": ("🫳", "гладит по голове"),
    "highfive": ("🙌", "даёт пять"),
    "poke": ("👉", "тыкает пальцем в"),
    "feed": ("🥐", "кормит чоколя-корнетом"),
    "boop": ("🐽", "бупает по носу"),
    "bonk": ("🔨", "бонкает"),
    "cheer": ("🎉", "поздравляет"),
}

QUIZ = [
    ("Кто сестра-близняшка Кагами?", ["Цукаса", "Миюки", "Минами"], 0),
    ("Какая фирменная деталь причёски у Конаты?", ["Ахоге (торчащий волосок)", "Два хвостика", "Чёлка-каре"], 0),
    ("Кто из девочек носит очки и отлично учится?", ["Кагами", "Миюки", "Коната"], 1),
    ("Чем больше всего увлекается Коната?", ["Спортом", "Аниме и играми", "Шитьём"], 1),
    ("Кто из близняшек старшая?", ["Цукаса", "Кагами"], 1),
    ("Какое лакомство обожает Коната?", ["Чоколя-корнет", "Тирамису", "Моти с фасолью"], 0),
]

RPS = {"rock": "🪨 Камень", "paper": "📄 Бумага", "scissors": "✂️ Ножницы"}
RPS_BEATS = {"rock": "scissors", "scissors": "paper", "paper": "rock"}

ITEMS = {
    "cornet": ("🥐 Чоколя-корнет", 30),
    "ribbon": ("🎀 Ленточка Цукасы", 200),
    "console": ("🎮 Приставка Конаты", 500),
    "cigs": ("🚬 Сигареты", 100),
    "lighter": ("🔥 Зажигалка", 150),
}

# (текст, расходуется ли предмет)
USE_EFFECTS = {
    "cornet": ("Ты съел(а) чоколя-корнет. Коната одобрительно кивает 🥐", True),
    "ribbon": ("Ты повязал(а) ленточку Цукасы: милота +100 🎀", False),
    "console": ("Ты рубишься в приставку до утра. Коната гордится тобой 🎮", False),
    "cigs": ("💢 Кагами конфисковала сигареты: «Курить вредно, бака!»", True),
    "lighter": ("💢 Кагами конфисковала зажигалку: «Это не игрушка!»", True),
}


# =====================================================================
#  ВСПОМОГАТЕЛЬНОЕ
# =====================================================================
def mention(user) -> str:
    return f'<a href="tg://user?id={user.id}">{html.escape(user.full_name)}</a>'


def mention_id(uid, name: str) -> str:
    return f'<a href="tg://user?id={uid}">{html.escape(name)}</a>'


def get_target(m: Message, command: CommandObject):
    if m.reply_to_message:
        return mention(m.reply_to_message.from_user)
    if command.args:
        return html.escape(command.args.strip())
    return None


def percent(text: str) -> int:
    return int(hashlib.md5(text.encode()).hexdigest(), 16) % 101


def daily_rng(uid: int, tag: str) -> random.Random:
    """Результат одинаковый в течение суток для одного человека."""
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return random.Random(f"{tag}:{uid}:{day}")


def bar(p: int) -> str:
    filled = p // 10
    return "💗" * filled + "🤍" * (10 - filled)


def fmt_wait(sec: float) -> str:
    minutes = int(sec // 60) + 1
    h, mn = divmod(minutes, 60)
    return f"{h} ч {mn} мин" if h else f"{mn} мин"


async def is_admin(m: Message) -> bool:
    member = await m.bot.get_chat_member(m.chat.id, m.from_user.id)
    return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR)


# =====================================================================
#  ПОМОЩЬ
# =====================================================================
HELP = (
    "Привет! Я фан-бот Lucky Star ⭐\n\n"
    "<b>Милота</b>\n"
    "/milota [коната|кагами|цукаса|миюки] — порция милоты\n"
    "/char — случайный персонаж\n"
    "/sfw [коната|кагами|цукаса|миюки] — топ-арты\n"
    "/anime — что посмотреть\n\n"
    "<b>Действия</b> (ответом на сообщение или с @ником)\n"
    "/hug — обнять (раз в 15 мин), /tophug — топ\n"
    "/pat, /highfive, /poke, /feed, /boop, /bonk, /cheer\n\n"
    "<b>Мемы</b>\n"
    "/roast — мягко прожарить\n"
    "/compliment — комплимент\n"
    "/iq — твой IQ на сегодня\n"
    "/tsundere, /otaku, /lazy, /ahoge, /kawaii — измеритель\n"
    "/fortune — предсказание дня\n"
    "/excuse — отмазка на любой случай\n"
    "/who кто-то — кто сегодня «кто-то» в чате\n"
    "/vs а | б — битва двух вариантов\n"
    "/fight — дуэль (ответом на сообщение)\n"
    "/f что-то — Press F\n\n"
    "<b>Игры</b>\n"
    "/coin, /dice, /slot, /rps, /quiz, /8ball, /choose, /rate, /ship\n\n"
    "<b>Экономика</b>\n"
    "/konata — погладить Конату (раз в 3 часа, даёт монеты)\n"
    "/balance — баланс и инвентарь\n"
    "/shop — магазин, /use — использовать предмет\n"
    "/gamble сумма — рискнуть монетами\n"
    "/pay сумма — перевести монеты (ответом)\n"
    "/rich — топ богачей\n\n"
    "<b>Для админов</b> (ответом на сообщение)\n"
    "/ban, /unban, /mute [минуты], /unmute"
)


@router.message(Command("start", "help"))
async def start(m: Message):
    await m.answer(HELP)


# =====================================================================
#  МИЛОТА
# =====================================================================
def milota_text(key: str) -> str:
    scene = random.choice(MILOTA_SCENES.get(key, MILOTA_SCENES["all"]))
    if key in CHARS:
        who = f"{CHARS[key]['emoji']} <b>{CHARS[key]['name']}</b>"
    else:
        who = "⭐ <b>Lucky Star</b>"
    p = random.randint(72, 100)
    return (
        f"{random.choice(MILOTA_HEADERS)}\n\n"
        f"{who}\n"
        f"<i>{scene}</i>\n\n"
        f"{bar(p)}  <b>{p}%</b> милоты"
    )


def milota_kb() -> InlineKeyboardMarkup:
    chars = [
        InlineKeyboardButton(text=f"{c['emoji']} {c['name']}", callback_data=f"milota:{k}")
        for k, c in CHARS.items()
    ]
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Ещё милоты", callback_data="milota:all")],
            chars[:2],
            chars[2:],
        ]
    )


@router.message(Command("milota"))
async def milota(m: Message, command: CommandObject):
    key = ALIASES.get((command.args or "").strip().lower(), "all")
    await m.answer(milota_text(key), reply_markup=milota_kb())


@router.callback_query(F.data.startswith("milota:"))
async def milota_cb(c: CallbackQuery):
    key = c.data.split(":")[1]
    if key != "all" and key not in CHARS:
        await c.answer()
        return
    try:
        await c.message.edit_text(milota_text(key), reply_markup=milota_kb())
    except Exception:
        pass
    await c.answer()


@router.message(Command("char"))
async def char(m: Message):
    name, desc = random.choice(CHARACTERS)
    await m.answer(f"⭐ <b>{name}</b>\n{desc}")


@router.message(Command("anime"))
async def anime(m: Message):
    await m.reply("📺 Посмотри: " + random.choice(ANIME))


ART_EXT = ("jpg", "jpeg", "png", "webp")


async def fetch_art(key: str):
    """Берёт арты с Safebooru из самых популярных (по рейтингу), случайный из топа."""
    tag = CHARS[key]["tag"] if key in CHARS else "lucky_star"
    headers = {"User-Agent": "LuckyStarBot/3.0"}
    pages = [random.randint(1, 15), random.randint(1, 4), 1]
    async with aiohttp.ClientSession(headers=headers) as session:
        for page in pages:
            try:
                async with session.get(
                    "https://safebooru.donmai.us/posts.json",
                    params={"tags": f"{tag} order:score", "limit": 20, "page": page},
                    timeout=aiohttp.ClientTimeout(total=15),
                ) as r:
                    if r.status != 200:
                        continue
                    posts = await r.json()
            except Exception:
                continue
            good = [
                p for p in posts
                if isinstance(p, dict)
                and p.get("file_ext") in ART_EXT
                and p.get("rating") in (None, "g")
                and (p.get("large_file_url") or p.get("file_url"))
            ]
            if good:
                p = random.choice(good)
                return {
                    "url": p.get("large_file_url") or p.get("file_url"),
                    "id": p.get("id"),
                    "score": p.get("score", 0),
                    "artist": p.get("tag_string_artist", ""),
                }
    return None


def art_caption(art: dict, key: str) -> str:
    who = CHARS[key]["name"] if key in CHARS else "Lucky Star"
    lines = [f"⭐ <b>{who}</b>"]
    artists = [a.replace("_", " ") for a in art["artist"].split()[:2]]
    if artists:
        lines.append("🎨 Автор: " + html.escape(", ".join(artists)))
    lines.append(f"❤️ Рейтинг: {art['score']}")
    return "\n".join(lines)


def art_kb(key: str, post_id) -> InlineKeyboardMarkup:
    chars = [
        InlineKeyboardButton(text=c["emoji"], callback_data=f"sfw:{k}")
        for k, c in CHARS.items()
    ]
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🔄 Ещё", callback_data=f"sfw:{key}"),
                InlineKeyboardButton(
                    text="🔗 Оригинал", url=f"https://safebooru.donmai.us/posts/{post_id}"
                ),
            ],
            chars + [InlineKeyboardButton(text="⭐ Все", callback_data="sfw:all")],
        ]
    )


@router.message(Command("sfw"))
async def sfw(m: Message, command: CommandObject):
    key = ALIASES.get((command.args or "").strip().lower(), "all")
    art = await fetch_art(key)
    if not art:
        await m.reply("Не получилось достать арт, попробуй ещё раз 😢")
        return
    await m.answer_photo(
        art["url"], caption=art_caption(art, key), reply_markup=art_kb(key, art["id"])
    )


@router.callback_query(F.data.startswith("sfw:"))
async def sfw_cb(c: CallbackQuery):
    key = c.data.split(":")[1]
    if key != "all" and key not in CHARS:
        await c.answer()
        return
    await c.answer("Ищу арт... 🔍")
    art = await fetch_art(key)
    if not art:
        await c.message.answer("Не получилось достать арт, попробуй ещё раз 😢")
        return
    try:
        await c.message.edit_media(
            InputMediaPhoto(
                media=art["url"], caption=art_caption(art, key), parse_mode=ParseMode.HTML
            ),
            reply_markup=art_kb(key, art["id"]),
        )
    except Exception:
        await c.message.answer_photo(
            art["url"], caption=art_caption(art, key), reply_markup=art_kb(key, art["id"])
        )

# =====================================================================
#  ДЕЙСТВИЯ
# =====================================================================
@router.message(Command("hug"))
async def hug(m: Message, command: CommandObject):
    u = get_user(m.from_user.id)
    left = HUG_COOLDOWN - (time.time() - u["last_hug"])
    if left > 0:
        await m.reply(f"Обнимашки перезаряжаются 🤗 Подожди ещё {fmt_wait(left)}.")
        return
    target = get_target(m, command)
    if not target:
        await m.reply("Ответь на сообщение человека или напиши /hug @ник")
        return
    u["last_hug"] = time.time()
    u["hugs"] += 1
    u["name"] = m.from_user.full_name
    save_data()
    await m.answer(f"🤗 {mention(m.from_user)} крепко обнимает {target}!")


@router.message(Command("tophug"))
async def tophug(m: Message):
    top = sorted(
        ((u.get("name", "???"), u.get("hugs", 0)) for u in db["users"].values()),
        key=lambda x: x[1],
        reverse=True,
    )
    top = [t for t in top if t[1] > 0][:5]
    if not top:
        await m.reply("Пока никто никого не обнимал 🥺 Начни с /hug!")
        return
    lines = [f"{i}. {html.escape(n)} — {c} 🤗" for i, (n, c) in enumerate(top, 1)]
    await m.answer("🏆 <b>Топ обнимателей</b>\n" + "\n".join(lines))


@router.message(Command(*ACTIONS))
async def action(m: Message, command: CommandObject):
    emoji, verb = ACTIONS[command.command.lower()]
    target = get_target(m, command)
    if not target:
        await m.reply(f"Ответь на сообщение человека или напиши /{command.command} @ник")
        return
    await m.answer(f"{emoji} {mention(m.from_user)} {verb} {target}!")


# =====================================================================
#  МЕМЫ
# =====================================================================
@router.message(Command("roast"))
async def roast(m: Message, command: CommandObject):
    target = get_target(m, command) or mention(m.from_user)
    await m.answer("🔥 " + random.choice(ROASTS).format(t=target))


@router.message(Command("compliment"))
async def compliment(m: Message, command: CommandObject):
    target = get_target(m, command) or mention(m.from_user)
    await m.answer("💖 " + random.choice(COMPLIMENTS).format(t=target))


@router.message(Command("excuse"))
async def excuse(m: Message):
    await m.reply("📝 " + random.choice(EXCUSES))


@router.message(Command("fortune"))
async def fortune(m: Message):
    rng = daily_rng(m.from_user.id, "fortune")
    text = rng.choice(FORTUNES)
    await m.reply(f"🔮 <b>Предсказание на сегодня</b>\n{text}\n\n🍀 Счастливое число: {rng.randint(1, 99)}")


@router.message(Command("iq"))
async def iq(m: Message):
    user = m.reply_to_message.from_user if m.reply_to_message else m.from_user
    value = daily_rng(user.id, "iq").randint(40, 170)
    if value < 70:
        verdict = "Коната в режиме сна 😴"
    elif value < 100:
        verdict = "Нормально, но можно лучше 🙂"
    elif value < 130:
        verdict = "Почти уровень Миюки 🌸"
    else:
        verdict = "ГЕНИЙ! Кагами в шоке 💢"
    await m.reply(f"🧠 IQ у {mention(user)} сегодня: <b>{value}</b>\n{verdict}")


@router.message(Command(*METERS))
async def meter(m: Message, command: CommandObject):
    title, emoji = METERS[command.command.lower()]
    user = m.reply_to_message.from_user if m.reply_to_message else m.from_user
    p = daily_rng(user.id, command.command.lower()).randint(0, 100)
    await m.reply(f"{emoji} {title} у {mention(user)}: <b>{p}%</b>\n{bar(p)}")


@router.message(Command("who"))
async def who(m: Message, command: CommandObject):
    if m.chat.type == "private":
        await m.reply("Это работает только в группах.")
        return
    if not command.args:
        await m.reply("Напиши, например: /who сегодня самый сонный")
        return
    members = db["chats"].get(str(m.chat.id), {})
    if len(members) < 2:
        await m.reply("Я пока мало кого здесь знаю. Пусть люди пообщаются в чате 💬")
        return
    uid, name = random.choice(list(members.items()))
    await m.answer(f"🎯 {html.escape(command.args.strip())}: {mention_id(uid, name)}")


@router.message(Command("vs"))
async def versus(m: Message, command: CommandObject):
    options = [o.strip() for o in (command.args or "").split("|") if o.strip()]
    if len(options) < 2:
        await m.reply("Напиши, например: /vs пицца | суши")
        return
    a, b = html.escape(options[0]), html.escape(options[1])
    winner = random.choice([a, b])
    await m.answer(f"⚔️ {a} против {b}\n🏆 Побеждает: <b>{winner}</b> — {random.choice(VS_REASONS)}")


@router.message(Command("fight"))
async def fight(m: Message, command: CommandObject):
    if m.reply_to_message:
        b_name = mention(m.reply_to_message.from_user)
    elif command.args:
        b_name = html.escape(command.args.strip())
    else:
        await m.reply("Ответь на сообщение соперника или напиши /fight @ник")
        return
    names = [mention(m.from_user), b_name]
    hp = [100, 100]
    turn = random.randint(0, 1)
    lines = []
    for _ in range(10):
        move, lo, hi = random.choice(FIGHT_MOVES)
        dmg = random.randint(lo, hi)
        tgt = 1 - turn
        hp[tgt] = max(0, hp[tgt] - dmg)
        lines.append(f"{names[turn]} {move} (−{dmg}) → {hp[tgt]} HP")
        if hp[tgt] == 0:
            break
        turn = tgt
    if hp[0] == hp[1]:
        result = "🤝 Ничья!"
    else:
        winner = names[0] if hp[0] > hp[1] else names[1]
        result = f"🏆 Победитель: {winner}!"
    await m.answer("⚔️ <b>Дуэль!</b>\n\n" + "\n".join(lines) + f"\n\n{result}")


f_votes: dict[tuple[int, int], set] = {}


@router.message(Command("f"))
async def press_f(m: Message, command: CommandObject):
    what = html.escape(command.args.strip()) if command.args else "..."
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="F", callback_data="f:press")]]
    )
    await m.answer(f"Press F to pay respects: <b>{what}</b>", reply_markup=kb)


@router.callback_query(F.data == "f:press")
async def press_f_cb(c: CallbackQuery):
    key = (c.message.chat.id, c.message.message_id)
    voters = f_votes.setdefault(key, set())
    if c.from_user.id in voters:
        await c.answer("Ты уже нажал F 🫡")
        return
    voters.add(c.from_user.id)
    base = c.message.html_text.split("\n\n")[0]
    await c.message.edit_text(
        f"{base}\n\nF нажали: {len(voters)} 🫡", reply_markup=c.message.reply_markup
    )
    await c.answer("F 🫡")


# =====================================================================
#  ИГРЫ
# =====================================================================
@router.message(Command("coin"))
async def coin(m: Message):
    await m.reply(random.choice(["🦅 Орёл!", "🪙 Решка!"]))


@router.message(Command("dice"))
async def dice(m: Message):
    await m.answer_dice()


@router.message(Command("slot"))
async def slot(m: Message):
    sent = await m.answer_dice(emoji="🎰")
    await asyncio.sleep(3)
    if sent.dice.value == 64:
        await m.reply("🎉 ДЖЕКПОТ! Коната гордится тобой!")
    else:
        await m.reply("Не повезло... попробуй ещё раз 🎰")


@router.message(Command("8ball"))
async def eight_ball(m: Message, command: CommandObject):
    if not command.args:
        await m.reply("Задай вопрос: /8ball Будет ли сегодня весело?")
        return
    await m.reply("🔮 " + random.choice(BALL))


@router.message(Command("rate"))
async def rate(m: Message, command: CommandObject):
    if not command.args:
        await m.reply("Напиши, что оценить: /rate мой день")
        return
    p = percent(command.args.strip().lower())
    await m.reply(f"⭐ {html.escape(command.args.strip())} — {p}/100")


@router.message(Command("choose"))
async def choose(m: Message, command: CommandObject):
    options = [o.strip() for o in (command.args or "").split("|") if o.strip()]
    if len(options) < 2:
        await m.reply("Напиши варианты: /choose пицца | суши | лапша")
        return
    await m.reply(f"🎯 Я выбираю: <b>{html.escape(random.choice(options))}</b>")


@router.message(Command("ship"))
async def ship(m: Message, command: CommandObject):
    if m.reply_to_message:
        a, b = m.from_user, m.reply_to_message.from_user
        names = f"{mention(a)} 💞 {mention(b)}"
        key = "".join(sorted([str(a.id), str(b.id)]))
    elif command.args and len(command.args.split()) >= 2:
        parts = command.args.split()[:2]
        names = f"{html.escape(parts[0])} 💞 {html.escape(parts[1])}"
        key = "".join(sorted(p.lower() for p in parts))
    else:
        await m.reply("Ответь на сообщение человека или напиши /ship имя1 имя2")
        return
    p = percent(key)
    await m.answer(f"{names}\n{bar(p)}\nСовместимость: <b>{p}%</b>")


@router.message(Command("rps"))
async def rps(m: Message):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=RPS[k], callback_data=f"rps:{k}") for k in RPS]]
    )
    await m.answer("Камень, ножницы, бумага! Выбирай 👇", reply_markup=kb)


@router.callback_query(F.data.startswith("rps:"))
async def rps_answer(c: CallbackQuery):
    mine = c.data.split(":")[1]
    bot_choice = random.choice(list(RPS))
    if mine == bot_choice:
        result = "Ничья 🤝"
    elif RPS_BEATS[mine] == bot_choice:
        result = "Ты победил! 🎉"
    else:
        result = "Я победила! 😎"
    await c.message.edit_text(f"Ты: {RPS[mine]}\nЯ: {RPS[bot_choice]}\n\n{result}", reply_markup=None)
    await c.answer()


@router.message(Command("quiz"))
async def quiz(m: Message):
    qid = random.randrange(len(QUIZ))
    question, options, _ = QUIZ[qid]
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=o, callback_data=f"quiz:{qid}:{i}")]
            for i, o in enumerate(options)
        ]
    )
    await m.answer(f"❓ <b>{html.escape(question)}</b>", reply_markup=kb)


@router.callback_query(F.data.startswith("quiz:"))
async def quiz_answer(c: CallbackQuery):
    _, qid, idx = c.data.split(":")
    question, options, correct = QUIZ[int(qid)]
    ok = int(idx) == correct
    verdict = "✅ Верно!" if ok else f"❌ Неверно. Правильный ответ: {html.escape(options[correct])}"
    await c.message.edit_text(f"❓ <b>{html.escape(question)}</b>\n\n{verdict}", reply_markup=None)
    await c.answer("Верно!" if ok else "Мимо")


# =====================================================================
#  ЭКОНОМИКА
# =====================================================================
@router.message(Command("konata", "petkonata"))
async def pet_konata(m: Message):
    u = get_user(m.from_user.id)
    u["name"] = m.from_user.full_name
    left = PET_COOLDOWN - (time.time() - u["last_pet"])
    if left > 0:
        await m.reply(f"Коната ещё дремлет 😴 Приходи через {fmt_wait(left)}.")
        return
    reward = random.randint(30, 80)
    bonus = ""
    if random.random() < 0.1:
        reward *= 2
        bonus = "\n✨ Коната в отличном настроении: награда ×2!"
    u["coins"] += reward
    u["last_pet"] = time.time()
    save_data()
    await m.reply(
        f"🫳 Ты погладил(а) Конату по голове, она довольно мурлычет~{bonus}\n"
        f"+{reward} 🪙  Баланс: {u['coins']} 🪙"
    )


@router.message(Command("balance", "bal"))
async def balance(m: Message):
    u = get_user(m.from_user.id)
    left = PET_COOLDOWN - (time.time() - u["last_pet"])
    if left <= 0:
        nxt = "Конату можно гладить прямо сейчас: /konata"
    else:
        nxt = f"Погладить Конату можно через {fmt_wait(left)}"
    items = [f"{ITEMS[k][0]} × {n}" for k, n in u["items"].items() if n > 0 and k in ITEMS]
    inv = "\n".join(items) if items else "пусто"
    await m.reply(f"💰 Баланс: <b>{u['coins']}</b> 🪙\n{nxt}\n\n🎒 Инвентарь:\n{inv}")


@router.message(Command("shop"))
async def shop(m: Message):
    lines = [f"{n} — {p} 🪙" for n, p in ITEMS.values()]
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"{n} · {p} 🪙", callback_data=f"buy:{k}")]
            for k, (n, p) in ITEMS.items()
        ]
    )
    await m.answer(
        "🏪 <b>Магазин Lucky Star</b>\n"
        "Монеты зарабатываются поглаживанием Конаты (/konata).\n\n" + "\n".join(lines),
        reply_markup=kb,
    )


@router.callback_query(F.data.startswith("buy:"))
async def buy(c: CallbackQuery):
    key = c.data.split(":")[1]
    if key not in ITEMS:
        await c.answer()
        return
    name, price = ITEMS[key]
    u = get_user(c.from_user.id)
    u["name"] = c.from_user.full_name
    if u["coins"] < price:
        await c.answer(f"Не хватает монет: нужно {price}, у тебя {u['coins']}", show_alert=True)
        return
    u["coins"] -= price
    u["items"][key] = u["items"].get(key, 0) + 1
    save_data()
    await c.answer(f"Куплено: {name}! Осталось {u['coins']} 🪙", show_alert=True)


@router.message(Command("use"))
async def use_cmd(m: Message):
    u = get_user(m.from_user.id)
    owned = [(k, n) for k, n in u["items"].items() if n > 0 and k in ITEMS]
    if not owned:
        await m.reply("Инвентарь пуст. Загляни в /shop 🏪")
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"{ITEMS[k][0]} × {n}", callback_data=f"use:{k}")]
            for k, n in owned
        ]
    )
    await m.reply("Что использовать?", reply_markup=kb)


@router.callback_query(F.data.startswith("use:"))
async def use_cb(c: CallbackQuery):
    key = c.data.split(":")[1]
    u = get_user(c.from_user.id)
    if key not in USE_EFFECTS or u["items"].get(key, 0) <= 0:
        await c.answer("У тебя этого нет", show_alert=True)
        return
    text, consumed = USE_EFFECTS[key]
    if consumed:
        u["items"][key] -= 1
        save_data()
    await c.answer(text, show_alert=True)


@router.message(Command("gamble"))
async def gamble(m: Message, command: CommandObject):
    u = get_user(m.from_user.id)
    arg = (command.args or "").strip().lower()
    if arg in ("all", "все", "всё"):
        bet = u["coins"]
    elif arg.isdigit():
        bet = int(arg)
    else:
        await m.reply("Напиши ставку: /gamble 50 (или /gamble всё)")
        return
    if bet <= 0 or bet > u["coins"]:
        await m.reply(f"Некорректная ставка. У тебя {u['coins']} 🪙")
        return
    u["name"] = m.from_user.full_name
    if random.random() < 0.5:
        u["coins"] += bet
        result = f"🎉 Выигрыш! +{bet} 🪙"
    else:
        u["coins"] -= bet
        result = f"💸 Проигрыш... −{bet} 🪙"
    save_data()
    await m.reply(f"{result}\nБаланс: {u['coins']} 🪙")


@router.message(Command("pay"))
async def pay(m: Message, command: CommandObject):
    if not m.reply_to_message or not (command.args or "").strip().isdigit():
        await m.reply("Ответь на сообщение человека: /pay 50")
        return
    target = m.reply_to_message.from_user
    amount = int(command.args.strip())
    if target.is_bot or target.id == m.from_user.id:
        await m.reply("Так нельзя 🙅")
        return
    u = get_user(m.from_user.id)
    if amount <= 0 or amount > u["coins"]:
        await m.reply(f"Некорректная сумма. У тебя {u['coins']} 🪙")
        return
    t = get_user(target.id)
    u["coins"] -= amount
    t["coins"] += amount
    u["name"] = m.from_user.full_name
    t["name"] = target.full_name
    save_data()
    await m.answer(f"💸 {mention(m.from_user)} перевёл(а) {amount} 🪙 пользователю {mention(target)}")


@router.message(Command("rich"))
async def rich(m: Message):
    top = sorted(
        ((u.get("name", "???"), u.get("coins", 0)) for u in db["users"].values()),
        key=lambda x: x[1],
        reverse=True,
    )
    top = [t for t in top if t[1] > 0][:5]
    if not top:
        await m.reply("Пока ни у кого нет монет. Погладь Конату: /konata")
        return
    lines = [f"{i}. {html.escape(n)} — {c} 🪙" for i, (n, c) in enumerate(top, 1)]
    await m.answer("🏆 <b>Топ богачей</b>\n" + "\n".join(lines))


# =====================================================================
#  МОДЕРАЦИЯ
# =====================================================================
async def mod_guard(m: Message) -> bool:
    if m.chat.type == "private":
        await m.reply("Это работает только в группах.")
        return False
    if not await is_admin(m):
        await m.reply("Только для админов.")
        return False
    if not m.reply_to_message:
        await m.reply("Ответь командой на сообщение человека.")
        return False
    return True


@router.message(Command("ban"))
async def ban(m: Message):
    if not await mod_guard(m):
        return
    user = m.reply_to_message.from_user
    try:
        await m.bot.ban_chat_member(m.chat.id, user.id)
        await m.answer(f"🔨 {mention(user)} забанен.")
    except Exception as e:
        await m.reply(f"Не вышло: {html.escape(str(e))}")


@router.message(Command("unban"))
async def unban(m: Message):
    if not await mod_guard(m):
        return
    user = m.reply_to_message.from_user
    try:
        await m.bot.unban_chat_member(m.chat.id, user.id, only_if_banned=True)
        await m.answer(f"✅ {mention(user)} разбанен.")
    except Exception as e:
        await m.reply(f"Не вышло: {html.escape(str(e))}")


@router.message(Command("mute"))
async def mute(m: Message, command: CommandObject):
    if not await mod_guard(m):
        return
    minutes = 60
    if command.args and command.args.split()[0].isdigit():
        minutes = int(command.args.split()[0])
    user = m.reply_to_message.from_user
    until = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    try:
        await m.bot.restrict_chat_member(
            m.chat.id, user.id,
            permissions=ChatPermissions(can_send_messages=False),
            until_date=until,
        )
        await m.answer(f"🔇 {mention(user)} в муте на {minutes} мин.")
    except Exception as e:
        await m.reply(f"Не вышло: {html.escape(str(e))}")


@router.message(Command("unmute"))
async def unmute(m: Message):
    if not await mod_guard(m):
        return
    user = m.reply_to_message.from_user
    try:
        await m.bot.restrict_chat_member(
            m.chat.id, user.id,
            permissions=ChatPermissions(
                can_send_messages=True,
                can_send_audios=True,
                can_send_documents=True,
                can_send_photos=True,
                can_send_videos=True,
                can_send_video_notes=True,
                can_send_voice_notes=True,
                can_send_polls=True,
                can_send_other_messages=True,
                can_add_web_page_previews=True,
            ),
        )
        await m.answer(f"🔊 {mention(user)} снова может писать.")
    except Exception as e:
        await m.reply(f"Не вышло: {html.escape(str(e))}")


# =====================================================================
#  ЗАПУСК
# =====================================================================
async def main():
    bot = Bot(TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(router)
    await bot.set_my_commands([
        BotCommand(command="help", description="Список команд"),
        BotCommand(command="milota", description="Милота дня"),
        BotCommand(command="sfw", description="Арт Lucky Star"),
        BotCommand(command="konata", description="Погладить Конату (+монеты)"),
        BotCommand(command="balance", description="Баланс и инвентарь"),
        BotCommand(command="shop", description="Магазин"),
        BotCommand(command="hug", description="Обнять (раз в 15 мин)"),
        BotCommand(command="roast", description="Мягко прожарить"),
        BotCommand(command="fight", description="Дуэль"),
        BotCommand(command="iq", description="IQ на сегодня"),
        BotCommand(command="fortune", description="Предсказание дня"),
        BotCommand(command="who", description="Кто сегодня..."),
        BotCommand(command="vs", description="Битва вариантов"),
        BotCommand(command="excuse", description="Отмазка"),
        BotCommand(command="gamble", description="Рискнуть монетами"),
        BotCommand(command="quiz", description="Викторина"),
        BotCommand(command="rps", description="Камень, ножницы, бумага"),
        BotCommand(command="coin", description="Орёл или решка"),
    ])
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
