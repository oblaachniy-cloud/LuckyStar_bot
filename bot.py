"""Lucky Star Bot 2.0 — часть 1"""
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

HUG_CD, PET_CD = 900, 10800
PROMO_COST, KONATA_MAX = 100, 20
TRIGGER_CHANCE, CMD_CD, DAILY_BONUS = 0.35, 10, 50

router = Router()

def _aw(p, s):
    tmp = f"{p}.tmp"
    with open(tmp, "w", encoding="utf-8") as f: f.write(s); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, p)

def load_data():
    try:
        with open(DATA_PATH, encoding="utf-8") as f: raw = json.load(f)
    except Exception: raw = {}
    if "users" not in raw: raw = {"users": raw, "chats": {}}
    for k in ("chats","promos","events","triggers","clans"): raw.setdefault(k, {})
    return raw

db = load_data()

def save_data():
    try: _aw(DATA_PATH, json.dumps(db, ensure_ascii=False))
    except Exception: logging.exception("save failed")

def get_user(uid):
    u = db["users"].setdefault(str(uid), {})
    for k, v in (("coins",0),("last_pet",0),("last_hug",0),("hugs",0),("items",{}),
                 ("konata_level",1),("owner",None),("pets",[]),("promos_used",[]),("promos_created",[]),
                 ("achievements",[]),("last_daily",0),("wins",0),("losses",0),("clan",None)):
        u.setdefault(k, v)
    return u

def remember(cid, u):
    c = db["chats"].setdefault(str(cid), {})
    if c.get(str(u.id)) != u.full_name: c[str(u.id)] = u.full_name; save_data()

def is_owner(uid): return bool(OWNER_ID) and uid == OWNER_ID

class Track(BaseMiddleware):
    async def __call__(self, h, e, d):
        try:
            if e.chat.type in ("group","supergroup") and e.from_user and not e.from_user.is_bot:
                remember(e.chat.id, e.from_user)
        except Exception: pass
        return await h(e, d)

router.message.outer_middleware(Track())
_cd = {}

class Cooldown(BaseMiddleware):
    async def __call__(self, h, e, d):
        try: uid = e.from_user.id if e.from_user else None
        except Exception: uid = None
        if uid and is_owner(uid): return await h(e, d)
        key = None
        if isinstance(e, Message) and (e.text or "").startswith("/"):
            key = f"c:{e.text.split()[0].split('@')[0].lower()}"
        elif isinstance(e, CallbackQuery): key = f"b:{e.data}"
        if key and uid:
            if key in ("c:/start","c:/help"): return await h(e, d)
            now = time.time(); left = CMD_CD - (now - _cd.get((uid,key),0))
            if left > 0:
                try:
                    if isinstance(e, CallbackQuery): await e.answer(f"⏳ {int(left)+1} сек.", show_alert=True)
                    else: await e.reply(f"⏳ {int(left)+1} сек.")
                except Exception: pass
                return
            _cd[(uid,key)] = now
        return await h(e, d)

router.message.outer_middleware(Cooldown()); router.callback_query.outer_middleware(Cooldown())

CHARS = {"konata":{"name":"Коната","tag":"izumi_konata","emoji":"🎮"},"kagami":{"name":"Кагами","tag":"hiiragi_kagami","emoji":"💢"},
         "tsukasa":{"name":"Цукаса","tag":"hiiragi_tsukasa","emoji":"🌷"},"miyuki":{"name":"Миюки","tag":"takara_miyuki","emoji":"🌸"}}
ALIASES = {"коната":"konata","konata":"konata","кагами":"kagami","kagami":"kagami","цукаса":"tsukasa","tsukasa":"tsukasa","миюки":"miyuki","miyuki":"miyuki"}
TRIGGERS = {"коната":"Коната замечена! 🎮","кагами":"Кагами фыркнула: «Бака!» 💢","цукаса":"Цукаса улыбнулась 🌷",
            "миюки":"Миюки поправила очки 🌸","ахоге":"Ахоге проснулось 🌱","корнет":"Чоколя-корнет! 🥐",
            "бака":"«Бака!» 💢","милота":"Уровень милоты повышен 🌸","ня":"Ня~ 🐾","сова":"Сова ухнула 🦉"}
USER_TRIGGERS = db["triggers"]
MILOTA_HEADERS = ["🌸 Порция милоты","☁️ Минутка уюта","🍓 Мимими-время","✨ Доза тепла","🫧 Уютный момент","🌈 Кусочек радости"]
MILOTA_SCENES = {"konata":["Коната обещала «прилечь на минутку» — проснулась утром 🌱","Коната обменяла корнет на спойлер 🥐","Коната слушает урок, а сама проходит босса 🎮"],
                 "kagami":["Кагами делает вид, что всё равно 💢","Кагами ворчит «я не цундере!» 🎀","Кагами на диете, но кусочек торта «не считается» 🍰"],
                 "tsukasa":["Цукаса печёт печенье: половину роняет 🍪","Цукаса зевает на уроке 🥱","Цукаса обнимает плюш 🧸"],
                 "miyuki":["Миюки объясняет научное, понимает только она 🔬","Миюки потерялась, но улыбается 🗺️","Миюки смотрит на сладости 🍩"],
                 "all":["Девочки обедают вместе 🍵","Закат, четыре подруги 🌇","Коната предлагает ещё партию 🎲"]}
CHARACTERS = [("Коната Идзуми","Ленивая отаку с ахоге 🥐"),("Кагами Хиираги","Отличница-цундере 💢"),
              ("Цукаса Хиираги","Мягкая и милая 🌷"),("Миюки Такара","Умница в очках 🌸")]
BALL = ["Да ✨","Однозначно!","Скорее да 👍","Звёзды: да 🌟","Спроси позже 🔮","Не рассчитывай 🤔","Нет ❌"]
ROASTS = ["{t} спит лучше Конаты 😴","{t} как Wi-Fi в метро 📶","{t} ориентируется хуже Миюки 🗺️","{t} роняет вещи как Цукаса 🍪","Мозг {t}: 99%... ошибка 🥴"]
COMPLIMENTS = ["{t} милее корнета 🥐","{t} рядом с тобой Кагами не ворчит 💕","{t} ахоге мощнее, чем у Конаты 🌱","{t} умничка уровня Миюки 🌸"]
EXCUSES = ["Домашка стала корнетом, я её съел(а) 🥐","Вышла новая серия 📺","Ахоге подсказало отдыхать 🌱","Кот съел (нет кота, но съел бы) 🐈"]
FORTUNES = ["Тебя ждёт корнет 🥐","Коната бы отложила 😴","Кто-то скажет «бака!» 💢","День для сна 🛌","Тёплая встреча 🌷","Удача в играх 🎮"]
ANIME = ["Azumanga Daioh 🏫","K-On! 🎸","Nichijou 🤪","Konosuba 🧙","Barakamon 🌾","Non Non Biyori 🌻","Gintama 🍓","Bocchi the Rock! 🎸","Hyouka 🔎","One Punch Man 👊"]
FIGHT = [("бросает корнет",8,20),("ахоге-атака",10,22),("аниме на всю громкость",5,15),("конспект Миюки",12,25),("кричит «бака!»",6,18),("спойлер",10,20)]
VS_R = ["съел(а) последний корнет 🥐","ахоге мощнее 🌱","соперник уснул 😴","Кагами сказала «бака» 💢","победитель знает спойлеры 📺","это судьба ⭐"]
METERS = {"tsundere":("Уровень цундере","💢"),"otaku":("Уровень отаку","🎮"),"lazy":("Уровень лени","😴"),"ahoge":("Мощность ахоге","🌱"),"kawaii":("Уровень милоты","🌸")}
ACTIONS = {"pat":("🫳","гладит по голове"),"highfive":("🙌","даёт пять"),"poke":("👉","тыкает в"),"feed":("🥐","кормит корнетом"),"boop":("🐽","бупает по носу"),"bonk":("🔨","бонкает"),"cheer":("🎉","поздравляет")}
OWNER_ACTIONS = {"hug":["🤗 {a} обнимает {b}: «Ты лучший(ая)!» 💕","🤗 {a} и {b} обнимаются 🌸"],
                 "pat":["🫳 {a} гладит {b}: «Умничка~» 🌱","🫳 {a} нежно гладит {b} ✨"],
                 "feed":["🥐 {a} кормит {b}: «Кушай» 💕","🥐 {a} протягивает {b} корнет ✨"],
                 "boop":["🐽 {a} бупает {b}: «Буп!» 💗","🐽 {a} бупает {b} 🌸"]}
