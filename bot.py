import os, re, json, asyncio, logging, aiohttp
from collections import deque
from telethon import TelegramClient, events, functions, types

API_ID = 37770281
API_HASH = "8d69af8b3f208ccfd81da39f7c1e267b"
HELPER_BOT_TOKEN = "9023616741:AAF0s5LbMEDw7xoj2lgNHKngyhgIBlhS5x0"

logging.basicConfig(level=logging.INFO)
os.makedirs("/app/data", exist_ok=True)
client = TelegramClient("/app/data/userbot_session", API_ID, API_HASH)
helper = TelegramClient("/app/data/helper_session", API_ID, API_HASH)

MUTED_FILE = "/app/data/muted.json"
muted_chats = json.load(open(MUTED_FILE, "r", encoding="utf-8")) if os.path.exists(MUTED_FILE) else {}
muted_chats = {int(k): v for k, v in muted_chats.items()}

def save_muted():
    with open(MUTED_FILE, "w", encoding="utf-8") as f:
        json.dump(muted_chats, f)

def reg_date(uid: int) -> str:
    dates = [
        (100000000, "2013–14"), (300000000, "2015–16"), (600000000, "2017–18"),
        (1000000000, "2019"), (1500000000, "2020"), (2100000000, "2021"),
        (5500000000, "2022"), (6600000000, "2023"), (7500000000, "2024")
    ]
    for limit, year in dates:
        if uid < limit:
            return f"{year} гг."
    return "2025–2026 гг."

SITES = [
    ("TikTok", "https://tiktok.com@{u}", ["Couldn't find this account", "Пользователь не найден"]),
    ("GitHub", "https://github.com{u}", ["Not Found"]),
    ("Steam", "https://steamcommunity.com{u}", ["The specified profile could not be found"]),
    ("Twitch", "https://twitch.tv{u}", ["Sorry. Unless you’ve got a time machine"]),
    ("Reddit", "https://reddit.com{u}", ["Sorry, nobody on Reddit goes by that name"]),
    ("YouTube", "https://youtube.com@{u}", ["404 Not Found"]),
    ("Pinterest", "https://pinterest.com{u}/", ["User not found", "Пользователь не найден"]),
    ("SoundCloud", "https://soundcloud.com{u}", ["We can’t find that user"]),
    ("Habr", "https://habr.com{u}/", ["Страница не найдена", "404"]),
    ("Pikabu", "https://pikabu.ru@{u}", ["Страница не найдена", "404"])
]

async def scan_web(username: str) -> list:
    u = username.lstrip("@").strip()
    if not u:
        return []
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0",
        "Accept-Language": "ru-RU,ru;q=0.9"
    }
    found = []
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=6)) as s:
        async def check_vk():
            vk_url = f"https://vk.com{u}"
            try:
                async with s.get(vk_url, headers=headers) as r:
                    if r.status == 200:
                        t = await r.text(errors="ignore")
                        if not any(x in t.lower() for x in ["404 not found", "страница удалена", "страница не найдена"]):
                            m = re.search(r"<title>(.*?)</title>", t, re.I | re.S)
                            name = re.sub(r"\s*\|\s*(ВКонтакте|VK).*$", "", m.group(1)).strip() if m else ""
                            label = f" — **{name}** (номер в ВК скрыт)" if name and name.lower() not in ["вконтакте", "vk"] else ""
                            found.append(f"• [ВКонтакте]({vk_url}){label}")
            except Exception:
                pass

        async def check_site(name, url_t, bad):
            url = url_t.format(u=u)
            try:
                async with s.get(url, headers=headers) as r:
                    if r.status == 200:
                        t = (await r.text(errors="ignore")).lower()
                        if not any(b.lower() in t for b in bad):
                            found.append(f"• [{name}]({url})")
            except Exception:
                pass

        await asyncio.gather(check_vk(), *(check_site(n, url, b) for n, url, b in SITES))
    return found

msg_cache, cache_order = {}, deque(maxlen=1500)

