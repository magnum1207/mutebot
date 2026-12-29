import os
import json
import asyncio
import logging
from telethon import TelegramClient, events, functions, types

API_ID = 37770281
API_HASH = "8d69af8b3f208ccfd81da39f7c1e267b"
HELPER_BOT_TOKEN = "9023616741:AAF0s5LbMEDw7xoj2lgNHKngyhgIBlhS5x0"

logging.basicConfig(level=logging.INFO)
os.makedirs("/app/data", exist_ok=True)
client = TelegramClient("/app/data/userbot_session", API_ID, API_HASH)
helper = TelegramClient("/app/data/helper_session", API_ID, API_HASH)

MUTED_FILE = "/app/data/muted.json"
muted_chats = {}
if os.path.exists(MUTED_FILE):
    try:
        with open(MUTED_FILE, "r", encoding="utf-8") as f:
            muted_chats = {int(k): v for k, v in json.load(f).items()}
    except Exception:
        muted_chats = {}

def save_muted():
    with open(MUTED_FILE, "w", encoding="utf-8") as f:
        json.dump(muted_chats, f)

@client.on(events.NewMessage(pattern=r"^\.mute$", outgoing=True))
async def mute_handler(event):
    if event.is_private:
        msg = await event.edit(
            "🔇 **Собеседник в муте навсегда**\n"
            "Попыток высказаться: **0**\n\n"
            "Чтобы снять мут, напиши `.unmute`"
        )
        muted_chats[event.chat_id] = {"msg_id": msg.id, "count": 0}
        save_muted()
    elif event.is_reply:
        reply = await event.get_reply_message()
        try:
            await client(functions.channels.EditBannedRequest(
                event.chat_id, reply.sender_id,
                types.ChatBannedRights(until_date=None, send_messages=True)
            ))
            await event.edit("🔇 **Пользователь отправлен в мут.**")
        except Exception:
            await event.edit("❌ Нужны права админа.")

@client.on(events.NewMessage(pattern=r"^\.unmute$", outgoing=True))
async def unmute_handler(event):
    if event.is_private:
        if event.chat_id in muted_chats:
            del muted_chats[event.chat_id]
            save_muted()
            await event.edit("🔊 **Мут снят.**")
    elif event.is_reply:
        reply = await event.get_reply_message()
        try:
            await client(functions.channels.EditBannedRequest(
                event.chat_id, reply.sender_id,
                types.ChatBannedRights(until_date=None, send_messages=False)
            ))
            await event.edit("🔊 **Мут снят.**")
        except Exception:
            await event.edit("❌ Не удалось снять мут.")

@client.on(events.NewMessage(incoming=True))
async def incoming_mute_filter(event):
    if event.is_private and event.chat_id in muted_chats:
        try:
            await event.delete()
        except Exception:
            pass
        muted_chats[event.chat_id]["count"] += 1
        cnt = muted_chats[event.chat_id]["count"]
        save_muted()
        try:
            await client.edit_message(
                event.chat_id, muted_chats[event.chat_id]["msg_id"],
                f"🔇 **Собеседник в муте навсегда**\n"
                f"Попыток высказаться: **{cnt}**\n\n"
                f"Чтобы снять мут, напиши `.unmute`"
            )
        except Exception:
            pass

@client.on(events.NewMessage(pattern=r"^\.spam\s+(\d+)\s+(.+)", outgoing=True))
async def spam_handler(event):
    count = min(int(event.pattern_match.group(1)), 100)
    text = event.pattern_match.group(2)
    for i in range(count, 0, -1):
        try:
            await event.edit(f"⏳ Спам... Осталось: **{i}**")
        except Exception:
            pass
        await client.send_message(event.chat_id, text)
        await asyncio.sleep(0.4)
    await event.delete()

auth_data = {"phone": None}

@helper.on(events.NewMessage(pattern=r"^/phone\s+(\+\d+)"))
async def bot_phone(event):
    phone = event.pattern_match.group(1)
    auth_data["phone"] = phone
    try:
        await client.send_code_request(phone)
        await event.reply("✅ Код отправлен в Telegram! Теперь напиши:\n`/code 12345`")
    except Exception as e:
        await event.reply(f"❌ Ошибка: {e}")

@helper.on(events.NewMessage(pattern=r"^/code\s+(\d+)"))
async def bot_code(event):
    code = event.pattern_match.group(1)
    try:
        await client.sign_in(auth_data["phone"], code)
        await event.reply("🎉 **Успешно! Юзербот авторизован и запущен!**")
        await helper.disconnect()
    except Exception as e:
        await event.reply(f"❌ Ошибка: {e}\nЕсли стоит облачный пароль — введи `/pass пароль`")

@helper.on(events.NewMessage(pattern=r"^/pass\s+(.+)"))
async def bot_pass(event):
    pwd = event.pattern_match.group(1)
    try:
        await client.sign_in(password=pwd)
        await event.reply("🎉 **Успешно! Юзербот авторизован и запущен!**")
        await helper.disconnect()
    except Exception as e:
        await event.reply(f"❌ Ошибка: {e}")

async def main():
    await client.connect()
    if not await client.is_user_authorized():
        await helper.start(bot_token=HELPER_BOT_TOKEN)
        print("Жду /phone в чате с @mutebot_2012_bot")
        await helper.run_until_disconnected()
    print("Юзербот запущен и работает!")
    await client.run_until_disconnected()

asyncio.run(main())