QUIZ = [("Кто близняшка Кагами?",["Цукаса","Миюки","Минами"],0),("Деталь причёски Конаты?",["Ахоге","Хвостики","Каре"],0),
        ("Кто в очках?",["Кагами","Миюки","Коната"],1),("Увлечение Конаты?",["Спорт","Аниме и игры","Шитьё"],1),
        ("Старшая близняшка?",["Цукаса","Кагами"],1),("Лакомство Конаты?",["Корнет","Тирамису","Моти"],0)]
RPS = {"rock":"🪨 Камень","paper":"📄 Бумага","scissors":"✂️ Ножницы"}
RPS_BEATS = {"rock":"scissors","scissors":"paper","paper":"rock"}
ITEMS = {"cornet":("🥐 Чоколя-корнет",30),"ribbon":("🎀 Ленточка Цукасы",200),"console":("🎮 Приставка Конаты",500),"cigs":("🚬 Сигареты",100),"lighter":("🔥 Зажигалка",150)}
USE_EFF = {"cornet":("Съел(а) корнет 🥐",True),"ribbon":("Ленточка: милота +100 🎀",False),"console":("Рубишься до утра 🎮",False),"cigs":("💢 Кагами конфисковала",True),"lighter":("💢 Кагами конфисковала",True)}
KONATA_EV = [("×3",3,"🌟 Награда ×3"),("×4",4,"💫 Награда ×4")]
EVENT_TYPES = {"x2":{"mult":2,"text":"🎉 ×2 к награде!"},"x3":{"mult":3,"text":"🎉 ×3!"},"x4":{"mult":4,"text":"🎉 ×4!"},
               "coins_rain":{"mult":1,"text":"🌧 Денежный дождь!"},"lucky":{"mult":1,"text":"🍀 Удача!"}}
ACHIEVEMENTS = {"hug100":("Обниматель","100 объятий 🤗"),"rich10k":("Богач","10 000 монет 💰"),
                "pets5":("Хозяин","5 питомцев 🐾"),"promo10":("Промоутер","10 промокодов 🎁"),
                "konata10":("Фанат Конаты","10 уровень 🎮"),"win50":("Дуэлянт","50 побед ⚔️"),
                "daily7":("Постоянный","7 дней подряд 📅")}

def mention(u): return f'<a href="tg://user?id={u.id}">{html.escape(u.full_name)}</a>'
def mention_id(uid,n): return f'<a href="tg://user?id={uid}">{html.escape(n)}</a>'
def get_target(m,c):
    if m.reply_to_message: return mention(m.reply_to_message.from_user)
    if c.args: return html.escape(c.args.strip())
    return None
def percent(t): return int(hashlib.md5(t.encode()).hexdigest(),16)%101
def daily_rng(uid,t): return random.Random(f"{t}:{uid}:{datetime.now(timezone.utc).strftime('%Y-%m-%d')}")
def bar(p): f=p//10; return "💗"*f+"🤍"*(10-f)
def fmt_wait(sec):
    m=int(sec//60)+1; h,mn=divmod(m,60)
    return f"{h} ч {mn} мин" if h else f"{mn} мин"
async def is_admin(m):
    member = await m.bot.get_chat_member(m.chat.id, m.from_user.id)
    return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR)
def get_event_mult(cid):
    now=time.time(); mult,text=1,None
    for key in (f"chat:{cid}","global"):
        ev=db["events"].get(key)
        if not ev: continue
        if ev.get("until",0)<=now: db["events"].pop(key,None); save_data(); continue
        if ev.get("mult",1)>mult: mult,text=ev["mult"],ev.get("text")
    return mult,text
def give_ach(uid,key):
    u=get_user(uid)
    if key not in u["achievements"]: u["achievements"].append(key); save_data(); return True
    return False

def konata_cost(level): return 100 * (4 ** (level - 1))
def konata_reward(level):
    mult = 1.5 ** (level - 1)
    return int(30 * mult), int(80 * mult)
def konata_cooldown(level):
    return PET_CD * (1 - min(0.5, 0.05 * (level - 1)))

HELP = ("Привет! Я Lucky Star Bot ⭐\n\n"
    "<b>Милота</b>\n/milota, /char, /sfw, /anime\n\n"
    "<b>Действия</b> (ответом): /hug, /pat, /highfive, /poke, /feed, /boop, /bonk, /cheer, /tophug\n\n"
    "<b>Хозяева</b>\n/xozain, /mypets, /myowner, /toppets, /topkonata\n\n"
    "<b>Мемы</b>\n/roast, /compliment, /iq, /tsundere, /otaku, /lazy, /ahoge, /kawaii, /fortune, /excuse, /who, /vs, /fight, /f\n\n"
    "<b>Игры</b>\n/coin, /dice, /slot, /rps, /quiz, /8ball, /choose, /rate, /ship\n\n"
    "<b>Экономика</b>\n/konata, /upgrade, /balance, /shop, /use, /gamble, /pay, /rich, /daily\n\n"
    "<b>Профиль</b>\n/profile, /ach\n\n"
    "<b>Казино</b>\n/roulette, /blackjack, /dicebet\n\n"
    "<b>Кланы</b>\n/clan create/join/leave/info/top\n\n"
    f"<b>Промокоды</b>\n/promo create &lt;код&gt; &lt;сумма&gt; [лимит] [дней] ({PROMO_COST} 🪙)\n/promo use &lt;код&gt;, /promo list\n\n"
    "<b>Триггеры</b>\n/addtrigger &lt;слово&gt; &lt;ответ&gt;, /deltrigger &lt;слово&gt;, /triggers\n\n"
    "<b>Ивенты</b>\n/event start &lt;x2|x3|x4|coins_rain|lucky&gt; &lt;минуты&gt;, /event stop\n\n"
    "<b>Админы:</b> /ban, /unban, /mute, /unmute\n"
    "<b>Владелец:</b> /give, /take, /setcoins, /megagive, /forcepet, /forceowner, /broadcast\n\n"
    f"⏳ Кулдаун: {CMD_CD} сек (кроме /start, /help и владельца).")

@router.message(Command("start","help"))
async def start(m: Message): await m.answer(HELP)

def milota_text(key):
    scene = random.choice(MILOTA_SCENES.get(key, MILOTA_SCENES["all"]))
    who = f"{CHARS[key]['emoji']} <b>{CHARS[key]['name']}</b>" if key in CHARS else "⭐ <b>Lucky Star</b>"
    p = random.randint(72,100)
    return f"{random.choice(MILOTA_HEADERS)}\n\n{who}\n<i>{scene}</i>\n\n{bar(p)}  <b>{p}%</b> милоты"

