"""
Lucky Star Bot ⭐ — милота, игры, экономика, хозяева, промокоды, ивенты, админ-абьюз.
ENV: BOT_TOKEN (обяз.), DATA_PATH, OWNER_ID
"""
import asyncio, hashlib, html, json, logging, os, random, time
from datetime import datetime, timedelta, timezone
import aiohttp
from aiogram import BaseMiddleware, Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatMemberStatus, ParseMode
from aiogram.filters import Command, CommandObject
from aiogram.types import (BotCommand, CallbackQuery, ChatPermissions,
    InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto, Message)

logging.basicConfig(level=logging.INFO)
TOKEN = os.environ["BOT_TOKEN"]
DATA_PATH = os.environ.get("DATA_PATH", "data.json")
OWNER_ID = 8354786114

HUG_COOLDOWN = 15 * 60
PET_COOLDOWN = 3 * 60 * 60
PROMO_CREATE_COST = 100
KONATA_MAX_LEVEL = 10
KONATA_UPGRADE_BASE = 150
KONATA_UPGRADE_GROWTH = 1.6
KONATA_BONUS_PER_LEVEL = 0.15
KONATA_CD_REDUCE_PER_LEVEL = 0.05
KONATA_EVENT_CHANCE_BASE = 0.10
KONATA_EVENT_CHANCE_PER_LEVEL = 0.02
ALLOW_CHAT_ADMIN_EVENTS = True
TRIGGER_CHANCE = 0.35
COMMAND_COOLDOWN = 10

router = Router()


def _atomic_write(path, payload):
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(payload); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)