@client.on(events.NewMessage(incoming=True))
async def incoming_tracker(event):
    if not event.is_private:
        return
    sender = await event.get_sender()
    name = getattr(sender, "first_name", "Собеседник")
    uname = f" (@{sender.username})" if getattr(sender, "username", None) else ""
    if len(cache_order) == cache_order.maxlen:
        msg_cache.pop(cache_order.popleft(), None)
    cache_order.append(event.id)
    msg_cache[event.id] = {
        "chat": event.chat_id,
        "sender": f"{name}{uname}",
        "text": event.raw_text or "",
        "media": event.media if (event.media and not getattr(event.media, "ttl_seconds", None)) else None
    }
    ttl = getattr(event.media, "ttl_seconds", None) if event.media else None
    if ttl:
        path = await event.download_media(file="/app/data/temp_ttl")
        if path:
            await client.send_file("me", path, caption=f"🔥 **Одноразовое медиа** ({ttl} сек.)\n👤 От: **{name}**{uname}")
            if os.path.exists(path):
                os.remove(path)

@client.on(events.MessageDeleted())
async def deleted_handler(event):
    for mid in event.deleted_ids:
        c = msg_cache.pop(mid, None)
        if not c or (c["chat"] in muted_chats and muted_chats[c["chat"]].get("left", 0) == 0):
            continue
        cap = f"🗑 **Удалённое сообщение**\n👤 От: **{c['sender']}**\n\n{c['text']}"
        try:
            if c["media"]:
                await client.send_file("me", c["media"], caption=cap)
            elif c["text"]:
                await client.send_message("me", cap)
        except Exception:
            if c["text"]:
                await client.send_message("me", cap)

@client.on(events.NewMessage(pattern=r"^\.(?:info|unfo)(?:\s+(.+))?$", outgoing=True))
async def info_handler(event):
    arg = event.pattern_match.group(1)
    await event.edit("🔍 **Проверяю Telegram и ВКонтакте...**")
    if arg:
        target = int(arg.strip()) if arg.strip().isdigit() else arg.strip()
    elif event.is_reply:
        target = (await event.get_reply_message()).sender_id
    elif event.is_private:
        target = event.chat_id
    else:
        target = None

    if not target:
        return await event.edit("❌ Напиши `.info @ник` в Избранном или `.info` в личке.")

    try:
        full = await client(functions.users.GetFullUserRequest(target))
        u = full.users[0]
        fname = f"{u.first_name or ''} {u.last_name or ''}".strip() or "Без имени"
        extra_nicks = getattr(u, "usernames", None) or []
        nicks = ([f"@{u.username}"] if u.username else []) + [
            f"@{x.username}" for x in extra_nicks if getattr(x, "active", False) and x.username != u.username
        ]
        phone = f"`+{u.phone}` ([WhatsApp](https://wa.me{u.phone}))" if getattr(u, "phone", None) else "Скрыт"
        photos = await client.get_profile_photos(u.id, limit=0)
        common = await client(functions.messages.GetCommonChatsRequest(user_id=u.id, max_id=0, limit=15))
        chats, msgs = [], []
        for ch in common.chats:
            chats.append(f"[{ch.title}](https://t.me{ch.username})" if getattr(ch, "username", None) else ch.title)
            async for m in client.iter_messages(ch.id, from_user=u.id, limit=2):
                if m.raw_text:
                    snippet = m.raw_text[:70].replace("\n", " ")
                    msgs.append(f"• *{ch.title}*: «{snippet}»")

        web = await scan_web(nicks[0]) if nicks else []
        rep = (
            f"🗂 **Досье**\n\n"
            f"👤 **Имя:** {fname}\n"
            f"🆔 **ID:** `{u.id}` (~{reg_date(u.id)})\n"
            f"🔗 **Ник:** {', '.join(nicks) if nicks else 'Нет'}\n"
            f"📱 **Телефон / WA:** {phone}\n"
            f"🖼 **Фото:** {photos.total} | 📝 **О себе:** {full.full_user.about or '—'}\n"
            f"👥 **Общие чаты ({len(common.chats)}):** {', '.join(chats) if chats else 'Нет'}"
            + ("\n\n💬 **В общих чатах:**\n" + "\n".join(msgs[:5]) if msgs else "")
            + ("\n\n🌐 **Найдено по нику:**\n" + "\n".join(web) if web else "\n\n🌐 **По нику на сайтах:** не найдено")
        )
        if event.chat_id == (await client.get_me()).id:
            await event.edit(rep, link_preview=False)
        else:
            await client.send_message("me", rep, link_preview=False)
            await event.delete()
    except Exception as e:
        await event.edit(f"❌ Ошибка: `{e}`")