def milota_kb():
    chars = [InlineKeyboardButton(text=f"{c['emoji']} {c['name']}", callback_data=f"milota:{k}") for k,c in CHARS.items()]
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔄 Ещё",callback_data="milota:all")],chars[:2],chars[2:]])

@router.message(Command("milota"))
async def milota(m: Message, command: CommandObject):
    key = ALIASES.get((command.args or "").strip().lower(),"all")
    await m.answer(milota_text(key), reply_markup=milota_kb())

@router.callback_query(F.data.startswith("milota:"))
async def milota_cb(c: CallbackQuery):
    key = c.data.split(":")[1]
    if key!="all" and key not in CHARS: await c.answer(); return
    try: await c.message.edit_text(milota_text(key), reply_markup=milota_kb())
    except Exception: pass
    await c.answer()

@router.message(Command("char"))
async def char(m: Message):
    n,d = random.choice(CHARACTERS); await m.answer(f"⭐ <b>{n}</b>\n{d}")

@router.message(Command("anime"))
async def anime(m: Message): await m.reply("📺 "+random.choice(ANIME))

ART_EXT = ("jpg","jpeg","png","webp")
async def fetch_art(key):
    tag = CHARS[key]["tag"] if key in CHARS else "lucky_star"
    async with aiohttp.ClientSession(headers={"User-Agent":"LuckyStarBot/2.0"}) as s:
        for page in (random.randint(1,15),random.randint(1,4),1):
            try:
                async with s.get("https://safebooru.donmai.us/posts.json",
                    params={"tags":f"{tag} order:score","limit":20,"page":page},
                    timeout=aiohttp.ClientTimeout(total=15)) as r:
                    if r.status!=200: continue
                    posts = await r.json()
            except Exception: continue
            good = [p for p in posts if isinstance(p,dict) and p.get("file_ext") in ART_EXT
                    and p.get("rating") in (None,"g") and (p.get("large_file_url") or p.get("file_url"))]
            if good:
                p = random.choice(good)
                return {"url":p.get("large_file_url") or p.get("file_url"),"id":p.get("id"),
                        "score":p.get("score",0),"artist":p.get("tag_string_artist","")}
    return None
def art_caption(art,key):
    who = CHARS[key]["name"] if key in CHARS else "Lucky Star"
    lines = [f"⭐ <b>{who}</b>"]
    artists = [a.replace("_"," ") for a in art["artist"].split()[:2]]
    if artists: lines.append("🎨 "+html.escape(", ".join(artists)))
    lines.append(f"❤️ {art['score']}"); return "\n".join(lines)
def art_kb(key,pid):
    chars=[InlineKeyboardButton(text=c["emoji"],callback_data=f"sfw:{k}") for k,c in CHARS.items()]
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Ещё",callback_data=f"sfw:{key}"),
         InlineKeyboardButton(text="🔗",url=f"https://safebooru.donmai.us/posts/{pid}")],
        chars+[InlineKeyboardButton(text="⭐ Все",callback_data="sfw:all")]])

@router.message(Command("sfw"))
async def sfw(m: Message, command: CommandObject):
    key = ALIASES.get((command.args or "").strip().lower(),"all")
    art = await fetch_art(key)
    if not art: await m.reply("Не получилось 😢"); return
    await m.answer_photo(art["url"], caption=art_caption(art,key), reply_markup=art_kb(key,art["id"]))

@router.callback_query(F.data.startswith("sfw:"))
async def sfw_cb(c: CallbackQuery):
    key = c.data.split(":")[1]
    if key!="all" and key not in CHARS: await c.answer(); return
    await c.answer("Ищу... 🔍")
    art = await fetch_art(key)
    if not art: await c.message.answer("Не получилось 😢"); return
    try: await c.message.edit_media(InputMediaPhoto(media=art["url"],caption=art_caption(art,key),parse_mode=ParseMode.HTML),reply_markup=art_kb(key,art["id"]))
    except Exception: await c.message.answer_photo(art["url"],caption=art_caption(art,key),reply_markup=art_kb(key,art["id"]))

@router.message(Command("hug"))
async def hug(m: Message, command: CommandObject):
    u = get_user(m.from_user.id)
    left = HUG_CD - (time.time()-u["last_hug"])
    if left>0: await m.reply(f"Перезарядка 🤗 {fmt_wait(left)}."); return
    target = get_target(m,command)
    if not target: await m.reply("Ответь или /hug @ник"); return
    u["last_hug"]=time.time(); u["hugs"]+=1; u["name"]=m.from_user.full_name; save_data()
    if u["hugs"]>=100: give_ach(m.from_user.id,"hug100")
    if m.reply_to_message:
        tu = get_user(m.reply_to_message.from_user.id)
        if tu.get("owner")==m.from_user.id or u.get("owner")==m.reply_to_message.from_user.id:
            await m.answer(random.choice(OWNER_ACTIONS["hug"]).format(a=mention(m.from_user),b=mention(m.reply_to_message.from_user))); return
    await m.answer(f"🤗 {mention(m.from_user)} обнимает {target}!")

@router.message(Command("tophug"))
async def tophug(m: Message):
    top = sorted(((u.get("name","???"),u.get("hugs",0)) for u in db["users"].values()), key=lambda x:x[1], reverse=True)
    top = [t for t in top if t[1]>0][:5]
    if not top: await m.reply("Пока никого 🥺"); return
    await m.answer("🏆 <b>Топ обнимателей</b>\n"+"\n".join(f"{i}. {html.escape(n)} — {c} 🤗" for i,(n,c) in enumerate(top,1)))

@router.message(Command(*ACTIONS))
async def action(m: Message, command: CommandObject):
    emoji,verb = ACTIONS[command.command.lower()]
    target = get_target(m,command)
    if not target: await m.reply(f"Ответь или /{command.command} @ник"); return
    if m.reply_to_message:
        u=get_user(m.from_user.id); tu=get_user(m.reply_to_message.from_user.id); cmd=command.command.lower()
        if (tu.get("owner")==m.from_user.id or u.get("owner")==m.reply_to_message.from_user.id) and cmd in OWNER_ACTIONS:
            await m.answer(random.choice(OWNER_ACTIONS[cmd]).format(a=mention(m.from_user),b=mention(m.reply_to_message.from_user))); return
    await m.answer(f"{emoji} {mention(m.from_user)} {verb} {target}!")

@router.message(Command("xozain"))
async def xozain(m: Message, command: CommandObject):
    if not m.reply_to_message: await m.reply("Ответь на сообщение."); return
    target = m.reply_to_message.from_user
    if target.is_bot or target.id==m.from_user.id: await m.reply("Нельзя 🙅"); return
    if get_user(m.from_user.id).get("owner")==target.id: await m.reply("Уже хозяин 💕"); return
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✅ Принять",callback_data=f"own:yes:{m.from_user.id}"),
                                                InlineKeyboardButton(text="❌ Отклонить",callback_data=f"own:no:{m.from_user.id}")]])
    await m.answer(f"💌 {mention(m.from_user)} зовёт {mention(target)} в хозяева!\n{mention(target)}, принимаешь?",reply_markup=kb)