def load_data():
    try:
        with open(DATA_PATH, encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        raw = {}
    if "users" not in raw:
        raw = {"users": raw, "chats": {}}
    raw.setdefault("chats", {}); raw.setdefault("promos", {}); raw.setdefault("events", {})
    return raw


db = load_data()


def save_data():
    try:
        _atomic_write(DATA_PATH, json.dumps(db, ensure_ascii=False))
    except Exception:
        logging.exception("save failed")


def get_user(uid):
    u = db["users"].setdefault(str(uid), {})
    for k, v in (("coins", 0), ("last_pet", 0), ("last_hug", 0), ("hugs", 0),
                 ("items", {}), ("konata_level", 1), ("owner", None), ("pets", []),
                 ("promos_used", []), ("promos_created", [])):
        u.setdefault(k, v)
    return u


def remember(chat_id, user):
    chat = db["chats"].setdefault(str(chat_id), {})
    if chat.get(str(user.id)) != user.full_name:
        chat[str(user.id)] = user.full_name; save_data()


def is_owner(uid):
    return bool(OWNER_ID) and uid == OWNER_ID


class Track(BaseMiddleware):
    async def __call__(self, handler, event, data):
        try:
            if event.chat.type in ("group", "supergroup") and event.from_user and not event.from_user.is_bot:
                remember(event.chat.id, event.from_user)
        except Exception:
            pass
        return await handler(event, data)


router.message.outer_middleware(Track())
_command_cooldowns = {}


class CommandCooldown(BaseMiddleware):
    async def __call__(self, handler, event, data):
        try:
            uid = event.from_user.id if event.from_user else None
        except Exception:
            uid = None
        if uid and is_owner(uid):
            return await handler(event, data)
        key = None
        if isinstance(event, Message):
            text = event.text or ""
            if text.startswith("/"):
                key = f"cmd:{text.split()[0].split('@')[0].lower()}"
        elif isinstance(event, CallbackQuery):
            key = f"cb:{event.data}"
        if key and uid:
            if key in ("cmd:/start", "cmd:/help"):
                return await handler(event, data)
            now = time.time(); last = _command_cooldowns.get((uid, key), 0)
            left = COMMAND_COOLDOWN - (now - last)
            if left > 0:
                if isinstance(event, CallbackQuery):
                    try: await event.answer(f"⏳ Подожди {int(left)+1} сек.", show_alert=True)
                    except Exception: pass
                else:
                    try: await event.reply(f"⏳ Подожди {int(left)+1} сек перед повторной командой.")
                    except Exception: pass
                return
            _command_cooldowns[(uid, key)] = now
        return await handler(event, data)


router.message.outer_middleware(CommandCooldown())
router.callback_query.outer_middleware(CommandCooldown())

CHARS = {
    "konata": {"name": "Коната", "tag": "izumi_konata", "emoji": "🎮"},
    "kagami": {"name": "Кагами", "tag": "hiiragi_kagami", "emoji": "💢"},
    "tsukasa": {"name": "Цукаса", "tag": "hiiragi_tsukasa", "emoji": "🌷"},
    "miyuki": {"name": "Миюки", "tag": "takara_miyuki", "emoji": "🌸"},
}
ALIASES = {"коната": "konata", "konata": "konata", "кагами": "kagami", "kagami": "kagami",
           "цукаса": "tsukasa", "tsukasa": "tsukasa", "миюки": "miyuki", "miyuki": "miyuki"}
TRIGGERS = {"коната": "Коната замечена! 🎮 Ахоге на месте.", "кагами": "Кагами фыркнула: «Бака!» 💢",
            "цукаса": "Цукаса улыбнулась и помахала 🌷", "миюки": "Миюки поправила очки: «Интересно...» 🌸",
            "ахоге": "Ахоге проснулось 🌱✨", "корнет": "Чоколя-корнет! 🥐 Коната уже бежит.",
            "бака": "«Бака!» 💢 Кагами одобряет.", "милота": "Уровень милоты повышен 🌸",
            "ня": "Ня~ 🐾", "сова": "Сова где-то ухнула 🦉"}
MILOTA_HEADERS = ["🌸 Порция милоты", "☁️ Минутка уюта", "🍓 Мимими-время",
                  "✨ Доза тепла", "🫧 Уютный момент", "🌈 Кусочек радости"]
MILOTA_SCENES = {
    "konata": ["Коната обещала себе «прилечь на минутку» после уроков. Проснулась уже утром, а ахоге довольно торчит 🌱",
               "Коната обменяла чоколя-корнет на спойлер и осталась в полном восторге. Друг тоже 🥐",
               "Коната делает вид, что внимательно слушает урок, а сама мысленно проходит босса 🎮",
               "Коната увидела скидку на любимую игру и запрыгала так, что чуть не потеряла ахоге ✨",
               "Коната сорок минут рассказывает Кагами, почему аниме это искусство. Кагами всё ещё держится 🎨",
               "Коната засыпает прямо за партой и улыбается во сне. Наверное, ей снится корнет 😴"],
    "kagami": ["Кагами делает вид, что ей всё равно, а сама третий раз проверяет телефон: вдруг Коната написала 💢",
               "Кагами ворчит «я не цундере!» и при этом заботливо поправляет Конате воротник 🎀",
               "Кагами на диете, но один маленький кусочек торта «не считается» 🍰",
               "Кагами тайком читает любимую книгу и делает вид, что ничего не было 📚",
               "Кагами злится на шутки Конаты, но улыбку спрятать не получилось 😤💕",
               "Кагами тихо радуется хорошей оценке и чуть-чуть задирает нос ✨"],
    "tsukasa": ["Цукаса печёт печенье: половину роняет, вторую съедает от волнения. Счастья всё равно полные карманы 🍪",
                "Цукаса зевает на уроке и прикрывает рот ладошкой. Не получилось, зато выглядит очень мило 🥱",
                "Цукаса обнимает плюшевую игрушку и шепчет ей секреты. Игрушка никому не расскажет 🧸",
                "Цукаса путает расписание, но улыбается так, что никто не может сердиться 🌷",
                "Цукаса рисует сердечки на полях тетради и делает вид, что это формулы ✏️💗",
                "Цукаса тихонько берёт Кагами за рукав. Ей просто приятно, что сестра рядом 🫶"],
    "miyuki": ["Миюки объясняет что-то очень научное, все кивают, понимает только она. Зато как красиво! 🔬",
               "Миюки в очередной раз потерялась, но спокойно улыбается: «Это тоже маршрут» 🗺️",
               "Миюки аккуратно складывает зонтик, пока остальные бегут от дождя ☔",
               "Миюки смотрит на сладости: диета и желание сражаются, как в финальном бою 🍩",
               "Миюки случайно говорит что-то очень милое и сама смущается 🌸",
               "Миюки читает книгу под деревом, ветер перелистывает страницы так красиво, что хоть рисуй 📖"],
    "all": ["Девочки обедают вместе: Коната ворует корнет, Кагами возмущается, Цукаса смеётся, Миюки наливает чай 🍵",
            "Закат красит небо розовым. Четыре подруги идут домой и молчат, и это самое уютное молчание 🌇",
            "Коната предлагает «ещё одну партию», и все соглашаются, потому что отказать ей невозможно 🎲",
            "Дождливый день: четыре зонтика, три смеха и одна потерявшаяся Миюки ☔",
            "Кагами притворяется строгой, Цукаса делает вид, что верит, Коната делает вид, что не замечает. Идеальный вечер 🌙"],
}
CHARACTERS = [("Коната Идзуми", "Ленивая отаку с ахоге. Живёт играми и аниме, спит на уроках, обожает чоколя-корнет 🥐"),
              ("Кагами Хиираги", "Серьёзная отличница-цундере. Ворчит на всех, но очень заботливая 💢"),
              ("Цукаса Хиираги", "Младшая близняшка Кагами. Мягкая, рассеянная и безумно милая 🌷"),
              ("Миюки Такара", "Умница в очках. Добрая, элегантная, чуточку не от мира сего 🌸")]
BALL = ["Да, конечно! ✨", "Однозначно да!", "Скорее всего да 👍", "Звёзды говорят: да 🌟",
        "Пока не ясно, спроси позже 🔮", "Лучше не рассчитывай 🤔", "Мой ответ — нет ❌",
        "Даже Кагами бы сказала «нет» 💢", "Коната бы ответила, но она уснула 😴"]
ROASTS = ["{t} спит на уроках лучше, чем сама Коната 😴", "{t}, ты как Wi-Fi в метро: все видят, но подключиться не могут 📶",
          "У {t} уровень мотивации как у Конаты в понедельник утром 🛌", "{t} ориентируется на местности хуже Миюки 🗺️",
          "{t} роняет вещи так, будто тренируется с Цукасой 🍪", "{t} врёт, что «ещё одну серию и спать», уже третий сезон 📺",
          "Мозг {t} сейчас: «Загрузка... 99%... ошибка» 🥴", "{t} ворчит больше, чем Кагами, а милоты — как у Цукасы 💢🌷"]
COMPLIMENTS = ["{t}, ты милее чоколя-корнета! 🥐", "{t}, рядом с тобой даже Кагами не может ворчать 💕",
               "{t}, у тебя ахоге мощнее, чем у Конаты! 🌱", "{t}, ты как новая серия любимого аниме: все ждут 🌟",
               "{t}, с тобой уютнее, чем в кружке с Цукасой 🫶", "{t}, ты умничка уровня Миюки! 🌸"]
EXCUSES = ["Моя домашка превратилась в чоколя-корнет, и я её съел(а) 🥐", "Я учился(ась), но тут вышла новая серия 📺",
           "Ахоге подсказало мне, что сегодня делать ничего не надо 🌱", "Кот съел... а, нет, у меня нет кота 🐈",
           "Я был(а) заблокирован(а) в ванной, как Миюки в лабиринте 🗺️", "Домашка была на том устройстве, которое не заряжено 🔋",
           "Меня отвлекла игра. Надеюсь, вы понимаете 🎮"]
FORTUNES = ["Сегодня тебя ждёт неожиданный чоколя-корнет 🥐", "Не откладывай дела на потом... хотя Коната бы так и сделала 😴",
            "Кто-то сегодня скажет тебе «бака!», и это будет комплимент 💢", "День хорош для сна. Точнее, для дневного сна 🛌",
            "Тебя ждёт тёплая встреча с кем-то милым 🌷", "Сегодня удача на твоей стороне, особенно в играх 🎮",
            "Остерегайся спойлеров, они повсюду 📺", "Ты найдёшь потерянную вещь там, где меньше всего ждёшь 🔍"]
ANIME = ["Azumanga Daioh — школьные будни 🏫", "K-On! — музыкальный клуб, чай и сладости 🎸", "Nichijou — абсурдный юмор 🤪",
         "Konosuba — приключения с бесполезными героями 🧙", "Barakamon — уют и деревня 🌾", "Non Non Biyori — спокойная жизнь 🌻",
         "Gintama — комедия, которая слишком хороша 🍓", "Bocchi the Rock! — смешно и трогательно 🎸",
         "Hyouka — детективы в школьном клубе 🔎", "One Punch Man — один удар 👊"]
FIGHT_MOVES = [("бросает чоколя-корнетом", 8, 20), ("делает ахоге-атаку", 10, 22),
               ("включает аниме на всю громкость", 5, 15), ("зачитывает конспект Миюки вслух", 12, 25),
               ("кричит «бака!»", 6, 18), ("спойлерит финал сериала", 10, 20), ("подкрадывается с подушкой Цукасы", 7, 17)]
VS_REASONS = ["потому что съел(а) последний корнет 🥐", "потому что у него(неё) ахоге мощнее 🌱",
              "потому что соперник уснул прямо посреди боя 😴", "потому что Кагами сказала «бака» 💢",
              "потому что победитель знает все спойлеры 📺", "потому что это судьба ⭐"]
METERS = {"tsundere": ("Уровень цундере", "💢"), "otaku": ("Уровень отаку", "🎮"),
          "lazy": ("Уровень лени", "😴"), "ahoge": ("Мощность ахоге", "🌱"), "kawaii": ("Уровень милоты", "🌸")}
ACTIONS = {"pat": ("🫳", "гладит по голове"), "highfive": ("🙌", "даёт пять"), "poke": ("👉", "тыкает пальцем в"),
           "feed": ("🥐", "кормит чоколя-корнетом"), "boop": ("🐽", "бупает по носу"),
           "bonk": ("🔨", "бонкает"), "cheer": ("🎉", "поздравляет")}
OWNER_ACTIONS = {
    "hug": ["🤗 {a} крепко обнимает {b}: «Ты самый лучший(ая) на свете!» 💕",
            "🤗 {a} обнимает {b} так тепло, что даже Кагами умилилась 💢💕",
            "🤗 {a} и {b} обнимаются. Уровень милоты в чате повышен 🌸"],
    "pat": ["🫳 {a} гладит {b} по голове: «Умничка моя~» 🌱",
            "🫳 {a} нежно гладит {b}. Ахоге довольно шевелится ✨",
            "🫳 {a} гладит {b} и шепчет: «Ты моё солнышко» ☀️"],
    "feed": ["🥐 {a} кормит {b} чоколя-корнетом: «Кушай, маленький(ая)» 💕",
             "🥐 {a} протягивает {b} корнет. {b} счастлив(а)! ✨",
             "🥐 {a} кормит {b}: «Это тебе, самое вкусное» 🍓"],
    "boop": ["🐽 {a} бупает {b} по носу: «Буп!» 💗",
             "🐽 {a} нежно бупает {b}. {b} хихикает 🌸",
             "🐽 {a} бупает {b}: «Ты слишком милый(ая), это незаконно!» ✨"]}
QUIZ = [("Кто сестра-близняшка Кагами?", ["Цукаса", "Миюки", "Минами"], 0),
        ("Фирменная деталь причёски Конаты?", ["Ахоге (торчащий волосок)", "Два хвостика", "Чёлка-каре"], 0),
        ("Кто носит очки и отлично учится?", ["Кагами", "Миюки", "Коната"], 1),
        ("Чем увлекается Коната?", ["Спортом", "Аниме и играми", "Шитьём"], 1),
        ("Кто из близняшек старшая?", ["Цукаса", "Кагами"], 1),
        ("Какое лакомство обожает Коната?", ["Чоколя-корнет", "Тирамису", "Моти с фасолью"], 0)]
RPS = {"rock": "🪨 Камень", "paper": "📄 Бумага", "scissors": "✂️ Ножницы"}
RPS_BEATS = {"rock": "scissors", "scissors": "paper", "paper": "rock"}
ITEMS = {"cornet": ("🥐 Чоколя-корнет", 30), "ribbon": ("🎀 Ленточка Цукасы", 200),
         "console": ("🎮 Приставка Конаты", 500), "cigs": ("🚬 Сигареты", 100), "lighter": ("🔥 Зажигалка", 150)}
USE_EFFECTS = {"cornet": ("Ты съел(а) чоколя-корнет. Коната одобрительно кивает 🥐", True),
               "ribbon": ("Ты повязал(а) ленточку Цукасы: милота +100 🎀", False),
               "console": ("Ты рубишься в приставку до утра. Коната гордится тобой 🎮", False),
               "cigs": ("💢 Кагами конфисковала сигареты: «Курить вредно, бака!»", True),
               "lighter": ("💢 Кагами конфисковала зажигалку: «Это не игрушка!»", True)}
KONATA_EVENTS = [("×3", 3, "🌟 Коната в отличном настроении! Награда ×3"),
                 ("×4", 4, "💫 Коната прыгает от радости! Награда ×4"),
                 ("×3", 3, "🎮 Коната выиграла босса и делится радостью! Награда ×3"),
                 ("×4", 4, "🥐 Коната нашла запас корнетов и угощает! Награда ×4")]
EVENT_TYPES = {"x2": {"mult": 2, "text": "🎉 Ивент: ×2 к награде за Конату!"},
               "x3": {"mult": 3, "text": "🎉 Ивент: ×3 к награде за Конату!"},
               "x4": {"mult": 4, "text": "🎉 Ивент: ×4 к награде за Конату!"},
               "coins_rain": {"mult": 1, "text": "🌧 Ивент: денежный дождь!"},
               "lucky": {"mult": 1, "text": "🍀 Ивент: удача! Повышен шанс события."}}


def mention(u): return f'<a href="tg://user?id={u.id}">{html.escape(u.full_name)}</a>'
def mention_id(uid, name): return f'<a href="tg://user?id={uid}">{html.escape(name)}</a>'
def get_target(m, cmd):
    if m.reply_to_message: return mention(m.reply_to_message.from_user)
    if cmd.args: return html.escape(cmd.args.strip())
    return None
def percent(text): return int(hashlib.md5(text.encode()).hexdigest(), 16) % 101
def daily_rng(uid, tag):
    return random.Random(f"{tag}:{uid}:{datetime.now(timezone.utc).strftime('%Y-%m-%d')}")
def bar(p):
    f = p // 10
    return "💗" * f + "🤍" * (10 - f)
def fmt_wait(sec):
    m = int(sec // 60) + 1; h, mn = divmod(m, 60)
    return f"{h} ч {mn} мин" if h else f"{mn} мин"
async def is_admin(m):
    member = await m.bot.get_chat_member(m.chat.id, m.from_user.id)
    return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR)
def get_event_mult(chat_id):
    now = time.time(); mult, text = 1, None
    for key in (f"chat:{chat_id}", "global"):
        ev = db["events"].get(key)
        if not ev: continue
        if ev.get("until", 0) <= now:
            db["events"].pop(key, None); save_data(); continue
        if ev.get("mult", 1) > mult: mult, text = ev["mult"], ev.get("text")
    return mult, text

HELP = ("Привет! Я фан-бот Lucky Star ⭐\n\n"
    "<b>Милота</b>\n/milota, /char, /sfw, /anime\n\n"
    "<b>Действия</b> (ответом): /hug (15 мин), /pat, /highfive, /poke, /feed, /boop, /bonk, /cheer, /tophug\n\n"
    "<b>Хозяева</b>\n/xozain, /mypets, /myowner, /toppets, /topkonata\n\n"
    "<b>Мемы</b>\n/roast, /compliment, /iq, /tsundere, /otaku, /lazy, /ahoge, /kawaii, /fortune, /excuse, /who, /vs, /fight, /f\n\n"
    "<b>Игры</b>\n/coin, /dice, /slot, /rps, /quiz, /8ball, /choose, /rate, /ship\n\n"
    "<b>Экономика</b>\n/konata, /upgrade, /balance, /shop, /use, /gamble, /pay, /rich\n\n"
    f"<b>Промокоды</b>\n/promo create <код> <сумма> [лимит] [дней] (стоит {PROMO_CREATE_COST} 🪙)\n/promo use <код>, /promo list\n\n"
    "<b>Ивенты</b>\n/event start <x2|x3|x4|coins_rain|lucky> <минуты>\n/event stop\n\n"
    "<b>Админы:</b> /ban, /unban, /mute, /unmute\n"
    "<b>Владелец:</b> /give, /take, /setcoins, /forcepet, /forceowner, /broadcast\n\n"
    f"⏳ Кулдаун: {COMMAND_COOLDOWN} сек (кроме /start, /help и владельца).")


@router.message(Command("start", "help"))
async def start(m: Message): await m.answer(HELP)


def milota_text(key):
    scene = random.choice(MILOTA_SCENES.get(key, MILOTA_SCENES["all"]))
    who = f"{CHARS[key]['emoji']} <b>{CHARS[key]['name']}</b>" if key in CHARS else "⭐ <b>Lucky Star</b>"
    p = random.randint(72, 100)
    return f"{random.choice(MILOTA_HEADERS)}\n\n{who}\n<i>{scene}</i>\n\n{bar(p)}  <b>{p}%</b> милоты"


def milota_kb():
    chars = [InlineKeyboardButton(text=f"{c['emoji']} {c['name']}", callback_data=f"milota:{k}") for k, c in CHARS.items()]
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔄 Ещё милоты", callback_data="milota:all")], chars[:2], chars[2:]])


@router.message(Command("milota"))
async def milota(m: Message, command: CommandObject):
    key = ALIASES.get((command.args or "").strip().lower(), "all")
    await m.answer(milota_text(key), reply_markup=milota_kb())


@router.callback_query(F.data.startswith("milota:"))
async def milota_cb(c: CallbackQuery):
    key = c.data.split(":")[1]
    if key != "all" and key not in CHARS: await c.answer(); return
    try: await c.message.edit_text(milota_text(key), reply_markup=milota_kb())
    except Exception: pass
    await c.answer()


@router.message(Command("char"))
async def char(m: Message):
    name, desc = random.choice(CHARACTERS)
    await m.answer(f"⭐ <b>{name}</b>\n{desc}")


@router.message(Command("anime"))
async def anime(m: Message): await m.reply("📺 Посмотри: " + random.choice(ANIME))


ART_EXT = ("jpg", "jpeg", "png", "webp")


async def fetch_art(key):
    tag = CHARS[key]["tag"] if key in CHARS else "lucky_star"
    async with aiohttp.ClientSession(headers={"User-Agent": "LuckyStarBot/3.0"}) as session:
        for page in (random.randint(1, 15), random.randint(1, 4), 1):
            try:
                async with session.get("https://safebooru.donmai.us/posts.json",
                    params={"tags": f"{tag} order:score", "limit": 20, "page": page},
                    timeout=aiohttp.ClientTimeout(total=15)) as r:
                    if r.status != 200: continue
                    posts = await r.json()
            except Exception: continue
            good = [p for p in posts if isinstance(p, dict) and p.get("file_ext") in ART_EXT
                    and p.get("rating") in (None, "g") and (p.get("large_file_url") or p.get("file_url"))]
            if good:
                p = random.choice(good)
                return {"url": p.get("large_file_url") or p.get("file_url"), "id": p.get("id"),
                        "score": p.get("score", 0), "artist": p.get("tag_string_artist", "")}
    return None


def art_caption(art, key):
    who = CHARS[key]["name"] if key in CHARS else "Lucky Star"
    lines = [f"⭐ <b>{who}</b>"]
    artists = [a.replace("_", " ") for a in art["artist"].split()[:2]]
    if artists: lines.append("🎨 Автор: " + html.escape(", ".join(artists)))
    lines.append(f"❤️ Рейтинг: {art['score']}")
    return "\n".join(lines)


def art_kb(key, post_id):
    chars = [InlineKeyboardButton(text=c["emoji"], callback_data=f"sfw:{k}") for k, c in CHARS.items()]
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Ещё", callback_data=f"sfw:{key}"),
         InlineKeyboardButton(text="🔗 Оригинал", url=f"https://safebooru.donmai.us/posts/{post_id}")],
        chars + [InlineKeyboardButton(text="⭐ Все", callback_data="sfw:all")]])


