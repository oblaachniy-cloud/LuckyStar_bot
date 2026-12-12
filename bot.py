import asyncio
import hashlib
import html
import os
import random
import time
from datetime import datetime, timedelta, timezone

import aiohttp
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatMemberStatus, ParseMode
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    BotCommand,
    CallbackQuery,
    ChatPermissions,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

TOKEN = os.environ["BOT_TOKEN"]
HUG_COOLDOWN = 15 * 60  # 15 минут

router = Router()
last_hug: dict[tuple[int, int], float] = {}
hug_stats: dict[int, dict[int, list]] = {}  # chat_id -> user_id -> [имя, кол-во]

# ---------- Данные ----------
MILOTA = [
    "Коната засыпает над играми, а Цукаса снова уронила печенье 🍪",
    "Кагами ворчит «я не цундере!», но сама краснеет 💢💕",
    "Миюки улыбается и рассказывает что-то умное, а все кивают 🌸",
    "Коната: «Давай ещё одну серию, ну пожалуйста~» 🎮",
    "Цукаса обнимает подушку и мило зевает 😴",
    "Кагами тайно купила то же, что понравилось Конате 🙈",
    "Чоколя-корнет — это жизнь! 🥐 (с) Коната",
    "Цукаса пытается быть серьёзной, но получается ещё милее 🥺",
    "Миюки опять заблудилась по дороге в школу, но очень элегантно ✨",
]

CHARACTERS = [
    ("Коната Идзуми", "Ленивая отаку с ахоге. Живёт играми и аниме, спит на уроках, обожает чоколя-корнет 🥐"),
    ("Кагами Хиираги", "Серьёзная отличница-цундере. Ворчит на всех, но очень заботливая 💢"),
    ("Цукаса Хиираги", "Младшая близняшка Кагами. Мягкая, рассеянная и безумно милая 🌷"),
    ("Миюки Такара", "Умница в очках. Добрая, элегантная, чуточку не от мира сего 🌸"),
]

BALL = [
    "Да, конечно! ✨", "Однозначно да!", "Скорее всего да 👍", "Спроси Нанако... Нет, шучу: да",
    "Пока не ясно, спроси позже 🔮", "Лучше не рассчитывай 🤔", "Мой ответ — нет ❌",
    "Даже Кагами бы сказала «нет» 💢", "Звёзды говорят: да 🌟",
]

ACTIONS = {
    "pat": ("🫳", "гладит по голове"),
    "highfive": ("🙌", "даёт пять"),
    "poke": ("👉", "тыкает пальцем в"),
    "feed": ("🥐", "кормит чоколя-корнетом"),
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


# ---------- Вспомогательное ----------
def mention(user) -> str:
    return f'<a href="tg://user?id={user.id}">{html.escape(user.full_name)}</a>'


def get_target(m: Message, command: CommandObject):
    if m.reply_to_message:
        return mention(m.reply_to_message.from_user)
    if command.args:
        return html.escape(command.args.strip())
    return None


def percent(text: str) -> int:
    return int(hashlib.md5(text.encode()).hexdigest(), 16) % 101


def bar(p: int) -> str:
    filled = p // 10
    return "💗" * filled + "🤍" * (10 - filled)


async def is_admin(m: Message) -> bool:
    member = await m.bot.get_chat_member(m.chat.id, m.from_user.id)
    return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR)


# ---------- Основное ----------
@router.message(Command("start", "help"))
async def start(m: Message):
    await m.answer(
        "Привет! Я фан-бот Lucky Star ⭐\n\n"
        "<b>Милота</b>\n"
        "/milota — милота дня\n"
        "/char — случайный персонаж\n"
        "/sfw — случайный арт Lucky Star\n\n"
        "<b>Действия</b> (ответом на сообщение или с @ником)\n"
        "/hug — обнять (раз в 15 минут)\n"
        "/tophug — топ обнимателей чата\n"
        "/pat — погладить, /highfive — дать пять\n"
        "/poke — потыкать, /feed — покормить корнетом\n\n"
        "<b>Игры и развлечения</b>\n"
        "/coin — орёл или решка\n"
        "/dice — кубик, /slot — слоты\n"
        "/rps — камень, ножницы, бумага\n"
        "/quiz — викторина по Lucky Star\n"
        "/8ball вопрос — шар предсказаний\n"
        "/ship — совместимость (ответом или двумя именами)\n"
        "/rate что-то — оценить что угодно\n"
        "/choose а | б | в — выбрать за тебя\n\n"
        "<b>Для админов</b> (ответом на сообщение)\n"
        "/ban, /unban, /mute [минуты], /unmute"
    )