@router.callback_query(F.data.startswith("own:"))
async def xozain_cb(c: CallbackQuery):
    _,ans,uid = c.data.split(":"); uid=int(uid)
    if ans=="no": await c.message.edit_text("❌ Отклонено."); await c.answer(); return
    if c.from_user.id==uid: await c.answer("Нельзя своё 🙅",show_alert=True); return
    owner=get_user(c.from_user.id); pet=get_user(uid)
    owner["name"]=c.from_user.full_name; pet["owner"]=c.from_user.id
    if uid not in owner["pets"]: owner["pets"].append(uid)
    if len(owner["pets"])>=5: give_ach(c.from_user.id,"pets5")
    save_data()
    await c.message.edit_text(f"💕 {mention(c.from_user)} теперь хозяин {mention_id(uid,pet.get('name','питомца'))}!\n/hug, /pat, /feed, /boop с милыми словами 🥰")
    await c.answer("Принято!")

@router.message(Command("mypets"))
async def mypets(m: Message):
    pets = get_user(m.from_user.id).get("pets",[])
    if not pets: await m.reply("Нет питомцев. /xozain"); return
    lines = [f"• {mention_id(pid,db['users'].get(str(pid),{}).get('name',str(pid)))}" for pid in pets[:20]]
    await m.answer("🐾 <b>Питомцы</b>\n"+"\n".join(lines))

@router.message(Command("myowner"))
async def myowner(m: Message):
    oid = get_user(m.from_user.id).get("owner")
    if not oid: await m.reply("Нет хозяина. /xozain"); return
    await m.answer(f"💕 Хозяин: {mention_id(oid,db['users'].get(str(oid),{}).get('name',str(oid)))}")

@router.message(Command("toppets"))
async def toppets(m: Message):
    top = sorted(((u.get("name","???"),len(u.get("pets",[]))) for u in db["users"].values()), key=lambda x:x[1], reverse=True)
    top = [t for t in top if t[1]>0][:5]
    if not top: await m.reply("Пусто 🐾"); return
    await m.answer("🏆 <b>Топ хозяев</b>\n"+"\n".join(f"{i}. {html.escape(n)} — {c} 🐾" for i,(n,c) in enumerate(top,1)))

@router.message(Command("topkonata"))
async def topkonata(m: Message):
    top = sorted(((u.get("name","???"),u.get("konata_level",1)) for u in db["users"].values()), key=lambda x:x[1], reverse=True)
    top = [t for t in top if t[1]>1][:5]
    if not top: await m.reply("Никто не улучшал. /upgrade"); return
    await m.answer("🏆 <b>Топ Конаты</b>\n"+"\n".join(f"{i}. {html.escape(n)} — ур. {c} 🎮" for i,(n,c) in enumerate(top,1)))

@router.message(Command("roast"))
async def roast(m: Message, command: CommandObject):
    await m.answer("🔥 "+random.choice(ROASTS).format(t=get_target(m,command) or mention(m.from_user)))

@router.message(Command("compliment"))
async def compliment(m: Message, command: CommandObject):
    await m.answer("💖 "+random.choice(COMPLIMENTS).format(t=get_target(m,command) or mention(m.from_user)))

@router.message(Command("excuse"))
async def excuse(m: Message): await m.reply("📝 "+random.choice(EXCUSES))

@router.message(Command("fortune"))
async def fortune(m: Message):
    rng = daily_rng(m.from_user.id,"fortune")
    await m.reply(f"🔮 {rng.choice(FORTUNES)}\n🍀 {rng.randint(1,99)}")

@router.message(Command("iq"))
async def iq(m: Message):
    user = m.reply_to_message.from_user if m.reply_to_message else m.from_user
    v = daily_rng(user.id,"iq").randint(40,170)
    verdict = "Коната 😴" if v<70 else "Нормально 🙂" if v<100 else "Почти Миюки 🌸" if v<130 else "ГЕНИЙ 💢"
    await m.reply(f"🧠 IQ {mention(user)}: <b>{v}</b> — {verdict}")

@router.message(Command(*METERS))
async def meter(m: Message, command: CommandObject):
    title,emoji = METERS[command.command.lower()]
    user = m.reply_to_message.from_user if m.reply_to_message else m.from_user
    p = daily_rng(user.id,command.command.lower()).randint(0,100)
    await m.reply(f"{emoji} {title} {mention(user)}: <b>{p}%</b>\n{bar(p)}")

@router.message(Command("who"))
async def who(m: Message, command: CommandObject):
    if m.chat.type=="private": await m.reply("Только в группах."); return
    if not command.args: await m.reply("/who сегодня самый сонный"); return
    members = db["chats"].get(str(m.chat.id),{})
    if len(members)<2: await m.reply("Мало кого знаю 💬"); return
    uid,name = random.choice(list(members.items()))
    await m.answer(f"🎯 {html.escape(command.args.strip())}: {mention_id(uid,name)}")

@router.message(Command("vs"))
async def versus(m: Message, command: CommandObject):
    opts = [o.strip() for o in (command.args or "").split("|") if o.strip()]
    if len(opts)<2: await m.reply("/vs пицца | суши"); return
    a,b = html.escape(opts[0]),html.escape(opts[1])
    await m.answer(f"⚔️ {a} vs {b}\n🏆 <b>{random.choice([a,b])}</b> — {random.choice(VS_R)}")

@router.message(Command("fight"))
async def fight(m: Message, command: CommandObject):
    if m.reply_to_message: b_name = mention(m.reply_to_message.from_user)
    elif command.args: b_name = html.escape(command.args.strip())
    else: await m.reply("Ответь или /fight @ник"); return
    names = [mention(m.from_user),b_name]; hp=[100,100]; turn=random.randint(0,1); lines=[]
    for _ in range(10):
        move,lo,hi = random.choice(FIGHT); dmg=random.randint(lo,hi); tgt=1-turn
        hp[tgt]=max(0,hp[tgt]-dmg); lines.append(f"{names[turn]} {move} (−{dmg}) → {hp[tgt]} HP")
        if hp[tgt]==0: break
        turn = tgt
    result = "🤝 Ничья!" if hp[0]==hp[1] else f"🏆 Победитель: {names[0] if hp[0]>hp[1] else names[1]}!"
    if hp[0]!=hp[1]:
        winner = m.from_user if hp[0]>hp[1] else (m.reply_to_message.from_user if m.reply_to_message else None)
        if winner:
            wu=get_user(winner.id); wu["wins"]+=1
            if wu["wins"]>=50: give_ach(winner.id,"win50")
            save_data()
    await m.answer("⚔️ <b>Дуэль!</b>\n\n"+"\n".join(lines)+f"\n\n{result}")

f_votes = {}

@router.message(Command("f"))
async def press_f(m: Message, command: CommandObject):
    what = html.escape(command.args.strip()) if command.args else "..."
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="F",callback_data="f:press")]])
    await m.answer(f"Press F: <b>{what}</b>",reply_markup=kb)

@router.callback_query(F.data=="f:press")
async def press_f_cb(c: CallbackQuery):
    key = (c.message.chat.id,c.message.message_id); voters = f_votes.setdefault(key,set())
    if c.from_user.id in voters: await c.answer("Уже F 🫡"); return
    voters.add(c.from_user.id)
    await c.message.edit_text(f"{c.message.html_text.split(chr(10)+chr(10))[0]}\n\nF: {len(voters)} 🫡",reply_markup=c.message.reply_markup)
    await c.answer("F 🫡")

@router.message(Command("coin"))
async def coin(m: Message): await m.reply(random.choice(["🦅 Орёл!","🪙 Решка!"]))

@router.message(Command("dice"))
async def dice(m: Message): await m.answer_dice()