@router.message(Command("sfw"))
async def sfw(m: Message, command: CommandObject):
    key = ALIASES.get((command.args or "").strip().lower(), "all")
    art = await fetch_art(key)
    if not art: await m.reply("Не получилось достать арт 😢"); return
    await m.answer_photo(art["url"], caption=art_caption(art, key), reply_markup=art_kb(key, art["id"]))


@router.callback_query(F.data.startswith("sfw:"))
async def sfw_cb(c: CallbackQuery):
    key = c.data.split(":")[1]
    if key != "all" and key not in CHARS: await c.answer(); return
    await c.answer("Ищу арт... 🔍")
    art = await fetch_art(key)
    if not art: await c.message.answer("Не получилось достать арт 😢"); return
    try:
        await c.message.edit_media(InputMediaPhoto(media=art["url"], caption=art_caption(art, key), parse_mode=ParseMode.HTML),
            reply_markup=art_kb(key, art["id"]))
    except Exception:
        await c.message.answer_photo(art["url"], caption=art_caption(art, key), reply_markup=art_kb(key, art["id"]))


@router.message(Command("hug"))
async def hug(m: Message, command: CommandObject):
    u = get_user(m.from_user.id)
    left = HUG_COOLDOWN - (time.time() - u["last_hug"])
    if left > 0: await m.reply(f"Обнимашки перезаряжаются 🤗 Подожди ещё {fmt_wait(left)}."); return
    target = get_target(m, command)
    if not target: await m.reply("Ответь на сообщение или напиши /hug @ник"); return
    u["last_hug"] = time.time(); u["hugs"] += 1; u["name"] = m.from_user.full_name; save_data()
    if m.reply_to_message:
        tu = get_user(m.reply_to_message.from_user.id)
        if tu.get("owner") == m.from_user.id or u.get("owner") == m.reply_to_message.from_user.id:
            await m.answer(random.choice(OWNER_ACTIONS["hug"]).format(
                a=mention(m.from_user), b=mention(m.reply_to_message.from_user))); return
    await m.answer(f"🤗 {mention(m.from_user)} крепко обнимает {target}!")


