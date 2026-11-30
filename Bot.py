import asyncio
import os
import re
import aiohttp
from aiohttp import web
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton  # ← добавили

BOT_TOKEN = "9172751071:AAHehVXdFPsR6qNOk2Evu0raw0UES6YUG4k"
WEBHOOK_PATH = f"/bot/{BOT_TOKEN}"

# Создаём постоянную клавиатуру
kb_main = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="Узнать курс 💰")],
        [KeyboardButton(text="Отписаться 🚫")]
    ],
    resize_keyboard=True  # кнопки будут компактными
)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
subscribers: set[int] = set()
last_price: int | None = None


async def get_gold_price() -> int | None:
    url = "https://wardogs.games/gold-market/"
    headers = {"User-Agent": "Mozilla/5.0"}
    async with aiohttp.ClientSession() as session:
        async with session.get(url, headers=headers) as resp:
            html = await resp.text()

    m = re.search(r'<script[^>]*id=["\']goldData["\'][^>]*>(.*?)</script>', html, re.DOTALL)
    if not m:
        return None
    script_content = m.group(1)
    latest_match = re.search(r'"latest"\s*:\s*\{[^}]*"cash_per_bar"\s*:\s*(\d+)', script_content)
    return int(latest_match.group(1)) if latest_match else None


@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    subscribers.add(message.chat.id)
    await message.answer(
        "✅ Подписался на курс золота. Выбери действие:",
        reply_markup=kb_main  # ← отправляем клавиатуру
    )


# Обработчик нажатия кнопки «Узнать курс»
@dp.message(lambda msg: msg.text == "Узнать курс 💰")
async def handle_get_price(message: types.Message):
    p = await get_gold_price()
    if p is not None:
        await message.answer(f"💰 Курс золота: {p:,} $".replace(",", " "))
    else:
        await message.answer("Не удалось получить курс.")


# Обработчик нажатия кнопки «Отписаться»
@dp.message(lambda msg: msg.text == "Отписаться 🚫")
async def handle_unsubscribe(message: types.Message):
    subscribers.discard(message.chat.id)
    await message.answer("❌ Отписался.", reply_markup=types.ReplyKeyboardRemove())  # убираем кнопки


# Оставляем команду /price для тех, кто привык писать текстом
@dp.message(Command("price"))
async def cmd_price(message: types.Message):
    await handle_get_price(message)


async def hourly_broadcast():
    global last_price
    while True:
        try:
            price = await get_gold_price()
            if price and price != last_price:
                text = f"💰 Курс золота обновился: {price:,} $".replace(",", " ")
                for chat_id in list(subscribers):
                    try:
                        await bot.send_message(chat_id, text)
                    except Exception:
                        pass
                last_price = price
        except Exception as e:
            print(f"[broadcast] ошибка: {e}")
        await asyncio.sleep(3600)


async def on_startup(bot: Bot):
    external_url = os.environ.get("RENDER_EXTERNAL_URL") or "https://твой-сервис.onrender.com"
    webhook_url = f"{external_url}{WEBHOOK_PATH}"
    await bot.set_webhook(webhook_url)
    print(f"Webhook установлен: {webhook_url}")
    asyncio.create_task(hourly_broadcast())


async def handle(request):
    import json
    update = types.Update.model_validate_json(await request.text())
    await dp.feed_update(bot, update)
    return web.Response(status=200)


async def main():
    app = web.Application()
    app.router.add_post(WEBHOOK_PATH, handle)
    dp.startup.register(on_startup)

    port = int(os.environ.get("PORT", 8080))
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"⚡️ Webhook-сервер запущен на порту {port}")

    while True:
        await asyncio.sleep(3600)


if __name__ == "__main__":
    asyncio.run(main())
