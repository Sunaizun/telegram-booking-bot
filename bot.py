"""
Booking & FAQ Telegram bot for small businesses (clinics, salons, car services).

Features
- Multilingual menu (English / Русский / Қазақша)
- Step-by-step booking: service -> day -> time slot -> name -> phone
- Slots already taken are hidden, so double bookings are impossible
- Every new booking is sent instantly to the business owner (ADMIN_ID)
- Clients can view and cancel their own bookings
- FAQ (address, hours, prices)
- Admin commands: /today, /bookings

Stack: Python 3.10+, aiogram 3, SQLite (aiosqlite).
"""

import asyncio
import logging
import os
from datetime import date, datetime, timedelta

import aiosqlite
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
DB_PATH = os.getenv("DB_PATH", "bookings.db")

# ---------------------------------------------------------------------------
# Business settings: edit these for each client
# ---------------------------------------------------------------------------
BUSINESS = {
    "name": "Demo Dental Clinic",
    "address": "Astana, Mangilik El 55",
    "hours": "Mon–Sat 09:00–19:00",
}
SERVICES = {
    "consult": {"en": "Consultation", "ru": "Консультация", "kk": "Кеңес", "price": 5000},
    "clean": {"en": "Teeth cleaning", "ru": "Чистка зубов", "kk": "Тіс тазалау", "price": 15000},
    "filling": {"en": "Filling", "ru": "Пломба", "kk": "Пломба", "price": 20000},
}
WORK_HOURS = range(9, 19)  # slots start 09:00 ... 18:00
DAYS_AHEAD = 7
CLOSED_WEEKDAYS = {6}  # Sunday

TEXT = {
    "en": {
        "welcome": "Hello! I'm the assistant of {name}. What would you like to do?",
        "book": "📅 Book", "my": "🗂 My bookings", "faq": "ℹ️ Info & prices", "lang": "🌐 Language",
        "choose_service": "Choose a service:", "choose_day": "Choose a day:",
        "choose_time": "Choose a time:", "no_slots": "No free slots that day. Pick another day:",
        "ask_name": "Your name?", "ask_phone": "Share your phone number (button below) or type it:",
        "share_phone": "📱 Share phone", "bad_phone": "That doesn't look like a phone number. Try again:",
        "done": "✅ Booked: {service}, {day} at {time}. See you!",
        "none": "You have no upcoming bookings.", "cancel": "❌ Cancel {n}",
        "cancelled": "Booking cancelled.", "taken": "Sorry, that slot was just taken. Pick another:",
        "faq_text": "📍 {address}\n🕘 {hours}\n\nPrices:\n{prices}",
    },
    "ru": {
        "welcome": "Здравствуйте! Я помощник {name}. Что вы хотите сделать?",
        "book": "📅 Записаться", "my": "🗂 Мои записи", "faq": "ℹ️ Инфо и цены", "lang": "🌐 Язык",
        "choose_service": "Выберите услугу:", "choose_day": "Выберите день:",
        "choose_time": "Выберите время:", "no_slots": "На этот день нет свободного времени. Выберите другой:",
        "ask_name": "Как вас зовут?", "ask_phone": "Отправьте номер кнопкой ниже или напишите его:",
        "share_phone": "📱 Отправить номер", "bad_phone": "Похоже, это не номер телефона. Попробуйте ещё раз:",
        "done": "✅ Вы записаны: {service}, {day} в {time}. До встречи!",
        "none": "У вас нет предстоящих записей.", "cancel": "❌ Отменить {n}",
        "cancelled": "Запись отменена.", "taken": "Это время только что заняли. Выберите другое:",
        "faq_text": "📍 {address}\n🕘 {hours}\n\nЦены:\n{prices}",
    },
    "kk": {
        "welcome": "Сәлеметсіз бе! Мен {name} көмекшісімін. Не істегіңіз келеді?",
        "book": "📅 Жазылу", "my": "🗂 Менің жазылуларым", "faq": "ℹ️ Ақпарат пен бағалар", "lang": "🌐 Тіл",
        "choose_service": "Қызметті таңдаңыз:", "choose_day": "Күнді таңдаңыз:",
        "choose_time": "Уақытты таңдаңыз:", "no_slots": "Бұл күні бос уақыт жоқ. Басқа күнді таңдаңыз:",
        "ask_name": "Атыңыз кім?", "ask_phone": "Нөміріңізді төмендегі батырмамен жіберіңіз немесе жазыңыз:",
        "share_phone": "📱 Нөмірді жіберу", "bad_phone": "Бұл телефон нөміріне ұқсамайды. Қайталаңыз:",
        "done": "✅ Сіз жазылдыңыз: {service}, {day}, сағат {time}. Кездескенше!",
        "none": "Алдағы жазылуларыңыз жоқ.", "cancel": "❌ Болдырмау {n}",
        "cancelled": "Жазылу болдырылмады.", "taken": "Бұл уақытты жаңа ғана алып қойды. Басқасын таңдаңыз:",
        "faq_text": "📍 {address}\n🕘 {hours}\n\nБағалар:\n{prices}",
    },
}