@router.message(Command("tophug"))
async def tophug(m: Message):
    top = sorted(((u.get("name", "???"), u.get("hugs", 0)) for u in db["users"].values()), key=lambda x: x[1], reverse=True)
    top = [t for t in top if t[1] > 0][:5]
    if not top: await m.reply("Пока никто никого не обнимал 🥺"); return
    await m.answer("🏆 <b>Топ обнимателей</b>\n" + "\n".join(f"{i}. {html.escape(n)} — {c} 🤗" for i, (n, c) in enumerate(top, 1)))


@router.message(Command(*ACTIONS))
async def action(m: Message, command: CommandObject):
    emoji, verb = ACTIONS[command.command.lower()]
    target = get_target(m, command)
    if not target: await m.reply(f"Ответь на сообщение или напиши /{command.command} @ник"); return
    if m.reply_to_message:
        u = get_user(m.from_user.id); tu = get_user(m.reply_to_message.from_user.id)
        cmd = command.command.lower()
        if (tu.get("owner") == m.from_user.id or u.get("owner") == m.reply_to_message.from_user.id) and cmd in OWNER_ACTIONS:
            await m.answer(random.choice(OWNER_ACTIONS[cmd]).format(
                a=mention(m.from_user), b=mention(m.reply_to_message.from_user))); return
    await m.answer(f"{emoji} {mention(m.from_user)} {verb} {target}!")


@router.message(Command("xozain"))
async def xozain(m: Message, command: CommandObject):
    if not m.reply_to_message: await m.reply("Ответь на сообщение человека."); return
    target = m.reply_to_message.from_user
    if target.is_bot or target.id == m.from_user.id: await m.reply("Так нельзя 🙅"); return
    if get_user(m.from_user.id).get("owner") == target.id: await m.reply("Этот человек уже твой хозяин 💕"); return
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Принять", callback_data=f"own:yes:{m.from_user.id}"),
        InlineKeyboardButton(text="❌ Отклонить", callback_data=f"own:no:{m.from_user.id}")]])
    await m.answer(f"💌 {mention(m.from_user)} приглашает {mention(target)} стать хозяином!\n{mention(target)}, принимаешь?", reply_markup=kb)


@router.callback_query(F.data.startswith("own:"))
async def xozain_cb(c: CallbackQuery):
    _, ans, uid = c.data.split(":"); uid = int(uid)
    if ans == "no": await c.message.edit_text("❌ Приглашение отклонено."); await c.answer(); return
    if c.from_user.id == uid: await c.answer("Нельзя принять своё же приглашение 🙅", show_alert=True); return
    owner = get_user(c.from_user.id); pet = get_user(uid)
    owner["name"] = c.from_user.full_name; pet["owner"] = c.from_user.id
    if uid not in owner["pets"]: owner["pets"].append(uid)
    save_data()
    await c.message.edit_text(f"💕 {mention(c.from_user)} теперь хозяин(ка) {mention_id(uid, pet.get('name', 'питомца'))}!\n"
                              f"/hug, /pat, /feed, /boop теперь с милыми словами 🥰")
    await c.answer("Принято!")