@router.message(Command("slot"))
async def slot(m: Message):
    sent = await m.answer_dice(emoji="🎰"); await asyncio.sleep(3)
    await m.reply("🎉 ДЖЕКПОТ!" if sent.dice.value==64 else "Не повезло 🎰")

@router.message(Command("8ball"))
async def eight_ball(m: Message, command: CommandObject):
    if not command.args: await m.reply("/8ball Будет весело?"); return
    await m.reply("🔮 "+random.choice(BALL))

@router.message(Command("rate"))
async def rate(m: Message, command: CommandObject):
    if not command.args: await m.reply("/rate мой день"); return
    await m.reply(f"⭐ {html.escape(command.args.strip())} — {percent(command.args.strip().lower())}/100")

@router.message(Command("choose"))
async def choose(m: Message, command: CommandObject):
    opts = [o.strip() for o in (command.args or "").split("|") if o.strip()]
    if len(opts)<2: await m.reply("/choose пицца | суши"); return
    await m.reply(f"🎯 <b>{html.escape(random.choice(opts))}</b>")

@router.message(Command("ship"))
async def ship(m: Message, command: CommandObject):
    if m.reply_to_message:
        a,b = m.from_user,m.reply_to_message.from_user
        names = f"{mention(a)} 💞 {mention(b)}"; key = "".join(sorted([str(a.id),str(b.id)]))
    elif command.args and len(command.args.split())>=2:
        parts = command.args.split()[:2]; names = f"{html.escape(parts[0])} 💞 {html.escape(parts[1])}"
        key = "".join(sorted(p.lower() for p in parts))
    else: await m.reply("/ship имя1 имя2"); return
    p = percent(key); await m.answer(f"{names}\n{bar(p)}\nСовместимость: <b>{p}%</b>")

@router.message(Command("rps"))
async def rps(m: Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=RPS[k],callback_data=f"rps:{k}") for k in RPS]])
    await m.answer("Камень, ножницы, бумага! 👇",reply_markup=kb)

@router.callback_query(F.data.startswith("rps:"))
async def rps_answer(c: CallbackQuery):
    mine = c.data.split(":")[1]; bot = random.choice(list(RPS))
    result = "Ничья 🤝" if mine==bot else "Ты победил! 🎉" if RPS_BEATS[mine]==bot else "Я победила! 😎"
    await c.message.edit_text(f"Ты: {RPS[mine]}\nЯ: {RPS[bot]}\n\n{result}",reply_markup=None); await c.answer()

@router.message(Command("quiz"))
async def quiz(m: Message):
    qid = random.randrange(len(QUIZ)); q,opts,_ = QUIZ[qid]
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=o,callback_data=f"quiz:{qid}:{i}")] for i,o in enumerate(opts)])
    await m.answer(f"❓ <b>{html.escape(q)}</b>",reply_markup=kb)

@router.callback_query(F.data.startswith("quiz:"))
async def quiz_answer(c: CallbackQuery):
    _,qid,idx = c.data.split(":"); q,opts,correct = QUIZ[int(qid)]; ok = int(idx)==correct
    verdict = "✅ Верно!" if ok else f"❌ Неверно. Правильный: {html.escape(opts[correct])}"
    await c.message.edit_text(f"❓ <b>{html.escape(q)}</b>\n\n{verdict}",reply_markup=None); await c.answer("Верно!" if ok else "Мимо")

@router.message(Command("konata","petkonata"))
async def pet_konata(m: Message):
    u = get_user(m.from_user.id); u["name"]=m.from_user.full_name
    lvl = u.get("konata_level",1); cd = konata_cooldown(lvl)
    left = cd-(time.time()-u["last_pet"])
    if left>0: await m.reply(f"Коната дремлет 😴 {fmt_wait(left)}."); return
    lo,hi = konata_reward(lvl); reward = random.randint(lo,hi); bonus=""
    if random.random()<0.10+0.02*(lvl-1):
        _,mult,text = random.choice(KONATA_EV); reward*=mult; bonus=f"\n{text}"
    ev_mult,ev_text = get_event_mult(m.chat.id)
    if ev_mult>1: reward*=ev_mult; bonus+=f"\n{ev_text} (×{ev_mult})"
    u["coins"]+=reward; u["last_pet"]=time.time()
    if u["coins"]>=10000: give_ach(m.from_user.id,"rich10k")
    save_data()
    await m.reply(f"🫳 Ты погладил(а) Конату~{bonus}\n+{reward} 🪙 Баланс: {u['coins']} 🪙")

@router.message(Command("upgrade"))
async def upgrade(m: Message):
    u = get_user(m.from_user.id); u["name"]=m.from_user.full_name; lvl=u.get("konata_level",1)
    if lvl>=KONATA_MAX: await m.reply(f"🌟 Коната на максимуме ({KONATA_MAX} ур.)!"); return
    cost = konata_cost(lvl)
    if u["coins"]<cost: await m.reply(f"Нужно {cost} 🪙, у тебя {u['coins']} 🪙\n/konata"); return
    u["coins"]-=cost; u["konata_level"]=lvl+1
    if u["konata_level"]>=10: give_ach(m.from_user.id,"konata10")
    save_data()
    lo,hi = konata_reward(lvl+1); cd = int(konata_cooldown(lvl+1)//60)
    await m.reply(f"🎮 Коната ур. <b>{lvl+1}</b>!\nНаграда: {lo}–{hi} 🪙, кулдаун ~{cd} мин.\nСлед: {konata_cost(lvl+1)} 🪙\nБаланс: {u['coins']} 🪙")

@router.message(Command("balance","bal"))
async def balance(m: Message):
    u = get_user(m.from_user.id); cd = konata_cooldown(u.get("konata_level",1))
    left = cd-(time.time()-u["last_pet"])
    nxt = "Можно гладить: /konata" if left<=0 else f"Гладь через {fmt_wait(left)}"
    items = [f"{ITEMS[k][0]} × {n}" for k,n in u["items"].items() if n>0 and k in ITEMS]
    owner = u.get("owner")
    owner_str = mention_id(owner,db["users"].get(str(owner),{}).get("name",str(owner))) if owner else "нет"
    await m.reply(f"💰 Баланс: <b>{u['coins']}</b> 🪙\n🎮 Ур. Конаты: {u.get('konata_level',1)}\n"
                  f"🐾 Питомцев: {len(u.get('pets',[]))}\n💕 Хозяин: {owner_str}\n{nxt}\n\n🎒 Инвентарь:\n"+("\n".join(items) if items else "пусто"))

@router.message(Command("daily"))
async def daily(m: Message):
    u = get_user(m.from_user.id); now = time.time()
    left = 86400-(now-u["last_daily"])
    if left>0: await m.reply(f"Бонус уже взят. Через {fmt_wait(left)}."); return
    u["last_daily"]=now; u["coins"]+=DAILY_BONUS; u["name"]=m.from_user.full_name
    save_data()
    await m.reply(f"🎁 Ежедневный бонус: +{DAILY_BONUS} 🪙\nБаланс: {u['coins']} 🪙")

@router.message(Command("shop"))
async def shop(m: Message):
    lines = [f"{n} — {p} 🪙" for n,p in ITEMS.values()]
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=f"{n} · {p} 🪙",callback_data=f"buy:{k}")] for k,(n,p) in ITEMS.items()])
    await m.answer("🏪 <b>Магазин</b>\nМонеты: /konata, /daily\n\n"+"\n".join(lines),reply_markup=kb)