router = Router()


class Booking(StatesGroup):
    name = State()
    phone = State()


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """CREATE TABLE IF NOT EXISTS users (
                   user_id INTEGER PRIMARY KEY, lang TEXT NOT NULL DEFAULT 'ru')"""
        )
        await db.execute(
            """CREATE TABLE IF NOT EXISTS bookings (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   user_id INTEGER NOT NULL, service TEXT NOT NULL,
                   day TEXT NOT NULL, time TEXT NOT NULL,
                   name TEXT NOT NULL, phone TEXT NOT NULL,
                   created_at TEXT NOT NULL,
                   UNIQUE(day, time))"""
        )
        await db.commit()


async def get_lang(user_id: int) -> str:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT lang FROM users WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
    return row[0] if row else "ru"


async def set_lang(user_id: int, lang: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO users(user_id, lang) VALUES(?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET lang=excluded.lang",
            (user_id, lang),
        )
        await db.commit()


async def taken_times(day: str) -> set[str]:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT time FROM bookings WHERE day=?", (day,))
        return {r[0] for r in await cur.fetchall()}


async def save_booking(user_id, service, day, time, name, phone) -> bool:
    """Returns False if the slot was taken meanwhile (UNIQUE constraint)."""
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO bookings(user_id, service, day, time, name, phone, created_at) "
                "VALUES(?,?,?,?,?,?,?)",
                (user_id, service, day, time, name, phone, datetime.now().isoformat()),
            )
            await db.commit()
        return True
    except aiosqlite.IntegrityError:
        return False


async def user_bookings(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT id, service, day, time FROM bookings "
            "WHERE user_id=? AND day>=? ORDER BY day, time",
            (user_id, date.today().isoformat()),
        )
        return await cur.fetchall()


async def bookings_between(start: str, end: str):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT day, time, service, name, phone FROM bookings "
            "WHERE day BETWEEN ? AND ? ORDER BY day, time",
            (start, end),
        )
        return await cur.fetchall()


# ---------------------------------------------------------------------------
# Keyboards
# ---------------------------------------------------------------------------
def main_menu(lang: str) -> InlineKeyboardMarkup:
    t = TEXT[lang]
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t["book"], callback_data="book")],
        [InlineKeyboardButton(text=t["my"], callback_data="my")],
        [InlineKeyboardButton(text=t["faq"], callback_data="faq"),
         InlineKeyboardButton(text=t["lang"], callback_data="lang")],
    ])


def services_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"{s[lang]} — {s['price']:,} ₸".replace(",", " "),
                              callback_data=f"svc:{key}")]
        for key, s in SERVICES.items()
    ])


def open_days() -> list[date]:
    days, d = [], date.today()
    while len(days) < DAYS_AHEAD:
        if d.weekday() not in CLOSED_WEEKDAYS:
            days.append(d)
        d += timedelta(days=1)
    return days


