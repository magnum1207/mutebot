import re
import json
import pickle
import asyncio
from telethon import TelegramClient, events
from telethon.errors import FloodWaitError
from telethon.tl.functions.channels import EditBannedRequest
from telethon.tl.functions.contacts import BlockRequest, UnblockRequest
from telethon.tl.types import ChatBannedRights, InputDocument

api_id = 37770281          # ваш api_id с my.telegram.org (число, без кавычек)
api_hash = "8d69af8b3f208ccfd81da39f7c1e267b"  # ваш api_hash (в кавычках)

client = TelegramClient("userbot_session", api_id, api_hash)

# ===== сохранение мутов между перезапусками =====
MUTED_FILE = "muted.json"
try:
    with open(MUTED_FILE) as f:
        muted = set(tuple(x) for x in json.load(f))
except FileNotFoundError:
    muted = set()


def save_muted():
    with open(MUTED_FILE, "w") as f:
        json.dump(list(muted), f)


# ===== сохранённый стикер для уведомлений =====
STICKER_FILE = "sticker.pkl"
STICKER_CACHE = None


def get_saved_sticker():
    global STICKER_CACHE
    if STICKER_CACHE is not None:
        return STICKER_CACHE
    try:
        with open(STICKER_FILE, "rb") as f:
            d = pickle.load(f)
        STICKER_CACHE = InputDocument(
            id=d["id"],
            access_hash=d["access_hash"],
            file_reference=d["file_reference"],
        )
        return STICKER_CACHE
    except Exception:
        return None


def is_admin(chat) -> bool:
    try:
        return bool(chat.admin_rights or chat.creator)
    except AttributeError:
        return False


async def send_mute_notice(event, text):
    """Отправляет уведомление и, если стикер сохранён, стикер."""
    await event.respond(text)
    sticker = get_saved_sticker()
    if sticker:
        try:
            await event.respond(file=sticker)
        except Exception:
            pass  # если стикер вдруг не отправился — не критично


# ==================== MUTE ====================

@client.on(events.NewMessage(pattern=r"^\.mute$", outgoing=True))
async def mute_cmd(event):
    chat = await event.get_chat()
    reply = await event.get_reply_message()
    await event.delete()  # стираем команду

    # --- личка: режим удаления сообщений собеседника ---
    if event.is_private:
        muted.add((chat.id, chat.id))
        save_muted()
        await send_mute_notice(event, "🔇 Собеседник в муте навсегда!\nЧтобы снять мут, напишите .unmute")
        return

    # --- группа: настоящий мут ---
    if not reply:
        await event.respond("Ответьте командой `.mute` на сообщение человека, которого мутим.")
        return

    target_user = await reply.get_sender()

    if not is_admin(chat):
        await event.respond("Мне нужны права администратора с правом блокировать участников.")
        return

    try:
        await client(EditBannedRequest(
            chat,
            target_user,
            ChatBannedRights(until_date=None, send_messages=True)
        ))
    except Exception as e:
        await event.respond(f"Не получилось замутить: {e}")
        return

    muted.add((chat.id, target_user.id))
    save_muted()
    await send_mute_notice(event, f"🔇 {target_user.first_name} в муте навсегда!\nЧтобы снять мут, напишите .unmute")


@client.on(events.NewMessage(pattern=r"^\.unmute$", outgoing=True))
async def unmute_cmd(event):
    chat = await event.get_chat()
    reply = await event.get_reply_message()
    await event.delete()

    # --- личка ---
    if event.is_private:
        muted.discard((chat.id, chat.id))
        save_muted()
        await send_mute_notice(event, "🔊 Тишина снята, можно писать!")
        return

    # --- группа ---
    if not reply:
        await event.respond("Ответьте командой `.unmute` на сообщение человека.")
        return

    target_user = await reply.get_sender()

    if not is_admin(chat):
        await event.respond("Мне нужны права администратора.")
        return

    try:
        await client(EditBannedRequest(
            chat,
            target_user,
            ChatBannedRights(until_date=None, send_messages=False)
        ))
    except Exception as e:
        await event.respond(f"Не получилось размутить: {e}")
        return

    muted.discard((chat.id, target_user.id))
    save_muted()
    await send_mute_notice(event, f"🔊 {target_user.first_name} размучен!")


@client.on(events.NewMessage(incoming=True))
async def auto_delete(event):
    """В личке удаляем сообщения замученного собеседника."""
    if event.is_private and (event.chat_id, event.chat_id) in muted:
        try:
            await event.delete()
        except Exception:
            pass


# ==================== СОХРАНЕНИЕ СТИКЕРА ====================

@client.on(events.NewMessage(pattern=r"^\.sticker$", outgoing=True))
async def sticker_cmd(event):
    reply = await event.get_reply_message()
    if not reply or not reply.sticker:
        await event.reply("Ответьте командой `.sticker` на стикер, который бот будет слать при муте.")
        return

    doc = reply.sticker
    with open(STICKER_FILE, "wb") as f:
        pickle.dump({
            "id": doc.id,
            "access_hash": doc.access_hash,
            "file_reference": doc.file_reference,
        }, f)

    global STICKER_CACHE
    STICKER_CACHE = None
    await event.delete()
    await event.respond("✅ Стикер сохранён! Теперь он будет отправляться при каждом муте.")


# ==================== SPAM СО СЧЁТЧИКОМ ====================

@client.on(events.NewMessage(pattern=r"^\.spam\s+(\d+)\s+(.+)", outgoing=True))
async def spam_cmd(event):
    count = int(event.pattern_match.group(1))
    text = event.pattern_match.group(2)

    if count > 1000:
        await event.respond("Максимум 1000 сообщений за раз.")
        return

    await event.delete()

    status = await event.respond(f"⏳ Осталось отправить: {count}")

    for i in range(count, 0, -1):
        try:
            await event.respond(text)
        except FloodWaitError as e:
            await status.edit(f"⏸ Пауза от Telegram: {e.seconds} сек...")
            await asyncio.sleep(e.seconds)
            await event.respond(text)

        try:
            await status.edit(f"⏳ Осталось отправить: {i - 1}")
        except Exception:
            pass

        await asyncio.sleep(0.3)

    await status.edit(f"✅ Готово! Отправлено {count} сообщений.")


print("Юзербот запущен...")
client.start()
client.run_until_disconnected()