@router.message(Command("milota"))
async def milota(m: Message):
    await m.answer(random.choice(MILOTA))


@router.message(Command("char"))
async def char(m: Message):
    name, desc = random.choice(CHARACTERS)
    await m.answer(f"⭐ <b>{name}</b>\n{desc}")


@router.message(Command("sfw"))
async def sfw(m: Message):
    url = "https://safebooru.donmai.us/posts/random.json?tags=lucky_star"
    headers = {"User-Agent": "LuckyStarBot/1.0"}
    async with aiohttp.ClientSession(headers=headers) as session:
        for _ in range(5):
            try:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as r:
                    data = await r.json()
                if data.get("file_ext") in ("jpg", "jpeg", "png", "webp"):
                    img = data.get("large_file_url") or data.get("file_url")
                    if img:
                        await m.answer_photo(img, caption="⭐ Lucky Star")
                        return
            except Exception:
                pass
    await m.reply("Не получилось достать арт, попробуй ещё раз 😢")


# ---------- Действия ----------
@router.message(Command("hug"))
async def hug(m: Message, command: CommandObject):
    key = (m.chat.id, m.from_user.id)
    left = HUG_COOLDOWN - (time.time() - last_hug.get(key, 0))
    if left > 0:
        await m.reply(f"Обнимашки перезаряжаются 🤗 Подожди ещё {int(left // 60) + 1} мин.")
        return

    target = get_target(m, command)
    if not target:
        await m.reply("Ответь на сообщение человека или напиши /hug @ник")
        return

    last_hug[key] = time.time()
    stats = hug_stats.setdefault(m.chat.id, {})
    entry = stats.setdefault(m.from_user.id, [m.from_user.full_name, 0])
    entry[1] += 1
    await m.answer(f"🤗 {mention(m.from_user)} крепко обнимает {target}!")


@router.message(Command("tophug"))
async def tophug(m: Message):
    stats = hug_stats.get(m.chat.id)
    if not stats:
        await m.reply("Здесь пока никто никого не обнимал 🥺 Начни с /hug!")
        return
    top = sorted(stats.values(), key=lambda e: e[1], reverse=True)[:5]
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


# ---------- Развлечения ----------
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
    if not command.args:
        await m.reply("Напиши варианты: /choose пицца | суши | лапша")
        return
    options = [o.strip() for o in command.args.split("|") if o.strip()]
    if len(options) < 2:
        await m.reply("Нужно минимум два варианта через |")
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


# ---------- Камень-ножницы-бумага ----------
@router.message(Command("rps"))
async def rps(m: Message):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text=RPS[k], callback_data=f"rps:{k}") for k in RPS
        ]]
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
    await c.message.edit_text(
        f"Ты: {RPS[mine]}\nЯ: {RPS[bot_choice]}\n\n{result}", reply_markup=None
    )
    await c.answer()


# ---------- Викторина ----------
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


# ---------- Модерация ----------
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


async def main():
    bot = Bot(TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(router)
    await bot.set_my_commands([
        BotCommand(command="help", description="Список команд"),
        BotCommand(command="milota", description="Милота дня"),
        BotCommand(command="sfw", description="Случайный арт Lucky Star"),
        BotCommand(command="char", description="Случайный персонаж"),
        BotCommand(command="hug", description="Обнять (раз в 15 мин)"),
        BotCommand(command="tophug", description="Топ обнимателей"),
        BotCommand(command="pat", description="Погладить"),
        BotCommand(command="feed", description="Покормить корнетом"),
        BotCommand(command="coin", description="Орёл или решка"),
        BotCommand(command="rps", description="Камень, ножницы, бумага"),
        BotCommand(command="quiz", description="Викторина"),
        BotCommand(command="slot", description="Слоты"),
        BotCommand(command="8ball", description="Шар предсказаний"),
        BotCommand(command="ship", description="Совместимость"),
    ])
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