def days_kb(service: str) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=d.strftime("%a %d.%m"),
                                  callback_data=f"day:{service}:{d.isoformat()}")]
            for d in open_days()]
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def free_slots(day: str) -> list[str]:
    taken = await taken_times(day)
    now = datetime.now()
    slots = []
    for h in WORK_HOURS:
        t = f"{h:02d}:00"
        if t in taken:
            continue
        if day == now.date().isoformat() and h <= now.hour:
            continue  # don't offer past hours today
        slots.append(t)
    return slots


def times_kb(service: str, day: str, slots: list[str]) -> InlineKeyboardMarkup:
    buttons = [InlineKeyboardButton(text=t, callback_data=f"time:{service}:{day}:{t}") for t in slots]
    return InlineKeyboardMarkup(inline_keyboard=[buttons[i:i + 4] for i in range(0, len(buttons), 4)])


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------
@router.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    lang = await get_lang(message.from_user.id)
    await message.answer(TEXT[lang]["welcome"].format(name=BUSINESS["name"]),
                         reply_markup=main_menu(lang))


@router.callback_query(F.data == "lang")
async def choose_lang(cb: CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="English", callback_data="setlang:en"),
        InlineKeyboardButton(text="Русский", callback_data="setlang:ru"),
        InlineKeyboardButton(text="Қазақша", callback_data="setlang:kk"),
    ]])
    await cb.message.edit_reply_markup(reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data.startswith("setlang:"))
async def set_language(cb: CallbackQuery):
    lang = cb.data.split(":")[1]
    await set_lang(cb.from_user.id, lang)
    await cb.message.edit_text(TEXT[lang]["welcome"].format(name=BUSINESS["name"]),
                               reply_markup=main_menu(lang))
    await cb.answer()


@router.callback_query(F.data == "faq")
async def faq(cb: CallbackQuery):
    lang = await get_lang(cb.from_user.id)
    prices = "\n".join(f"• {s[lang]}: {s['price']:,} ₸".replace(",", " ") for s in SERVICES.values())
    await cb.message.answer(TEXT[lang]["faq_text"].format(prices=prices, **BUSINESS),
                            reply_markup=main_menu(lang))
    await cb.answer()


@router.callback_query(F.data == "book")
async def book(cb: CallbackQuery):
    lang = await get_lang(cb.from_user.id)
    await cb.message.answer(TEXT[lang]["choose_service"], reply_markup=services_kb(lang))
    await cb.answer()


@router.callback_query(F.data.startswith("svc:"))
async def pick_service(cb: CallbackQuery):
    lang = await get_lang(cb.from_user.id)
    service = cb.data.split(":")[1]
    await cb.message.edit_text(TEXT[lang]["choose_day"], reply_markup=days_kb(service))
    await cb.answer()


@router.callback_query(F.data.startswith("day:"))
async def pick_day(cb: CallbackQuery):
    lang = await get_lang(cb.from_user.id)
    _, service, day = cb.data.split(":")
    slots = await free_slots(day)
    if not slots:
        await cb.message.edit_text(TEXT[lang]["no_slots"], reply_markup=days_kb(service))
    else:
        await cb.message.edit_text(TEXT[lang]["choose_time"], reply_markup=times_kb(service, day, slots))
    await cb.answer()


@router.callback_query(F.data.startswith("time:"))
async def pick_time(cb: CallbackQuery, state: FSMContext):
    lang = await get_lang(cb.from_user.id)
    _, service, day, hh, mm = cb.data.split(":")
    await state.update_data(service=service, day=day, time=f"{hh}:{mm}")
    await state.set_state(Booking.name)
    await cb.message.edit_text(TEXT[lang]["ask_name"])
    await cb.answer()


@router.message(Booking.name, F.text)
async def got_name(message: Message, state: FSMContext):
    lang = await get_lang(message.from_user.id)
    await state.update_data(name=message.text.strip()[:60])
    await state.set_state(Booking.phone)
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=TEXT[lang]["share_phone"], request_contact=True)]],
        resize_keyboard=True, one_time_keyboard=True,
    )
    await message.answer(TEXT[lang]["ask_phone"], reply_markup=kb)