@router.callback_query(F.data.startswith("buy:"))
async def buy(c: CallbackQuery):
    key = c.data.split(":")[1]
    if key not in ITEMS: await c.answer(); return
    name,price = ITEMS[key]; u = get_user(c.from_user.id); u["name"]=c.from_user.full_name
    if u["coins"]<price: await c.answer(f"Нужно {price}, у тебя {u['coins']}",show_alert=True); return
    u["coins"]-=price; u["items"][key]=u["items"].get(key,0)+1; save_data()
    await c.answer(f"Куплено: {name}! Осталось {u['coins']} 🪙",show_alert=True)

@router.message(Command("use"))
async def use_cmd(m: Message):
    u = get_user(m.from_user.id); owned = [(k,n) for k,n in u["items"].items() if n>0 and k in ITEMS]
    if not owned: await m.reply("Инвентарь пуст. /shop"); return
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=f"{ITEMS[k][0]} × {n}",callback_data=f"use:{k}")] for k,n in owned])
    await m.reply("Что использовать?",reply_markup=kb)

@router.callback_query(F.data.startswith("use:"))
async def use_cb(c: CallbackQuery):
    key = c.data.split(":")[1]; u = get_user(c.from_user.id)
    if key not in USE_EFF or u["items"].get(key,0)<=0: await c.answer("Нет",show_alert=True); return
    text,consumed = USE_EFF[key]
    if consumed: u["items"][key]-=1; save_data()
    await c.answer(text,show_alert=True)

@router.message(Command("gamble"))
async def gamble(m: Message, command: CommandObject):
    u = get_user(m.from_user.id); arg = (command.args or "").strip().lower()
    bet = u["coins"] if arg in ("all","все","всё") else int(arg) if arg.isdigit() else 0
    if bet<=0 or bet>u["coins"]: await m.reply(f"Ставка? У тебя {u['coins']} 🪙"); return
    u["name"]=m.from_user.full_name
    if random.random()<0.5: u["coins"]+=bet; res=f"🎉 +{bet} 🪙"
    else: u["coins"]-=bet; res=f"💸 −{bet} 🪙"
    save_data(); await m.reply(f"{res}\nБаланс: {u['coins']} 🪙")

@router.message(Command("pay"))
async def pay(m: Message, command: CommandObject):
    if not m.reply_to_message or not (command.args or "").strip().isdigit(): await m.reply("Ответь: /pay 50"); return
    target = m.reply_to_message.from_user; amount = int(command.args.strip())
    if target.is_bot or target.id==m.from_user.id: await m.reply("Нельзя 🙅"); return
    u = get_user(m.from_user.id)
    if amount<=0 or amount>u["coins"]: await m.reply(f"Некорректно. У тебя {u['coins']} 🪙"); return
    t = get_user(target.id); u["coins"]-=amount; t["coins"]+=amount
    u["name"]=m.from_user.full_name; t["name"]=target.full_name; save_data()
    await m.answer(f"💸 {mention(m.from_user)} → {amount} 🪙 → {mention(target)}")

@router.message(Command("rich"))
async def rich(m: Message):
    top = sorted(((u.get("name","???"),u.get("coins",0)) for u in db["users"].values()),key=lambda x:x[1],reverse=True)
    top = [t for t in top if t[1]>0][:5]
    if not top: await m.reply("Пусто. /konata"); return
    await m.answer("🏆 <b>Топ богачей</b>\n"+"\n".join(f"{i}. {html.escape(n)} — {c} 🪙" for i,(n,c) in enumerate(top,1)))

@router.message(Command("promo"))
async def promo(m: Message, command: CommandObject):
    args = (command.args or "").split()
    if not args: await m.reply(f"/promo create &lt;код&gt; &lt;сумма&gt; [лимит] [дней]\n/promo use &lt;код&gt;\n/promo list"); return
    sub = args[0].lower()
    if sub=="create":
        if len(args)<3 or not args[2].isdigit(): await m.reply("/promo create &lt;код&gt; &lt;сумма&gt; [лимит] [дней]"); return
        code,amount = args[1],int(args[2])
        limit = int(args[3]) if len(args)>3 and args[3].isdigit() else 1
        days = int(args[4]) if len(args)>4 and args[4].isdigit() else 7
        if amount<=0 or limit<1 or days<1: await m.reply("> 0"); return
        if code in db["promos"]: await m.reply("Занято."); return
        u = get_user(m.from_user.id)
        if u["coins"]<PROMO_COST: await m.reply(f"Нужно {PROMO_COST} 🪙"); return
        u["coins"]-=PROMO_COST; until = time.time()+days*86400
        db["promos"][code] = {"amount":amount,"limit":limit,"uses":0,"until":until,"used_by":[],"creator":m.from_user.id}
        u["promos_created"].append(code)
        if len(u["promos_created"])>=10: give_ach(m.from_user.id,"promo10")
        save_data()
        await m.reply(f"✅ <code>{html.escape(code)}</code> создан!\n💰 {amount} 🪙\n👥 {limit}\n📅 {datetime.fromtimestamp(until,timezone.utc).strftime('%Y-%m-%d')}")
        return
    if sub=="use":
        if len(args)<2: await m.reply("/promo use &lt;код&gt;"); return
        p = db["promos"].get(args[1])
        if not p: await m.reply("❌ Нет такого."); return
        if p["until"]<=time.time(): await m.reply("⏳ Истёк."); return
        if p["uses"]>=p["limit"]: await m.reply("😢 Лимит."); return
        if m.from_user.id in p["used_by"]: await m.reply("Уже активировал."); return
        u = get_user(m.from_user.id); u["coins"]+=p["amount"]; u["promos_used"].append(args[1])
        p["uses"]+=1; p["used_by"].append(m.from_user.id); save_data()
        await m.reply(f"🎁 +{p['amount']} 🪙\nБаланс: {u['coins']} 🪙"); return
    if sub=="list":
        u = get_user(m.from_user.id); created = [c for c in u["promos_created"] if c in db["promos"]]
        if not created: await m.reply("Пусто."); return
        lines = [f"• <code>{html.escape(c)}</code> — {db['promos'][c]['amount']} 🪙, осталось {max(0,db['promos'][c]['limit']-db['promos'][c]['uses'])}" for c in created[:20]]
        await m.answer("🎟 <b>Твои коды</b>\n"+"\n".join(lines)); return
    await m.reply("create / use / list")

@router.message(Command("event"))
async def event_cmd(m: Message, command: CommandObject):
    args = (command.args or "").split()
    if not args: await m.reply("/event start &lt;x2|x3|x4|coins_rain|lucky&gt; &lt;мин&gt;\n/event stop"); return
    sub = args[0].lower()
    allowed = is_owner(m.from_user.id) or (m.chat.type!="private" and await is_admin(m))
    if not allowed: await m.reply("Только владелец/админ."); return
    if sub=="stop":
        key = f"chat:{m.chat.id}"
        if key in db["events"]: db["events"].pop(key); save_data(); await m.reply("🛑 Остановлен.")
        else: await m.reply("Нет ивента.")
        return
    if sub=="start":
        if len(args)<3: await m.reply("/event start &lt;тип&gt; &lt;мин&gt;"); return
        etype = args[1].lower()
        if etype not in EVENT_TYPES: await m.reply("Типы: "+", ".join(EVENT_TYPES)); return
        if not args[2].isdigit(): await m.reply("Минуты числом."); return
        minutes = int(args[2])
        if minutes<=0 or minutes>1440: await m.reply("1–1440."); return
        info = EVENT_TYPES[etype]; until = time.time()+minutes*60
        db["events"][f"chat:{m.chat.id}"] = {"type":etype,"mult":info["mult"],"text":info["text"],"until":until,"by":m.from_user.id}
        save_data(); await m.answer(f"🎉 <b>{etype}</b> на {minutes} мин!\n{info['text']}"); return
    await m.reply("start / stop")