@router.message(Command("mypets"))
async def mypets(m: Message):
    pets = get_user(m.from_user.id).get("pets", [])
    if not pets: await m.reply("У тебя пока нет питомцев. Позови: /xozain"); return
    lines = [f"• {mention_id(pid, db['users'].get(str(pid), {}).get('name', str(pid)))}" for pid in pets[:20]]
    await m.answer("🐾 <b>Твои питомцы</b>\n" + "\n".join(lines))


@router.message(Command("myowner"))
async def myowner(m: Message):
    oid = get_user(m.from_user.id).get("owner")
    if not oid: await m.reply("У тебя пока нет хозяина. /xozain"); return
    await m.answer(f"💕 Твой хозяин: {mention_id(oid, db['users'].get(str(oid), {}).get('name', str(oid)))}")


@router.message(Command("toppets"))
async def toppets(m: Message):
    top = sorted(((u.get("name", "???"), len(u.get("pets", []))) for u in db["users"].values()), key=lambda x: x[1], reverse=True)
    top = [t for t in top if t[1] > 0][:5]
    if not top: await m.reply("Пока ни у кого нет питомцев 🐾"); return
    await m.answer("🏆 <b>Топ хозяев</b>\n" + "\n".join(f"{i}. {html.escape(n)} — {c} 🐾" for i, (n, c) in enumerate(top, 1)))


@router.message(Command("topkonata"))
async def topkonata(m: Message):
    top = sorted(((u.get("name", "???"), u.get("konata_level", 1)) for u in db["users"].values()), key=lambda x: x[1], reverse=True)
    top = [t for t in top if t[1] > 1][:5]
    if not top: await m.reply("Пока никто не улучшал Конату. /upgrade"); return
    await m.answer("🏆 <b>Топ по уровню Конаты</b>\n" + "\n".join(f"{i}. {html.escape(n)} — ур. {c} 🎮" for i, (n, c) in enumerate(top, 1)))


@router.message(Command("roast"))
async def roast(m: Message, command: CommandObject):
    await m.answer("🔥 " + random.choice(ROASTS).format(t=get_target(m, command) or mention(m.from_user)))


@router.message(Command("compliment"))
async def compliment(m: Message, command: CommandObject):
    await m.answer("💖 " + random.choice(COMPLIMENTS).format(t=get_target(m, command) or mention(m.from_user)))


@router.message(Command("excuse"))
async def excuse(m: Message): await m.reply("📝 " + random.choice(EXCUSES))


@router.message(Command("fortune"))
async def fortune(m: Message):
    rng = daily_rng(m.from_user.id, "fortune")
    await m.reply(f"🔮 <b>Предсказание</b>\n{rng.choice(FORTUNES)}\n\n🍀 Счастливое число: {rng.randint(1, 99)}")


@router.message(Command("iq"))
async def iq(m: Message):
    user = m.reply_to_message.from_user if m.reply_to_message else m.from_user
    v = daily_rng(user.id, "iq").randint(40, 170)
    verdict = "Коната в режиме сна 😴" if v < 70 else "Нормально 🙂" if v < 100 else "Почти Миюки 🌸" if v < 130 else "ГЕНИЙ! Кагами в шоке 💢"
    await m.reply(f"🧠 IQ у {mention(user)}: <b>{v}</b>\n{verdict}")


@router.message(Command(*METERS))
async def meter(m: Message, command: CommandObject):
    title, emoji = METERS[command.command.lower()]
    user = m.reply_to_message.from_user if m.reply_to_message else m.from_user
    p = daily_rng(user.id, command.command.lower()).randint(0, 100)
    await m.reply(f"{emoji} {title} у {mention(user)}: <b>{p}%</b>\n{bar(p)}")


@router.message(Command("who"))
async def who(m: Message, command: CommandObject):
    if m.chat.type == "private": await m.reply("Только в группах."); return
    if not command.args: await m.reply("Напиши: /who сегодня самый сонный"); return
    members = db["chats"].get(str(m.chat.id), {})
    if len(members) < 2: await m.reply("Я пока мало кого знаю 💬"); return
    uid, name = random.choice(list(members.items()))
    await m.answer(f"🎯 {html.escape(command.args.strip())}: {mention_id(uid, name)}")


@router.message(Command("vs"))
async def versus(m: Message, command: CommandObject):
    opts = [o.strip() for o in (command.args or "").split("|") if o.strip()]
    if len(opts) < 2: await m.reply("Напиши: /vs пицца | суши"); return
    a, b = html.escape(opts[0]), html.escape(opts[1])
    await m.answer(f"⚔️ {a} против {b}\n🏆 Побеждает: <b>{random.choice([a, b])}</b> — {random.choice(VS_REASONS)}")


@router.message(Command("fight"))
async def fight(m: Message, command: CommandObject):
    if m.reply_to_message: b_name = mention(m.reply_to_message.from_user)
    elif command.args: b_name = html.escape(command.args.strip())
    else: await m.reply("Ответь на сообщение или /fight @ник"); return
    names = [mention(m.from_user), b_name]; hp = [100, 100]; turn = random.randint(0, 1); lines = []
    for _ in range(10):
        move, lo, hi = random.choice(FIGHT_MOVES); dmg = random.randint(lo, hi); tgt = 1 - turn
        hp[tgt] = max(0, hp[tgt] - dmg); lines.append(f"{names[turn]} {move} (−{dmg}) → {hp[tgt]} HP")
        if hp[tgt] == 0: break
        turn = tgt
    result = "🤝 Ничья!" if hp[0] == hp[1] else f"🏆 Победитель: {names[0] if hp[0] > hp[1] else names[1]}!"
    await m.answer("⚔️ <b>Дуэль!</b>\n\n" + "\n".join(lines) + f"\n\n{result}")


f_votes = {}


@router.message(Command("f"))
async def press_f(m: Message, command: CommandObject):
    what = html.escape(command.args.strip()) if command.args else "..."
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="F", callback_data="f:press")]])
    await m.answer(f"Press F: <b>{what}</b>", reply_markup=kb)


@router.callback_query(F.data == "f:press")
async def press_f_cb(c: CallbackQuery):
    key = (c.message.chat.id, c.message.message_id); voters = f_votes.setdefault(key, set())
    if c.from_user.id in voters: await c.answer("Ты уже нажал F 🫡"); return
    voters.add(c.from_user.id)
    await c.message.edit_text(f"{c.message.html_text.split(chr(10)+chr(10))[0]}\n\nF нажали: {len(voters)} 🫡", reply_markup=c.message.reply_markup)
    await c.answer("F 🫡")


@router.message(Command("coin"))
async def coin(m: Message): await m.reply(random.choice(["🦅 Орёл!", "🪙 Решка!"]))


@router.message(Command("dice"))
async def dice(m: Message): await m.answer_dice()


@router.message(Command("slot"))
async def slot(m: Message):
    sent = await m.answer_dice(emoji="🎰"); await asyncio.sleep(3)
    await m.reply("🎉 ДЖЕКПОТ!" if sent.dice.value == 64 else "Не повезло... 🎰")


@router.message(Command("8ball"))
async def eight_ball(m: Message, command: CommandObject):
    if not command.args: await m.reply("Задай вопрос: /8ball Будет весело?"); return
    await m.reply("🔮 " + random.choice(BALL))