@router.message(Booking.phone)
async def got_phone(message: Message, state: FSMContext, bot: Bot):
    lang = await get_lang(message.from_user.id)
    phone = message.contact.phone_number if message.contact else (message.text or "").strip()
    digits = "".join(c for c in phone if c.isdigit())
    if not 10 <= len(digits) <= 15:
        await message.answer(TEXT[lang]["bad_phone"])
        return

    data = await state.get_data()
    ok = await save_booking(message.from_user.id, data["service"], data["day"],
                            data["time"], data["name"], phone)
    await state.clear()
    if not ok:
        slots = await free_slots(data["day"])
        await message.answer(TEXT[lang]["taken"], reply_markup=ReplyKeyboardRemove())
        await message.answer(TEXT[lang]["choose_time"],
                             reply_markup=times_kb(data["service"], data["day"], slots))
        return

    service_name = SERVICES[data["service"]][lang]
    day_str = datetime.fromisoformat(data["day"]).strftime("%d.%m.%Y")
    await message.answer(
        TEXT[lang]["done"].format(service=service_name, day=day_str, time=data["time"]),
        reply_markup=ReplyKeyboardRemove(),
    )
    # Telegram can't remove the phone keyboard and show inline buttons in one
    # message, so the menu comes back as a second, normal welcome message.
    await message.answer(TEXT[lang]["welcome"].format(name=BUSINESS["name"]),
                         reply_markup=main_menu(lang))

    if ADMIN_ID:
        await bot.send_message(
            ADMIN_ID,
            f"🆕 New booking\n{SERVICES[data['service']]['en']}\n"
            f"{day_str} {data['time']}\n{data['name']}, {phone}",
        )


@router.callback_query(F.data == "my")
async def my_bookings(cb: CallbackQuery):
    lang = await get_lang(cb.from_user.id)
    rows = await user_bookings(cb.from_user.id)
    if not rows:
        await cb.message.answer(TEXT[lang]["none"], reply_markup=main_menu(lang))
    else:
        lines, buttons = [], []
        for n, (bid, service, day, time) in enumerate(rows, 1):
            day_str = datetime.fromisoformat(day).strftime("%d.%m")
            lines.append(f"{n}. {SERVICES[service][lang]} — {day_str} {time}")
            buttons.append([InlineKeyboardButton(text=TEXT[lang]["cancel"].format(n=n),
                                                 callback_data=f"cancel:{bid}")])
        await cb.message.answer("\n".join(lines),
                                reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await cb.answer()


@router.callback_query(F.data.startswith("cancel:"))
async def cancel_booking(cb: CallbackQuery, bot: Bot):
    lang = await get_lang(cb.from_user.id)
    bid = int(cb.data.split(":")[1])
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT day, time, name FROM bookings WHERE id=? AND user_id=?", (bid, cb.from_user.id))
        row = await cur.fetchone()
        if row:
            await db.execute("DELETE FROM bookings WHERE id=?", (bid,))
            await db.commit()
    await cb.message.edit_text(TEXT[lang]["cancelled"])
    if row and ADMIN_ID:
        await bot.send_message(ADMIN_ID, f"❌ Cancelled: {row[0]} {row[1]}, {row[2]}")
    await cb.answer()


# --- Admin ---
@router.message(Command("today"), F.from_user.id == ADMIN_ID)
async def admin_today(message: Message):
    today = date.today().isoformat()
    rows = await bookings_between(today, today)
    await message.answer(format_rows(rows) or "No bookings today.")


@router.message(Command("bookings"), F.from_user.id == ADMIN_ID)
async def admin_week(message: Message):
    start = date.today()
    rows = await bookings_between(start.isoformat(), (start + timedelta(days=DAYS_AHEAD)).isoformat())
    await message.answer(format_rows(rows) or "No upcoming bookings.")


def format_rows(rows) -> str:
    return "\n".join(f"{d[8:10]}.{d[5:7]} {t} — {SERVICES[s]['en']} — {n}, {p}"
                     for d, t, s, n, p in rows)


async def main():
    if not BOT_TOKEN:
        raise SystemExit("Set BOT_TOKEN in .env (get one from @BotFather)")
    logging.basicConfig(level=logging.INFO)
    await init_db()
    bot = Bot(BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