@router.message(Command("addtrigger"))
async def addtrigger(m: Message, command: CommandObject):
    if m.chat.type not in ("group","supergroup"): await m.reply("Только в группах."); return
    args = (command.args or "").strip()
    if " " not in args: await m.reply("/addtrigger &lt;слово&gt; &lt;ответ&gt;"); return
    word,reply = args.split(" ",1); word=word.strip().lower(); reply=reply.strip()
    if not word or not reply or len(word)<2: await m.reply("Слово мин. 2 символа."); return
    if len(reply)>400: await m.reply("Ответ макс. 400."); return
    if not (is_owner(m.from_user.id) or await is_admin(m)): await m.reply("Только админ/владелец."); return
    ck = str(m.chat.id); USER_TRIGGERS.setdefault(ck,{})
    if word in USER_TRIGGERS[ck]: await m.reply(f"«{word}» уже есть."); return
    USER_TRIGGERS[ck][word] = reply; db["triggers"] = USER_TRIGGERS; save_data()
    await m.reply(f"✅ «{word}» → {html.escape(reply)}")

@router.message(Command("deltrigger"))
async def deltrigger(m: Message, command: CommandObject):
    if m.chat.type not in ("group","supergroup"): await m.reply("Только в группах."); return
    word = (command.args or "").strip().lower()
    if not word: await m.reply("/deltrigger &lt;слово&gt;"); return
    if not (is_owner(m.from_user.id) or await is_admin(m)): await m.reply("Только админ/владелец."); return
    ck = str(m.chat.id)
    if word not in USER_TRIGGERS.get(ck,{}): await m.reply(f"«{word}» нет."); return
    USER_TRIGGERS[ck].pop(word,None); db["triggers"] = USER_TRIGGERS; save_data()
    await m.reply(f"🗑 «{word}» удалён.")

@router.message(Command("triggers"))
async def list_triggers(m: Message):
    if m.chat.type not in ("group","supergroup"): await m.reply("Только в группах."); return
    ck = str(m.chat.id); ct = USER_TRIGGERS.get(ck,{})
    lines = []
    if ct:
        lines.append("🔹 <b>Этого чата</b>")
        for w,r in list(ct.items())[:30]: lines.append(f"• <code>{html.escape(w)}</code> → {html.escape(r[:60])}")
    else: lines.append("Своих нет.")
    lines.append("\n🌍 <b>Глобальные</b>")
    for w in list(TRIGGERS.keys())[:30]: lines.append(f"• <code>{html.escape(w)}</code>")
    await m.answer("\n".join(lines))

# --- ПРОФИЛЬ ---
@router.message(Command("profile", "me"))
async def profile(m: Message):
    user = m.reply_to_message.from_user if m.reply_to_message else m.from_user
    u = get_user(user.id)
    owner = u.get("owner")
    owner_str = mention_id(owner, db["users"].get(str(owner),{}).get("name",str(owner))) if owner else "нет"
    ach = u.get("achievements", [])
    ach_str = ", ".join(ACHIEVEMENTS[k][0] for k in ach if k in ACHIEVEMENTS) or "нет"
    clan = u.get("clan")
    clan_str = html.escape(clan) if clan else "нет"
    lvl = u.get("konata_level", 1)
    await m.answer(
        f"👤 <b>Профиль {mention(user)}</b>\n"
        f"💰 Монеты: {u['coins']} 🪙\n"
        f"🎮 Ур. Конаты: {lvl} (след. {konata_cost(lvl)} 🪙)\n"
        f"🐾 Питомцев: {len(u.get('pets', []))}\n"
        f"💕 Хозяин: {owner_str}\n"
        f"🏰 Клан: {clan_str}\n"
        f"⚔️ Побед: {u.get('wins', 0)} | Поражений: {u.get('losses', 0)}\n"
        f"🏆 Достижения: {ach_str}"
    )

@router.message(Command("ach"))
async def ach_list(m: Message):
    u = get_user(m.from_user.id); got = u.get("achievements", [])
    lines = [f"{'✅' if k in got else '⬜'} <b>{v[0]}</b> — {v[1]}" for k, v in ACHIEVEMENTS.items()]
    await m.answer("🏆 <b>Достижения</b>\n" + "\n".join(lines))

# --- КАЗИНО ---
@router.message(Command("roulette"))
async def roulette(m: Message, command: CommandObject):
    args = (command.args or "").split()
    if len(args) < 2 or not args[1].isdigit():
        await m.reply("/roulette &lt;red|black|green&gt; &lt;ставка&gt;"); return
    color = args[0].lower(); bet = int(args[1])
    if color not in ("red", "black", "green"): await m.reply("red / black / green"); return
    u = get_user(m.from_user.id)
    if bet <= 0 or bet > u["coins"]: await m.reply(f"У тебя {u['coins']} 🪙"); return
    roll = random.choice(["red", "black", "green"])
    if color == roll:
        mult = 14 if color == "green" else 2
        win = bet * (mult - 1); u["coins"] += win; res = f"🎉 {roll}! +{win} 🪙"
    else:
        u["coins"] -= bet; res = f"💸 {roll}. −{bet} 🪙"
    u["name"] = m.from_user.full_name; save_data()
    await m.reply(f"🎡 {res}\nБаланс: {u['coins']} 🪙")

@router.message(Command("dicebet"))
async def dicebet(m: Message, command: CommandObject):
    if not (command.args or "").strip().isdigit(): await m.reply("/dicebet &lt;ставка&gt;"); return
    bet = int(command.args.strip()); u = get_user(m.from_user.id)
    if bet <= 0 or bet > u["coins"]: await m.reply(f"У тебя {u['coins']} 🪙"); return
    user_roll = random.randint(1, 6); bot_roll = random.randint(1, 6)
    if user_roll > bot_roll: u["coins"] += bet; res = f"🎉 Ты {user_roll} vs {bot_roll} — победа! +{bet} 🪙"
    elif user_roll < bot_roll: u["coins"] -= bet; res = f"💸 Ты {user_roll} vs {bot_roll} — проигрыш. −{bet} 🪙"
    else: res = f"🤝 Ты {user_roll} vs {bot_roll} — ничья."
    u["name"] = m.from_user.full_name; save_data()
    await m.reply(f"🎲 {res}\nБаланс: {u['coins']} 🪙")

@router.message(Command("blackjack"))
async def blackjack(m: Message, command: CommandObject):
    if not (command.args or "").strip().isdigit(): await m.reply("/blackjack &lt;ставка&gt;"); return
    bet = int(command.args.strip()); u = get_user(m.from_user.id)
    if bet <= 0 or bet > u["coins"]: await m.reply(f"У тебя {u['coins']} 🪙"); return
    player = random.randint(15, 21); dealer = random.randint(15, 21)
    if player > 21: u["coins"] -= bet; res = f"💸 Перебор ({player}). −{bet} 🪙"
    elif dealer > 21 or player > dealer: u["coins"] += bet; res = f"🎉 {player} vs {dealer}! +{bet} 🪙"
    elif player == dealer: res = f"🤝 {player} vs {dealer} — ничья."
    else: u["coins"] -= bet; res = f"💸 {player} vs {dealer}. −{bet} 🪙"
    u["name"] = m.from_user.full_name; save_data()
    await m.reply(f"🃏 {res}\nБаланс: {u['coins']} 🪙")