@router.message(Command("rate"))
async def rate(m: Message, command: CommandObject):
    if not command.args: await m.reply("Что оценить? /rate мой день"); return
    await m.reply(f"⭐ {html.escape(command.args.strip())} — {percent(command.args.strip().lower())}/100")


@router.message(Command("choose"))
async def choose(m: Message, command: CommandObject):
    opts = [o.strip() for o in (command.args or "").split("|") if o.strip()]
    if len(opts) < 2: await m.reply("Напиши: /choose пицца | суши"); return
    await m.reply(f"🎯 Я выбираю: <b>{html.escape(random.choice(opts))}</b>")


@router.message(Command("ship"))
async def ship(m: Message, command: CommandObject):
    if m.reply_to_message:
        a, b = m.from_user, m.reply_to_message.from_user
        names = f"{mention(a)} 💞 {mention(b)}"; key = "".join(sorted([str(a.id), str(b.id)]))
    elif command.args and len(command.args.split()) >= 2:
        parts = command.args.split()[:2]; names = f"{html.escape(parts[0])} 💞 {html.escape(parts[1])}"
        key = "".join(sorted(p.lower() for p in parts))
    else: await m.reply("Ответь на сообщение или /ship имя1 имя2"); return
    p = percent(key); await m.answer(f"{names}\n{bar(p)}\nСовместимость: <b>{p}%</b>")


@router.message(Command("rps"))
async def rps(m: Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=RPS[k], callback_data=f"rps:{k}") for k in RPS]])
    await m.answer("Камень, ножницы, бумага! 👇", reply_markup=kb)


@router.callback_query(F.data.startswith("rps:"))
async def rps_answer(c: CallbackQuery):
    mine = c.data.split(":")[1]; bot = random.choice(list(RPS))
    result = "Ничья 🤝" if mine == bot else "Ты победил! 🎉" if RPS_BEATS[mine] == bot else "Я победила! 😎"
    await c.message.edit_text(f"Ты: {RPS[mine]}\nЯ: {RPS[bot]}\n\n{result}", reply_markup=None); await c.answer()


@router.message(Command("quiz"))
async def quiz(m: Message):
    qid = random.randrange(len(QUIZ)); q, opts, _ = QUIZ[qid]
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=o, callback_data=f"quiz:{qid}:{i}")] for i, o in enumerate(opts)])
    await m.answer(f"❓ <b>{html.escape(q)}</b>", reply_markup=kb)


@router.callback_query(F.data.startswith("quiz:"))
async def quiz_answer(c: CallbackQuery):
    _, qid, idx = c.data.split(":"); q, opts, correct = QUIZ[int(qid)]; ok = int(idx) == correct
    verdict = "✅ Верно!" if ok else f"❌ Неверно. Правильный: {html.escape(opts[correct])}"
    await c.message.edit_text(f"❓ <b>{html.escape(q)}</b>\n\n{verdict}", reply_markup=None); await c.answer("Верно!" if ok else "Мимо")


def konata_reward(level):
    mult = 1 + KONATA_BONUS_PER_LEVEL * (level - 1)
    return int(30 * mult), int(80 * mult)


def konata_cooldown(level):
    return PET_COOLDOWN * (1 - min(0.5, KONATA_CD_REDUCE_PER_LEVEL * (level - 1)))


@router.message(Command("konata", "petkonata"))
async def pet_konata(m: Message):
    u = get_user(m.from_user.id); u["name"] = m.from_user.full_name
    lvl = u.get("konata_level", 1); cd = konata_cooldown(lvl)
    left = cd - (time.time() - u["last_pet"])
    if left > 0: await m.reply(f"Коната дремлет 😴 Приходи через {fmt_wait(left)}."); return
    lo, hi = konata_reward(lvl); reward = random.randint(lo, hi); bonus = ""
    if random.random() < KONATA_EVENT_CHANCE_BASE + KONATA_EVENT_CHANCE_PER_LEVEL * (lvl - 1):
        _, mult, text = random.choice(KONATA_EVENTS); reward *= mult; bonus = f"\n{text}"
    ev_mult, ev_text = get_event_mult(m.chat.id)
    if ev_mult > 1: reward *= ev_mult; bonus += f"\n{ev_text} (×{ev_mult})"
    u["coins"] += reward; u["last_pet"] = time.time(); save_data()
    await m.reply(f"🫳 Ты погладил(а) Конату~{bonus}\n+{reward} 🪙  Баланс: {u['coins']} 🪙")


@router.message(Command("upgrade"))
async def upgrade(m: Message):
    u = get_user(m.from_user.id); u["name"] = m.from_user.full_name; lvl = u.get("konata_level", 1)
    if lvl >= KONATA_MAX_LEVEL: await m.reply("🌟 Коната на максимуме!"); return
    cost = int(KONATA_UPGRADE_BASE * (KONATA_UPGRADE_GROWTH ** (lvl - 1)))
    if u["coins"] < cost: await m.reply(f"Не хватает: нужно {cost} 🪙, у тебя {u['coins']} 🪙\nГладь: /konata"); return
    u["coins"] -= cost; u["konata_level"] = lvl + 1; save_data()
    lo, hi = konata_reward(lvl + 1); cd = int(konata_cooldown(lvl + 1) // 60)
    await m.reply(f"🎮 Коната улучшена до <b>{lvl + 1}</b>!\nНаграда: {lo}–{hi} 🪙, кулдаун ~{cd} мин.\nБаланс: {u['coins']} 🪙")


@router.message(Command("balance", "bal"))
async def balance(m: Message):
    u = get_user(m.from_user.id); cd = konata_cooldown(u.get("konata_level", 1))
    left = cd - (time.time() - u["last_pet"])
    nxt = "Конату можно гладить: /konata" if left <= 0 else f"Погладить через {fmt_wait(left)}"
    items = [f"{ITEMS[k][0]} × {n}" for k, n in u["items"].items() if n > 0 and k in ITEMS]
    owner = u.get("owner")
    owner_str = mention_id(owner, db["users"].get(str(owner), {}).get("name", str(owner))) if owner else "нет"
    await m.reply(f"💰 Баланс: <b>{u['coins']}</b> 🪙\n🎮 Уровень Конаты: {u.get('konata_level', 1)}\n"
                  f"🐾 Питомцев: {len(u.get('pets', []))}\n💕 Хозяин: {owner_str}\n{nxt}\n\n🎒 Инвентарь:\n" + ("\n".join(items) if items else "пусто"))


@router.message(Command("shop"))
async def shop(m: Message):
    lines = [f"{n} — {p} 🪙" for n, p in ITEMS.values()]
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=f"{n} · {p} 🪙", callback_data=f"buy:{k}")] for k, (n, p) in ITEMS.items()])
    await m.answer("🏪 <b>Магазин</b>\nМонеты: /konata\n\n" + "\n".join(lines), reply_markup=kb)


@router.callback_query(F.data.startswith("buy:"))
async def buy(c: CallbackQuery):
    key = c.data.split(":")[1]
    if key not in ITEMS: await c.answer(); return
    name, price = ITEMS[key]; u = get_user(c.from_user.id); u["name"] = c.from_user.full_name
    if u["coins"] < price: await c.answer(f"Нужно {price}, у тебя {u['coins']}", show_alert=True); return
    u["coins"] -= price; u["items"][key] = u["items"].get(key, 0) + 1; save_data()
    await c.answer(f"Куплено: {name}! Осталось {u['coins']} 🪙", show_alert=True)


