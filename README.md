# Booking & FAQ Telegram Bot

A Telegram bot that takes appointments for small businesses (dental clinics, beauty salons, car services) 24/7, so no booking is missed when the phone isn't answered.

## Features
- Menu in **English, Russian and Kazakh**
- Step-by-step booking: service → day → free time slot → name → phone
- Taken slots are hidden, and the database blocks double bookings
- The owner gets every new booking and cancellation instantly in Telegram
- Clients can see and cancel their own bookings
- Info page: address, opening hours, prices
- Admin commands: `/today` and `/bookings` (next 7 days)

## Tech
Python 3.10+, aiogram 3 (async), SQLite via aiosqlite, python-dotenv.

## Run it (Windows)
```powershell
git clone <this repo>
cd booking-bot
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # then put your token and ID in .env
python bot.py
```
- Get a token from **@BotFather** in Telegram (`/newbot`).
- Get your own user ID from **@userinfobot**, and put it as `ADMIN_ID`.

## Customize for a client
Edit the `BUSINESS`, `SERVICES`, `WORK_HOURS`, `DAYS_AHEAD` and `CLOSED_WEEKDAYS` settings at the top of `bot.py`.

## Possible extensions
Google Sheets export, reminders the day before, several staff members with their own schedules, WhatsApp version, Kaspi payment link for deposits.