# --- КЛАНЫ ---
@router.message(Command("clan"))
async def clan_cmd(m: Message, command: CommandObject):
    args = (command.args or "").split()
    if not args: await m.reply("/clan create &lt;имя&gt; | join &lt;имя&gt; | leave | info | top"); return
    sub = args[0].lower()
    u = get_user(m.from_user.id); u["name"] = m.from_user.full_name
    if sub == "create":
        if len(args) < 2: await m.reply("/clan create &lt;имя&gt;"); return
        name = args[1]
        if u.get("clan"): await m.reply("Ты уже в клане."); return
        if name in db["clans"]: await m.reply("Клан занят."); return
        if u["coins"] < 500: await m.reply("Создание: 500 🪙"); return
        u["coins"] -= 500
        db["clans"][name] = {"leader": m.from_user.id, "members": [m.from_user.id], "bank": 0}
        u["clan"] = name; save_data()
        await m.reply(f"🏰 Клан <b>{html.escape(name)}</b> создан! Списано 500 🪙"); return
    if sub == "join":
        if len(args) < 2: await m.reply("/clan join &lt;имя&gt;"); return
        name = args[1]
        if u.get("clan"): await m.reply("Ты уже в клане."); return
        if name not in db["clans"]: await m.reply("Нет такого клана."); return
        db["clans"][name]["members"].append(m.from_user.id); u["clan"] = name; save_data()
        await m.reply(f"🏰 Ты в клане <b>{html.escape(name)}</b>!"); return
    if sub == "leave":
        if not u.get("clan"): await m.reply("Ты не в клане."); return
        name = u["clan"]; db["clans"][name]["members"].remove(m.from_user.id)
        if not db["clans"][name]["members"]: db["clans"].pop(name)
        u["clan"] = None; save_data()
        await m.reply(f"🚪 Вышел из <b>{html.escape(name)}</b>."); return
    if sub == "info":
        name = u.get("clan")
        if not name: await m.reply("Ты не в клане."); return
        c = db["clans"][name]
        leader = db["users"].get(str(c["leader"]), {}).get("name", str(c["leader"]))
        await m.answer(f"🏰 <b>{html.escape(name)}</b>\n👑 Лидер: {html.escape(leader)}\n👥 {len(c['members'])}\n💰 Банк: {c['bank']} 🪙"); return
    if sub == "top":
        top = sorted(((n, len(c["members"])) for n, c in db["clans"].items()), key=lambda x: x[1], reverse=True)[:5]
        if not top: await m.reply("Кланов нет."); return
        await m.answer("🏆 <b>Топ кланов</b>\n" + "\n".join(f"{i}. {html.escape(n)} — {c} 👥" for i, (n, c) in enumerate(top, 1))); return
    await m.reply("create / join / leave / info / top")

# --- ВЛАДЕЛЕЦ ---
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

@router.message(Command("megagive"))
async def megagive(m: Message, command: CommandObject):
    if not await owner_guard(m): return
    arg = (command.args or "").strip().lower(); u = get_user(m.from_user.id)
    amount = 1_000_000 if arg in ("all", "все", "всё") else int(arg) if arg.isdigit() else 0
    if amount <= 0: await m.reply("/megagive &lt;сумма&gt; (или всё)"); return
    u["coins"] += amount; u["name"] = m.from_user.full_name; save_data()
    await m.answer(f"💎 Мега-выдача: +{amount} 🪙\nБаланс: {u['coins']} 🪙")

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
    if not text: await m.reply("/broadcast &lt;текст&gt;"); return
    sent = failed = 0
    for chat_id in list(db["chats"].keys()):
        try: await m.bot.send_message(int(chat_id), f"📢 <b>Объявление</b>\n{html.escape(text)}"); sent += 1
        except Exception: failed += 1
    await m.reply(f"✅ Отправлено: {sent}, ошибок: {failed}")

# --- МОДЕРАЦИЯ ---
async def mod_guard(m: Message):
    if m.chat.type == "private": await m.reply("Только в группах."); return False
    if not await is_admin(m): await m.reply("Только админам."); return False
    if not m.reply_to_message: await m.reply("Ответь на сообщение."); return False
    return True

@router.message(Command("ban"))
async def ban(m: Message):
    if not await mod_guard(m): return
    user = m.reply_to_message.from_user
    try: await m.bot.ban_chat_member(m.chat.id, user.id); await m.answer(f"🔨 {mention(user)} забанен.")
    except Exception as e: await m.reply(f"Ошибка: {html.escape(str(e))}")

@router.message(Command("unban"))
async def unban(m: Message):
    if not await mod_guard(m): return
    user = m.reply_to_message.from_user
    try: await m.bot.unban_chat_member(m.chat.id, user.id, only_if_banned=True); await m.answer(f"✅ {mention(user)} разбанен.")
    except Exception as e: await m.reply(f"Ошибка: {html.escape(str(e))}")

@router.message(Command("mute"))
async def mute(m: Message, command: CommandObject):
    if not await mod_guard(m): return
    minutes = int(command.args.split()[0]) if command.args and command.args.split()[0].isdigit() else 60
    user = m.reply_to_message.from_user
    try:
        await m.bot.restrict_chat_member(m.chat.id, user.id, permissions=ChatPermissions(can_send_messages=False),
            until_date=datetime.now(timezone.utc) + timedelta(minutes=minutes))
        await m.answer(f"🔇 {mention(user)} в муте на {minutes} мин.")
    except Exception as e: await m.reply(f"Ошибка: {html.escape(str(e))}")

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
    except Exception as e: await m.reply(f"Ошибка: {html.escape(str(e))}")

# --- ТРИГГЕРЫ (должен быть последним, иначе перехватывает команды) ---
@router.message(F.text)
async def triggers(m: Message):
    if m.chat.type not in ("group","supergroup"): return
    if not m.text or m.text.startswith("/"): return
    low = m.text.lower()
    for word,reply in USER_TRIGGERS.get(str(m.chat.id),{}).items():
        if word in low:
            if random.random()<TRIGGER_CHANCE: await m.reply(html.escape(reply))
            return
    for word,reply in TRIGGERS.items():
        if word in low:
            if random.random()<TRIGGER_CHANCE: await m.reply(reply)
            return

# --- ЗАПУСК ---
async def main():
    bot = Bot(TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(); dp.include_router(router)
    await bot.set_my_commands([
        BotCommand(command="help", description="Команды"),
        BotCommand(command="milota", description="Милота"),
        BotCommand(command="sfw", description="Арт"),
        BotCommand(command="konata", description="Погладить Конату"),
        BotCommand(command="upgrade", description="Улучшить Конату"),
        BotCommand(command="balance", description="Баланс"),
        BotCommand(command="daily", description="Ежедневный бонус"),
        BotCommand(command="shop", description="Магазин"),
        BotCommand(command="profile", description="Профиль"),
        BotCommand(command="ach", description="Достижения"),
        BotCommand(command="roulette", description="Рулетка"),
        BotCommand(command="blackjack", description="Блэкджек"),
        BotCommand(command="dicebet", description="Кости"),
        BotCommand(command="clan", description="Кланы"),
        BotCommand(command="promo", description="Промокоды"),
        BotCommand(command="event", description="Ивенты"),
        BotCommand(command="addtrigger", description="Добавить триггер"),
        BotCommand(command="triggers", description="Список триггеров"),
        BotCommand(command="megagive", description="Выдать себе монеты"),
    ])
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())