@router.message(Command("use"))
async def use_cmd(m: Message):
    u = get_user(m.from_user.id); owned = [(k, n) for k, n in u["items"].items() if n > 0 and k in ITEMS]
    if not owned: await m.reply("Инвентарь пуст. /shop 🏪"); return
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=f"{ITEMS[k][0]} × {n}", callback_data=f"use:{k}")] for k, n in owned])
    await m.reply("Что использовать?", reply_markup=kb)


@router.callback_query(F.data.startswith("use:"))
async def use_cb(c: CallbackQuery):
    key = c.data.split(":")[1]; u = get_user(c.from_user.id)
    if key not in USE_EFFECTS or u["items"].get(key, 0) <= 0: await c.answer("У тебя этого нет", show_alert=True); return
    text, consumed = USE_EFFECTS[key]
    if consumed: u["items"][key] -= 1; save_data()
    await c.answer(text, show_alert=True)


@router.message(Command("gamble"))
async def gamble(m: Message, command: CommandObject):
    u = get_user(m.from_user.id); arg = (command.args or "").strip().lower()
    bet = u["coins"] if arg in ("all", "все", "всё") else int(arg) if arg.isdigit() else 0
    if bet <= 0 or bet > u["coins"]: await m.reply(f"Некорректная ставка. У тебя {u['coins']} 🪙"); return
    u["name"] = m.from_user.full_name
    if random.random() < 0.5: u["coins"] += bet; res = f"🎉 Выигрыш! +{bet} 🪙"
    else: u["coins"] -= bet; res = f"💸 Проигрыш... −{bet} 🪙"
    save_data(); await m.reply(f"{res}\nБаланс: {u['coins']} 🪙")


@router.message(Command("pay"))
async def pay(m: Message, command: CommandObject):
    if not m.reply_to_message or not (command.args or "").strip().isdigit(): await m.reply("Ответь: /pay 50"); return
    target = m.reply_to_message.from_user; amount = int(command.args.strip())
    if target.is_bot or target.id == m.from_user.id: await m.reply("Так нельзя 🙅"); return
    u = get_user(m.from_user.id)
    if amount <= 0 or amount > u["coins"]: await m.reply(f"Некорректно. У тебя {u['coins']} 🪙"); return
    t = get_user(target.id); u["coins"] -= amount; t["coins"] += amount
    u["name"] = m.from_user.full_name; t["name"] = target.full_name; save_data()
    await m.answer(f"💸 {mention(m.from_user)} перевёл(а) {amount} 🪙 → {mention(target)}")


@router.message(Command("rich"))
async def rich(m: Message):
    top = sorted(((u.get("name", "???"), u.get("coins", 0)) for u in db["users"].values()), key=lambda x: x[1], reverse=True)
    top = [t for t in top if t[1] > 0][:5]
    if not top: await m.reply("Пока ни у кого нет монет. /konata"); return
    await m.answer("🏆 <b>Топ богачей</b>\n" + "\n".join(f"{i}. {html.escape(n)} — {c} 🪙" for i, (n, c) in enumerate(top, 1)))


# ПРОМОКОДЫ
@router.message(Command("promo"))
async def promo(m: Message, command: CommandObject):
    args = (command.args or "").split()
    if not args:
        await m.reply(f"/promo create <код> <сумма> [лимит] [дней] (стоит {PROMO_CREATE_COST} 🪙)\n/promo use <код>\n/promo list"); return
    sub = args[0].lower()
    if sub == "create":
        if len(args) < 3 or not args[2].isdigit(): await m.reply("Формат: /promo create <код> <сумма> [лимит] [дней]"); return
        code, amount = args[1], int(args[2])
        limit = int(args[3]) if len(args) > 3 and args[3].isdigit() else 1
        days = int(args[4]) if len(args) > 4 and args[4].isdigit() else 7
        if amount <= 0 or limit < 1 or days < 1: await m.reply("Сумма/лимит/дни должны быть > 0"); return
        if code in db["promos"]: await m.reply("Такой код уже есть."); return
        u = get_user(m.from_user.id)
        if u["coins"] < PROMO_CREATE_COST: await m.reply(f"Нужно {PROMO_CREATE_COST} 🪙, у тебя {u['coins']}"); return
        u["coins"] -= PROMO_CREATE_COST; until = time.time() + days * 86400
        db["promos"][code] = {"amount": amount, "limit": limit, "uses": 0, "until": until, "used_by": [], "creator": m.from_user.id}
        u["promos_created"].append(code); save_data()
        await m.reply(f"✅ Промокод <code>{html.escape(code)}</code> создан!\n💰 {amount} 🪙\n👥 Лимит: {limit}\n"
                      f"📅 До: {datetime.fromtimestamp(until, timezone.utc).strftime('%Y-%m-%d %H:%M')} UTC")
        return
    if sub == "use":
        if len(args) < 2: await m.reply("Формат: /promo use <код>"); return
        p = db["promos"].get(args[1])
        if not p: await m.reply("❌ Нет такого промокода."); return
        if p["until"] <= time.time(): await m.reply("⏳ Истёк."); return
        if p["uses"] >= p["limit"]: await m.reply("😢 Лимит исчерпан."); return
        if m.from_user.id in p["used_by"]: await m.reply("Ты уже активировал."); return
        u = get_user(m.from_user.id); u["coins"] += p["amount"]; u["promos_used"].append(args[1])
        p["uses"] += 1; p["used_by"].append(m.from_user.id); save_data()
        await m.reply(f"🎁 Активирован! +{p['amount']} 🪙\nБаланс: {u['coins']} 🪙"); return
    if sub == "list":
        u = get_user(m.from_user.id); created = [c for c in u["promos_created"] if c in db["promos"]]
        if not created: await m.reply("Ты пока не создавал промокодов."); return
        lines = [f"• <code>{html.escape(c)}</code> — {db['promos'][c]['amount']} 🪙, осталось {max(0, db['promos'][c]['limit'] - db['promos'][c]['uses'])}" for c in created[:20]]
        await m.answer("🎟 <b>Твои промокоды</b>\n" + "\n".join(lines)); return
    await m.reply("Подкоманды: create / use / list")


# ИВЕНТЫ
@router.message(Command("event"))
async def event_cmd(m: Message, command: CommandObject):
    args = (command.args or "").split()
    if not args: await m.reply("/event start <x2|x3|x4|coins_rain|lucky> <минуты>\n/event stop"); return
    sub = args[0].lower()
    allowed = is_owner(m.from_user.id) or (ALLOW_CHAT_ADMIN_EVENTS and m.chat.type != "private" and await is_admin(m))
    if not allowed: await m.reply("Только владелец или админ чата."); return
    if sub == "stop":
        key = f"chat:{m.chat.id}"
        if key in db["events"]: db["events"].pop(key); save_data(); await m.reply("🛑 Ивент остановлен.")
        else: await m.reply("Активного ивента нет.")
        return
    if sub == "start":
        if len(args) < 3: await m.reply("Формат: /event start <тип> <минуты>"); return
        etype = args[1].lower()
        if etype not in EVENT_TYPES: await m.reply("Типы: " + ", ".join(EVENT_TYPES)); return
        if not args[2].isdigit(): await m.reply("Минуты числом."); return
        minutes = int(args[2])
        if minutes <= 0 or minutes > 1440: await m.reply("Минуты: 1–1440."); return
        info = EVENT_TYPES[etype]; until = time.time() + minutes * 60
        db["events"][f"chat:{m.chat.id}"] = {"type": etype, "mult": info["mult"], "text": info["text"], "until": until, "by": m.from_user.id}
        save_data(); await m.answer(f"🎉 Ивент <b>{etype}</b> на {minutes} мин!\n{info['text']}"); return
    await m.reply("Подкоманды: start / stop")