@client.on(events.NewMessage(pattern=r"^\.mute(?:\s+(\d+))?$", outgoing=True))
async def mute_handler(event):
    lim = int(event.pattern_match.group(1)) if event.pattern_match.group(1) else 0
    if event.is_private:
        txt = (
            f"⏳ **Лимит сообщений**\nОсталось: **{lim}**\n\nСнять: `.unmute`"
            if lim > 0 else
            "🔇 **Собеседник в муте**\nЗаблокировано: **0**\n\nСнять: `.unmute`"
        )
        msg = await event.edit(txt)
        muted_chats[event.chat_id] = {"msg_id": msg.id, "left": lim, "blocked": 0}
        save_muted()
    elif event.is_reply:
        r = await event.get_reply_message()
        await client(functions.channels.EditBannedRequest(
            event.chat_id, r.sender_id, types.ChatBannedRights(until_date=None, send_messages=True)
        ))
        await event.edit("🔇 **Мут выдан.**")

@client.on(events.NewMessage(pattern=r"^\.unmute$", outgoing=True))
async def unmute_handler(event):
    if event.is_private and event.chat_id in muted_chats:
        del muted_chats[event.chat_id]
        save_muted()
        await event.edit("🔊 **Мут снят.**")
    elif event.is_reply:
        r = await event.get_reply_message()
        await client(functions.channels.EditBannedRequest(
            event.chat_id, r.sender_id, types.ChatBannedRights(until_date=None, send_messages=False)
        ))
        await event.edit("🔊 **Мут снят.**")

@client.on(events.NewMessage(incoming=True))
async def mute_filter(event):
    if event.is_private and event.chat_id in muted_chats:
        d = muted_chats[event.chat_id]
        if d.get("left", 0) > 0:
            d["left"] -= 1
            save_muted()
            txt = (
                f"⏳ **Лимит сообщений**\nОсталось: **{d['left']}**\n\nСнять: `.unmute`"
                if d["left"] > 0 else
                "🔇 **Попытки кончились! Собеседник в муте.**\nЗаблокировано: **0**\n\nСнять: `.unmute`"
            )
            try:
                await client.edit_message(event.chat_id, d["msg_id"], txt)
            except Exception:
                pass
        else:
            msg_cache.pop(event.id, None)
            try:
                await event.delete()
            except Exception:
                pass
            d["blocked"] = d.get("blocked", 0) + 1
            save_muted()
            try:
                await client.edit_message(
                    event.chat_id, d["msg_id"],
                    f"🔇 **Попытки кончились! Собеседник в муте.**\nЗаблокировано: **{d['blocked']}**\n\nСнять: `.unmute`"
                )
            except Exception:
                pass

@client.on(events.NewMessage(pattern=r"^\.spam\s+(\d+)\s+(.+)", outgoing=True))
async def spam_handler(event):
    cnt, txt = min(int(event.pattern_match.group(1)), 100), event.pattern_match.group(2)
    for i in range(cnt, 0, -1):
        try:
            await event.edit(f"⏳ Спам... Осталось: **{i}**")
        except Exception:
            pass
        await client.send_message(event.chat_id, txt)
        await asyncio.sleep(0.4)
    await event.delete()

auth_data = {"phone": None}

@helper.on(events.NewMessage(pattern=r"^/phone\s+(\+\d+)"))
async def bot_phone(event):
    auth_data["phone"] = event.pattern_match.group(1)
    await client.send_code_request(auth_data["phone"])
    await event.reply("✅ Код отправлен! Введи: `/login 12-34-56 пароль`")

@helper.on(events.NewMessage(pattern=r"^/login\s+([\d\-]+)\s+(.+)"))
async def bot_login(event):
    code, pwd = re.sub(r"\D", "", event.pattern_match.group(1)), event.pattern_match.group(2)
    try:
        try:
            await client.sign_in(auth_data["phone"], code)
        except Exception:
            await client.sign_in(password=pwd)
        await event.reply("🎉 **Успешно! Юзербот запущен!**")
        await helper.disconnect()
    except Exception as e:
        await event.reply(f"❌ Ошибка: {e}")

async def main():
    await client.connect()
    if not await client.is_user_authorized():
        await helper.start(bot_token=HELPER_BOT_TOKEN)
        await helper.run_until_disconnected()
    print("Юзербот запущен!")
    await client.run_until_disconnected()

asyncio.run(main())