# ВЛАДЕЛЕЦ
async def owner_guard(m: Message):
    if not is_owner(m.from_user.id): await m.reply("⛔ Только для владельца."); return False
    return True


@router.message(Command("give"))
async def give(m: Message, command: CommandObject):
    if not await owner_guard(m): return
    if not m.reply_to_message or not (command.args or "").strip().isdigit(): await m.reply("Ответь: /give 100"); return
    amount = int(command.args.strip()); t = get_user(m.reply_to_message.from_user.id)
    t["name"] = m.reply_to_message.from_user.full_name; t["coins"] += amount; save_data()
    await m.answer(f"💸 Выдано {amount} 🪙 → {mention(m.reply_to_message.from_user)}")


@router.message(Command("take"))
async def take(m: Message, command: CommandObject):
    if not await owner_guard(m): return
    if not m.reply_to_message or not (command.args or "").strip().isdigit(): await m.reply("Ответь: /take 100"); return
    amount = int(command.args.strip()); t = get_user(m.reply_to_message.from_user.id)
    t["name"] = m.reply_to_message.from_user.full_name; t["coins"] = max(0, t["coins"] - amount); save_data()
    await m.answer(f"💸 Забрано {amount} 🪙 у {mention(m.reply_to_message.from_user)}")


@router.message(Command("setcoins"))
async def setcoins(m: Message, command: CommandObject):
    if not await owner_guard(m): return
    if not m.reply_to_message or not (command.args or "").strip().lstrip("-").isdigit(): await m.reply("Ответь: /setcoins 500"); return
    amount = max(0, int(command.args.strip())); t = get_user(m.reply_to_message.from_user.id)
    t["name"] = m.reply_to_message.from_user.full_name; t["coins"] = amount; save_data()
    await m.answer(f"💰 Баланс {amount} 🪙 для {mention(m.reply_to_message.from_user)}")


@router.message(Command("forcepet"))
async def forcepet(m: Message, command: CommandObject):
    if not await owner_guard(m): return
    if not m.reply_to_message: await m.reply("Ответь: /forcepet"); return
    target = m.reply_to_message.from_user; owner = get_user(m.from_user.id); pet = get_user(target.id)
    owner["name"] = m.from_user.full_name; pet["name"] = target.full_name; pet["owner"] = m.from_user.id
    if target.id not in owner["pets"]: owner["pets"].append(target.id)
    save_data(); await m.answer(f"🐾 {mention(target)} теперь питомец {mention(m.from_user)}")


@router.message(Command("forceowner"))
async def forceowner(m: Message, command: CommandObject):
    if not await owner_guard(m): return
    if not m.reply_to_message: await m.reply("Ответь: /forceowner"); return
    target = m.reply_to_message.from_user; pet = get_user(m.from_user.id); owner = get_user(target.id)
    pet["name"] = m.from_user.full_name; owner["name"] = target.full_name; pet["owner"] = target.id
    if m.from_user.id not in owner["pets"]: owner["pets"].append(m.from_user.id)
    save_data(); await m.answer(f"💕 {mention(target)} теперь хозяин {mention(m.from_user)}")


@router.message(Command("broadcast"))
async def broadcast(m: Message, command: CommandObject):
    if not await owner_guard(m): return
    text = (command.args or "").strip()
    if not text: await m.reply("Напиши: /broadcast Всем привет!"); return
    sent = failed = 0
    for chat_id in list(db["chats"].keys()):
        try: await m.bot.send_message(int(chat_id), f"📢 <b>Объявление</b>\n{html.escape(text)}"); sent += 1
        except Exception: failed += 1
    await m.reply(f"✅ Отправлено: {sent}, ошибок: {failed}")


# МОДЕРАЦИЯ
async def mod_guard(m: Message):
    if m.chat.type == "private": await m.reply("Только в группах."); return False
    if not await is_admin(m): await m.reply("Только для админов."); return False
    if not m.reply_to_message: await m.reply("Ответь командой на сообщение."); return False
    return True


@router.message(Command("ban"))
async def ban(m: Message):
    if not await mod_guard(m): return
    user = m.reply_to_message.from_user
    try: await m.bot.ban_chat_member(m.chat.id, user.id); await m.answer(f"🔨 {mention(user)} забанен.")
    except Exception as e: await m.reply(f"Не вышло: {html.escape(str(e))}")


@router.message(Command("unban"))
async def unban(m: Message):
    if not await mod_guard(m): return
    user = m.reply_to_message.from_user
    try: await m.bot.unban_chat_member(m.chat.id, user.id, only_if_banned=True); await m.answer(f"✅ {mention(user)} разбанен.")
    except Exception as e: await m.reply(f"Не вышло: {html.escape(str(e))}")


@router.message(Command("mute"))
async def mute(m: Message, command: CommandObject):
    if not await mod_guard(m): return
    minutes = int(command.args.split()[0]) if command.args and command.args.split()[0].isdigit() else 60
    user = m.reply_to_message.from_user
    try:
        await m.bot.restrict_chat_member(m.chat.id, user.id, permissions=ChatPermissions(can_send_messages=False),
            until_date=datetime.now(timezone.utc) + timedelta(minutes=minutes))
        await m.answer(f"🔇 {mention(user)} в муте на {minutes} мин.")
    except Exception as e: await m.reply(f"Не вышло: {html.escape(str(e))}")


@router.message(Command("unmute"))
async def unmute(m: Message):
    if not await mod_guard(m): return
    user = m.reply_to_message.from_user
    try:
        await m.bot.restrict_chat_member(m.chat.id, user.id, permissions=ChatPermissions(
            can_send_messages=True, can_send_audios=True, can_send_documents=True, can_send_photos=True,
            can_send_videos=True, can_send_video_notes=True, can_send_voice_notes=True, can_send_polls=True,
            can_send_other_messages=True, can_add_web_page_previews=True))
        await m.answer(f"🔊 {mention(user)} снова может писать.")
    except Exception as e: await m.reply(f"Не вышло: {html.escape(str(e))}")


# ТРИГГЕРЫ
@router.message(F.text)
async def triggers(m: Message):
    if m.chat.type not in ("group", "supergroup"): return
    if not m.text or m.text.startswith("/"): return
    low = m.text.lower()
    for word, reply in TRIGGERS.items():
        if word in low:
            if random.random() < TRIGGER_CHANCE: await m.reply(reply)
            return


# ЗАПУСК
async def main():
    bot = Bot(TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(); dp.include_router(router)
    await bot.set_my_commands([
        BotCommand(command="help", description="Список команд"),
        BotCommand(command="milota", description="Милота дня"),
        BotCommand(command="sfw", description="Арт Lucky Star"),
        BotCommand(command="konata", description="Погладить Конату (+монеты)"),
        BotCommand(command="upgrade", description="Улучшить Конату"),
        BotCommand(command="balance", description="Баланс и инвентарь"),
        BotCommand(command="shop", description="Магазин"),
        BotCommand(command="hug", description="Обнять (15 мин)"),
        BotCommand(command="fight", description="Дуэль"),
        BotCommand(command="quiz", description="Викторина"),
        BotCommand(command="rps", description="Камень, ножницы, бумага"),
        BotCommand(command="promo", description="Промокоды"),
        BotCommand(command="event", description="Ивенты"),
    ])
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())