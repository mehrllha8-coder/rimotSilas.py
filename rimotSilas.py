# ═══════════════════════════════════════════════════════════
# ✏️ ACCOUNTS — این بخش رو پر کن
# ═══════════════════════════════════════════════════════════
MAIN_ID    = 38999977
MAIN_HASH  = "10aca93a1da1f7d8990fc8f7867b34fc"
MAIN_PHONE = "+93779838254"

SUB1_ID,    SUB1_HASH,    SUB1_PHONE    = 25454423, "43fd580dbabe5119a0c99808298c15f4", "+989154051976"
SUB2_ID,    SUB2_HASH,    SUB2_PHONE    = 30995548, "9303828d0fa36722a8e061a085a40133", "+93790069291"
SUB3_ID,    SUB3_HASH,    SUB3_PHONE    = 39029543, "28e6b7cb3a13c2ecb39d9ae43bd46a7c", "+93765565781"
SUB4_ID,    SUB4_HASH,    SUB4_PHONE    = 30312845, "c268f843f0ff7825279b4ed3f29c5c5a", "+93790882491"
SUB5_ID,    SUB5_HASH,    SUB5_PHONE    = 37381734, "6906dde3b4926beafc7c89651cb7c8b0", "+93799596242"
SUB6_ID,    SUB6_HASH,    SUB6_PHONE    = 36522533, "eebcf68c6bb2abf4ad3b05c1b1fbec09", "+14244127967"


MENTION_EMOJI = "☭"
# ═══════════════════════════════════════════════════════════

import asyncio, re, os, json, datetime
from telethon import TelegramClient, events
from telethon.tl.functions.messages import (
    ImportChatInviteRequest, ExportChatInviteRequest,
    DeleteChatUserRequest, GetScheduledHistoryRequest,
    DeleteScheduledMessagesRequest,
)
from telethon.tl.functions.channels import JoinChannelRequest, LeaveChannelRequest
from telethon.tl.functions.account import UpdateProfileRequest
from telethon.tl.functions.photos import UploadProfilePhotoRequest
from telethon.tl.types import Channel, Chat
from telethon.errors import (
    UserAlreadyParticipantError, InviteHashExpiredError, InviteHashInvalidError,
    ChannelsTooMuchError, ChannelPrivateError, ChatAdminRequiredError,
    FloodWaitError, UsernameOccupiedError, UsernameInvalidError,
    UsernameNotModifiedError, InviteRequestSentError,
)

MAIN = {"api_id": MAIN_ID, "api_hash": MAIN_HASH, "phone": MAIN_PHONE}
SUBS = [
    {"api_id": SUB1_ID, "api_hash": SUB1_HASH, "phone": SUB1_PHONE},
    {"api_id": SUB2_ID, "api_hash": SUB2_HASH, "phone": SUB2_PHONE},
    {"api_id": SUB3_ID, "api_hash": SUB3_HASH, "phone": SUB3_PHONE},
    {"api_id": SUB4_ID, "api_hash": SUB4_HASH, "phone": SUB4_PHONE},
    {"api_id": SUB5_ID, "api_hash": SUB5_HASH, "phone": SUB5_PHONE},
    {"api_id": SUB6_ID, "api_hash": SUB6_HASH, "phone": SUB6_PHONE},
]

STATE_FILE  = "state.json"
ADMINS_FILE = "admins.json"
GIF_FILE    = "saved_gif.mp4"

STATE = {
    "mode": "parallel",
    "delay": 30.0,
    "text_delay": 60.0,
    "gif_delay": 60.0,
    "profile_delay": 60.0,
    "leave_delay": 2.0,
    "cancel_event": None,
    "running": False,
}
main_client = None
sub_clients = []
MAIN_USER_ID = None
authorized_admins = set()
current_mentions = []


def load_state():
    if not os.path.exists(STATE_FILE):
        return
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        for k in ("mode", "delay", "text_delay", "gif_delay", "profile_delay", "leave_delay"):
            if k in data:
                STATE[k] = data[k]
    except Exception:
        pass


def save_state():
    data = {k: STATE[k] for k in ("mode", "delay", "text_delay", "gif_delay", "profile_delay", "leave_delay")}
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f)


def load_admins():
    global authorized_admins
    if os.path.exists(ADMINS_FILE):
        try:
            with open(ADMINS_FILE, "r", encoding="utf-8") as f:
                authorized_admins = set(json.load(f))
        except Exception:
            authorized_admins = set()


def save_admins():
    with open(ADMINS_FILE, "w", encoding="utf-8") as f:
        json.dump(list(authorized_admins), f)


def normalize_digits(s):
    return s.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))


async def is_authorized(event):
    if event.out:
        return True
    try:
        sender = await event.get_sender()
    except Exception:
        return False
    return sender and (sender.id == MAIN_USER_ID or sender.id in authorized_admins)


async def is_main(event):
    if event.out:
        return True
    try:
        sender = await event.get_sender()
    except Exception:
        return False
    return sender and sender.id == MAIN_USER_ID


async def safe_edit(event, text, **kw):
    try:
        return await event.edit(text, **kw)
    except Exception:
        try:
            return await event.respond(text, **kw)
        except Exception as e:
            print(f"⚠️ safe_edit: {e}")
            return None


async def interruptible_sleep(seconds):
    try:
        await asyncio.wait_for(STATE["cancel_event"].wait(), timeout=seconds)
        return True
    except asyncio.TimeoutError:
        return False


async def cleanup(event, delay=0):
    if delay:
        await asyncio.sleep(delay)
    try:
        await event.delete()
    except Exception:
        pass


def parse_invite(text):
    text = (text or "").strip()
    m = re.search(r't\.me/(?:\+|joinchat/)([A-Za-z0-9_-]+)', text)
    if m: return ("hash", m.group(1))
    m = re.search(r't\.me/([A-Za-z][A-Za-z0-9_]{3,})', text)
    if m: return ("public", m.group(1))
    m = re.match(r'^@([A-Za-z][A-Za-z0-9_]{3,})$', text)
    if m: return ("public", m.group(1))
    return None


def parse_tme_link(text):
    m = re.search(r't\.me/c/(\d+)/(\d+)', text)
    if m:
        return ("-100" + m.group(1), int(m.group(2)))
    m = re.search(r't\.me/([A-Za-z][A-Za-z0-9_]{3,})/(\d+)', text)
    if m:
        return (m.group(1), int(m.group(2)))
    return None


async def resolve_link(client, link):
    parsed = parse_tme_link(link)
    if not parsed:
        return None, None
    chat_ref, msg_id = parsed
    try:
        if chat_ref.startswith("-100"):
            entity = await client.get_entity(int(chat_ref))
        else:
            entity = await client.get_entity(chat_ref)
        return entity, msg_id
    except Exception as e:
        print(f"❌ resolve_link: {e}")
        return None, None


async def get_reply_sender(event):
    if not event.reply_to_msg_id:
        return None
    try:
        replied = await event.get_reply_message()
        return await replied.get_sender()
    except Exception:
        return None


def build_mention_html(user_id):
    return f'<a href="tg://user?id={user_id}">{MENTION_EMOJI}</a>'


def build_text_with_mentions(base_text, extra_ids=None, auto_id=None):
    ids = []
    if auto_id:
        ids.append(auto_id)
    if extra_ids:
        ids.extend(extra_ids)
    if not ids:
        return base_text
    mentions = " ".join(build_mention_html(i) for i in ids)
    return f"{base_text} {mentions}"
    

async def _send_one(client, chat_id, text, reply_to, file_path):
    try:
        if file_path:
            if reply_to:
                await client.send_file(chat_id, file=file_path, reply_to=reply_to)
            else:
                await client.send_file(chat_id, file=file_path)
        else:
            kwargs = {"parse_mode": "html"}
            if reply_to:
                kwargs["reply_to"] = reply_to
            await client.send_message(chat_id, text, **kwargs)
        return True
    except FloodWaitError as e:
        print(f"⏳ {client.session.filename}: wait {e.seconds}s")
        return False
    except Exception as e:
        print(f"❌ {client.session.filename}: {type(e).__name__}: {e}")
        return False


async def run_live(clients, chat_id, text_builder, delay, reply_to=None, file_path=None):
    STATE["cancel_event"].clear()
    STATE["running"] = True
    mode = STATE["mode"]
    round_no = 0
    total_sent = 0
    try:
        while not STATE["cancel_event"].is_set():
            round_no += 1
            text = text_builder() if text_builder else None
            if mode == "parallel":
                tasks = [_send_one(c, chat_id, text, reply_to, file_path) for c in clients]
                results = await asyncio.gather(*tasks)
                total_sent += sum(1 for r in results if r)
                print(f"✅ round {round_no} | sent={sum(1 for r in results if r)}/{len(clients)} | total={total_sent}")
                if await interruptible_sleep(delay):
                    break
            else:
                for i, c in enumerate(clients, start=1):
                    if STATE["cancel_event"].is_set():
                        break
                    ok = await _send_one(c, chat_id, text, reply_to, file_path)
                    if ok:
                        total_sent += 1
                    print(f"✅ round {round_no} ({i}/{len(clients)}) | total={total_sent}")
                    if await interruptible_sleep(delay):
                        break
                if STATE["cancel_event"].is_set():
                    break
    finally:
        STATE["running"] = False
    print(f"\n✅ done. rounds={round_no} total={total_sent}")
    try:
        await main_client.send_message("me", f"✅ Run finished\nRounds: {round_no}\nTotal: {total_sent}")
    except Exception:
        pass


async def schedule_all(clients, chat_id, text_builder, interval_sec, count, reply_to=None, file_path=None):
    now = datetime.datetime.now(datetime.timezone.utc)
    total_registered = 0
    for client in clients:
        try:
            input_file = None
            if file_path:
                input_file = await client.upload_file(file_path)
            for i in range(count):
                schedule_date = now + datetime.timedelta(seconds=interval_sec * (i + 1))
                text = text_builder() if text_builder else None
                try:
                    if file_path:
                        await client.send_file(chat_id, file=input_file, reply_to=reply_to, schedule=schedule_date)
                    else:
                        kwargs = {"parse_mode": "html", "schedule": schedule_date}
                        if reply_to:
                            kwargs["reply_to"] = reply_to
                        await client.send_message(chat_id, text, **kwargs)
                    total_registered += 1
                except FloodWaitError as e:
                    print(f"⏳ {client.session.filename}: wait {e.seconds}s")
                except Exception as e:
                    print(f"❌ {client.session.filename} #{i}: {type(e).__name__}: {e}")
            print(f"✅ scheduled {count} msgs for {client.session.filename}")
        except Exception as e:
            print(f"❌ {client.session.filename}: {type(e).__name__}: {e}")
    print(f"\n✅ total scheduled: {total_registered}")
    try:
        await main_client.send_message("me", f"✅ Scheduled\nTotal registered: {total_registered}")
    except Exception:
        pass


async def schedule_main_only(chat_id, text_builder, interval_sec, count, reply_to=None, file_path=None):
    now = datetime.datetime.now(datetime.timezone.utc)
    input_file = None
    if file_path:
        input_file = await main_client.upload_file(file_path)
    total = 0
    for i in range(count):
        schedule_date = now + datetime.timedelta(seconds=interval_sec * (i + 1))
        text = text_builder() if text_builder else None
        try:
            if file_path:
                await main_client.send_file(chat_id, file=input_file, reply_to=reply_to, schedule=schedule_date)
            else:
                kwargs = {"parse_mode": "html", "schedule": schedule_date}
                if reply_to:
                    kwargs["reply_to"] = reply_to
                await main_client.send_message(chat_id, text, **kwargs)
            total += 1
        except FloodWaitError as e:
            print(f"⏳ wait {e.seconds}s")
        except Exception as e:
            print(f"❌ #{i}: {type(e).__name__}: {e}")
    print(f"✅ scheduled main: {total}/{count}")


async def list_scheduled_any(clients, chat_id):
    lines = []
    for c in clients:
        try:
            r = await c(GetScheduledHistoryRequest(peer=chat_id, hash=0))
            lines.append(f"{c.session.filename}: {len(r.messages)} scheduled")
        except Exception as e:
            lines.append(f"{c.session.filename}: error ({type(e).__name__})")
    return "\n".join(lines)


async def cancel_scheduled_any(clients, chat_id):
    n = 0
    for c in clients:
        try:
            r = await c(GetScheduledHistoryRequest(peer=chat_id, hash=0))
            ids = [m.id for m in r.messages]
            if ids:
                await c(DeleteScheduledMessagesRequest(peer=chat_id, id=ids))
                n += len(ids)
        except Exception:
            pass
    return n


def make_text_builder(base_text, auto_id=None):
    def _b():
        return build_text_with_mentions(base_text, current_mentions, auto_id=auto_id)
    return _b


def make_plain_builder(base_text):
    def _b():
        return base_text
    return _b


async def handle_shoroo(event):
    if not await is_authorized(event):
        return
    base = event.pattern_match.group(1).strip()
    parts = [p.strip() for p in base.split("|")]
    text = parts[0]
    delay = STATE["delay"]
    if len(parts) >= 2:
        try:
            delay = float(normalize_digits(parts[1]))
        except ValueError:
            pass
    replied = await get_reply_sender(event)
    auto_id = replied.id if replied else None
    chat_id = event.chat_id
    await cleanup(event)
    current_mentions.clear()
    print(f"\n⏳ /شروع | mode={STATE['mode']} delay={delay}")
    builder = make_text_builder(text, auto_id=auto_id)
    await run_live(sub_clients, chat_id, builder, delay)


async def handle_rip(event):
    if not await is_authorized(event):
        return
    if not event.reply_to_msg_id:
        await safe_edit(event, "❌ Reply to a message.")
        return
    base = event.pattern_match.group(1).strip()
    parts = [p.strip() for p in base.split("|")]
    text = parts[0]
    delay = STATE["delay"]
    if len(parts) >= 2:
        try:
            delay = float(normalize_digits(parts[1]))
        except ValueError:
            pass
    replied = await event.get_reply_message()
    chat_id = event.chat_id
    await cleanup(event)
    current_mentions.clear()
    builder = make_text_builder(text)
    await run_live(sub_clients, chat_id, builder, delay, reply_to=replied.id)


async def handle_gif(event):
    if not await is_authorized(event):
        return
    if not os.path.exists(GIF_FILE):
        await safe_edit(event, "❌ No gif saved.")
        return
    raw = (event.pattern_match.group(1) or "").strip() if event.pattern_match else "".strip() if event.pattern_match else ""
    chat_id = event.chat_id
    reply_to_id = None
    delay = STATE["gif_delay"]
    if raw:
        ent, mid = await resolve_link(main_client, raw)
        if ent is None:
            await safe_edit(event, "❌ Invalid link.")
            return
        chat_id, reply_to_id = ent.id, mid
    elif event.reply_to_msg_id:
        reply_to_id = event.reply_to_msg_id
    else:
        await safe_edit(event, "❌ Reply or give a link.")
        return
    await cleanup(event)
    await run_live(sub_clients, chat_id, None, delay, reply_to=reply_to_id, file_path=GIF_FILE)


async def handle_teks(event):
    if not await is_authorized(event):
        return
    raw = event.pattern_match.group(1).strip()
    parts = [p.strip() for p in raw.split("|")]
    text = parts[0]
    delay = STATE["text_delay"]
    chat_id = event.chat_id
    reply_to_id = None
    if len(parts) >= 2:
        p1 = parts[1]
        if p1.startswith("http") or p1.startswith("t.me"):
            ent, mid = await resolve_link(main_client, p1)
            if ent is None:
                await safe_edit(event, "❌ Invalid link.")
                return
            chat_id, reply_to_id = ent.id, mid
        else:
            try:
                delay = float(normalize_digits(p1))
            except ValueError:
                pass
    if reply_to_id is None:
        if event.reply_to_msg_id:
            reply_to_id = event.reply_to_msg_id
        else:
            await safe_edit(event, "❌ Reply or give a link.")
            return
    await cleanup(event)
    builder = make_text_builder(text)
    await run_live(sub_clients, chat_id, builder, delay, reply_to=reply_to_id)


async def handle_m_shoroo(event):
    if not await is_main(event):
        return
    base = event.pattern_match.group(1).strip()
    parts = [p.strip() for p in base.split("|")]
    text = parts[0]
    delay = STATE["delay"]
    if len(parts) >= 2:
        try:
            delay = float(normalize_digits(parts[1]))
        except ValueError:
            pass
    replied = await get_reply_sender(event)
    auto_id = replied.id if replied else None
    chat_id = event.chat_id
    await cleanup(event)
    current_mentions.clear()
    builder = make_text_builder(text, auto_id=auto_id)
    await run_live([main_client], chat_id, builder, delay)


async def handle_m_rip(event):
    if not await is_main(event):
        return
    if not event.reply_to_msg_id:
        await safe_edit(event, "❌ Reply to a message.")
        return
    raw = event.pattern_match.group(1).strip()
    parts = [p.strip() for p in raw.split("|")]
    text = parts[0]
    delay = STATE["delay"]
    if len(parts) >= 2:
        try:
            delay = float(normalize_digits(parts[1]))
        except ValueError:
            pass
    replied = await event.get_reply_message()
    chat_id = event.chat_id
    await cleanup(event)
    current_mentions.clear()
    builder = make_text_builder(text)
    await run_live([main_client], chat_id, builder, delay, reply_to=replied.id)


async def handle_m_gif(event):
    if not await is_main(event):
        return
    if not os.path.exists(GIF_FILE):
        await safe_edit(event, "❌ No gif saved.")
        return
    raw = (event.pattern_match.group(1) or "").strip() if event.pattern_match else "".strip() if event.pattern_match else ""
    chat_id = event.chat_id
    reply_to_id = None
    delay = STATE["gif_delay"]
    if raw:
        ent, mid = await resolve_link(main_client, raw)
        if ent is None:
            await safe_edit(event, "❌ Invalid link.")
            return
        chat_id, reply_to_id = ent.id, mid
    elif event.reply_to_msg_id:
        reply_to_id = event.reply_to_msg_id
    else:
        await safe_edit(event, "❌ Reply or give a link.")
        return
    await cleanup(event)
    await run_live([main_client], chat_id, None, delay, reply_to=reply_to_id, file_path=GIF_FILE)


async def handle_m_teks(event):
    if not await is_main(event):
        return
    raw = event.pattern_match.group(1).strip()
    parts = [p.strip() for p in raw.split("|")]
    text = parts[0]
    delay = STATE["text_delay"]
    chat_id = event.chat_id
    reply_to_id = None
    if len(parts) >= 2:
        p1 = parts[1]
        if p1.startswith("http") or p1.startswith("t.me"):
            ent, mid = await resolve_link(main_client, p1)
            if ent is None:
                await safe_edit(event, "❌ Invalid link.")
                return
            chat_id, reply_to_id = ent.id, mid
        else:
            try:
                delay = float(normalize_digits(p1))
            except ValueError:
                pass
    if reply_to_id is None:
        if event.reply_to_msg_id:
            reply_to_id = event.reply_to_msg_id
        else:
            await safe_edit(event, "❌ Reply or give a link.")
            return
    await cleanup(event)
    builder = make_text_builder(text)
    await run_live([main_client], chat_id, builder, delay, reply_to=reply_to_id)


async def handle_stop(event):
    if not await is_authorized(event):
        return
    if not STATE["running"]:
        await safe_edit(event, "ℹ️ Nothing running.")
        return
    STATE["cancel_event"].set()
    current_mentions.clear()
    await safe_edit(event, "⛔ Stopping...")


async def handle_status(event):
    if not await is_authorized(event):
        return
    s = "🟢 running" if STATE["running"] else "⚪ idle"
    await safe_edit(
        event,
        f"**Status:** {s}\n**Mode:** {STATE['mode']}\n**Delay:** {STATE['delay']:g}s\n"
        f"**Text delay:** {STATE['text_delay']:g}s\n**Gif delay:** {STATE['gif_delay']:g}s\n"
        f"**Subs:** {len(sub_clients)}",
        parse_mode="md",
    )


async def handle_add_mention(event):
    if not await is_authorized(event):
        return
    sender = await get_reply_sender(event)
    if not sender:
        await safe_edit(event, "❌ Reply to a user.")
        return
    if sender.id not in current_mentions:
        current_mentions.append(sender.id)
    await safe_edit(event, f"✅ Added. Total: {len(current_mentions)}")


async def handle_remove_mention(event):
    if not await is_authorized(event):
        return
    sender = await get_reply_sender(event)
    if not sender:
        await safe_edit(event, "❌ Reply to a user.")
        return
    if sender.id in current_mentions:
        current_mentions.remove(sender.id)
    await safe_edit(event, f"✅ Removed. Total: {len(current_mentions)}")


async def handle_id(event):
    if not await is_authorized(event):
        return
    replied = await get_reply_sender(event)
    if replied:
        uname = f"@{replied.username}" if replied.username else "-"
        await safe_edit(
            event,
            f"**User ID:** `{replied.id}`\n**Name:** {replied.first_name or '-'}\n**Username:** {uname}",
            parse_mode="md",
        )
        return
    chat = await event.get_chat()
    lines = [f"**Chat ID:** `{chat.id}`", f"**Type:** {type(chat).__name__}"]
    if hasattr(chat, "title"):
        lines.append(f"**Title:** {chat.title}")
    if getattr(chat, "username", None):
        lines.append(f"**Username:** @{chat.username}")
    await safe_edit(event, "\n".join(lines), parse_mode="md")


async def handle_stats(event):
    if not await is_authorized(event):
        return
    chat = await event.get_chat()
    if not isinstance(chat, (Channel, Chat)):
        await safe_edit(event, "❌ Not a group.")
        return
    try:
        count = await main_client.get_participants(chat.id, limit=0)
        n = getattr(count, "total", "?")
    except Exception:
        n = "?"
    await safe_edit(
        event,
        f"**Chat ID:** `{chat.id}`\n**Title:** {getattr(chat,'title','?')}\n**Members:** {n}\n**Type:** {type(chat).__name__}",
        parse_mode="md",
    )


async def handle_time(event):
    if not await is_authorized(event):
        return
    sec = float(normalize_digits(event.pattern_match.group(1)))
    if sec < 0.5:
        await safe_edit(event, "❌ Min 0.5s.")
        return
    STATE["delay"] = sec
    save_state()
    await safe_edit(event, f"✅ Delay: {sec:g}s")


async def handle_parallel(event):
    if not await is_authorized(event):
        return
    STATE["mode"] = "parallel"
    save_state()
    await safe_edit(event, "✅ Mode: parallel")


async def handle_sequential(event):
    if not await is_authorized(event):
        return
    STATE["mode"] = "sequential"
    save_state()
    await safe_edit(event, "✅ Mode: sequential")


async def handle_text_delay(event):
    if not await is_authorized(event):
        return
    sec = float(normalize_digits(event.pattern_match.group(1)))
    STATE["text_delay"] = sec
    save_state()
    await safe_edit(event, f"✅ Text delay: {sec:g}s")


async def handle_gif_delay(event):
    if not await is_authorized(event):
        return
    sec = float(normalize_digits(event.pattern_match.group(1)))
    STATE["gif_delay"] = sec
    save_state()
    await safe_edit(event, f"✅ Gif delay: {sec:g}s")


async def handle_profile_delay(event):
    if not await is_authorized(event):
        return
    sec = float(normalize_digits(event.pattern_match.group(1)))
    STATE["profile_delay"] = sec
    save_state()
    await safe_edit(event, f"✅ Profile delay: {sec:g}s")


async def handle_set_gif(event):
    if not await is_authorized(event):
        return
    if not event.reply_to_msg_id:
        await safe_edit(event, "❌ Reply to a gif.")
        return
    replied = await event.get_reply_message()
    if not replied or not (replied.gif or replied.video or replied.document):
        await safe_edit(event, "❌ Not a gif/video.")
        return
    try:
        path = await main_client.download_media(replied, file=GIF_FILE)
        await safe_edit(event, f"✅ Gif saved: `{os.path.basename(path)}`", parse_mode="md")
    except Exception as e:
        await safe_edit(event, f"❌ {type(e).__name__}: {e}")


async def handle_del_gif(event):
    if not await is_authorized(event):
        return
    try:
        if os.path.exists(GIF_FILE):
            os.remove(GIF_FILE)
        await safe_edit(event, "✅ Gif removed.")
    except Exception as e:
        await safe_edit(event, f"❌ {e}")
        

async def run_on_subs(op, *args, delay=None):
    STATE["cancel_event"].clear()
    STATE["running"] = True
    d = delay if delay is not None else STATE["profile_delay"]
    try:
        for i, c in enumerate(sub_clients, start=1):
            if STATE["cancel_event"].is_set():
                break
            try:
                await op(c, *args)
                print(f"✅ {c.session.filename} ({i}/{len(sub_clients)})")
            except FloodWaitError as e:
                print(f"⏳ {c.session.filename}: {e.seconds}s")
            except Exception as e:
                print(f"❌ {c.session.filename}: {type(e).__name__}: {e}")
            if i < len(sub_clients) and await interruptible_sleep(d):
                break
    finally:
        STATE["running"] = False


async def _op_set_name(c, first, last=""):
    await c(UpdateProfileRequest(first_name=first, last_name=last or ""))


async def _op_set_bio(c, text):
    await c(UpdateProfileRequest(about=text))


async def _op_set_photo(c, path):
    up = await c.upload_file(path)
    await c(UploadProfilePhotoRequest(file=up))


async def _op_set_username(c, uname):
    try:
        await c(UpdateProfileRequest(username=uname))
    except UsernameNotModifiedError:
        pass


async def handle_name(event):
    if not await is_authorized(event):
        return
    raw = event.pattern_match.group(1).strip()
    first, last = raw, ""
    if "|" in raw:
        a, b = raw.split("|", 1)
        first, last = a.strip(), b.strip()
    await safe_edit(event, f"⏳ Setting name «{first} {last}»...")
    await run_on_subs(_op_set_name, first, last)
    await safe_edit(event, "✅ Done.")


async def handle_bio(event):
    if not await is_authorized(event):
        return
    text = event.pattern_match.group(1).strip()
    await safe_edit(event, "⏳ Setting bio...")
    await run_on_subs(_op_set_bio, text)
    await safe_edit(event, "✅ Done.")


async def handle_photo(event):
    if not await is_authorized(event):
        return
    if not event.reply_to_msg_id:
        await safe_edit(event, "❌ Reply to a photo.")
        return
    replied = await event.get_reply_message()
    if not replied or not replied.photo:
        await safe_edit(event, "❌ Not a photo.")
        return
    tmp = "__tmp_photo.jpg"
    try:
        path = await main_client.download_media(replied, file=tmp)
    except Exception as e:
        await safe_edit(event, f"❌ {e}")
        return
    await safe_edit(event, "⏳ Uploading...")
    await run_on_subs(_op_set_photo, path)
    try: os.remove(path)
    except Exception: pass
    await safe_edit(event, "✅ Done.")


async def handle_username(event):
    if not await is_authorized(event):
        return
    base = event.pattern_match.group(1).strip()
    await safe_edit(event, f"⏳ Setting usernames «{base}1..N»...")
    STATE["cancel_event"].clear()
    STATE["running"] = True
    try:
        for i, c in enumerate(sub_clients, start=1):
            if STATE["cancel_event"].is_set():
                break
            try:
                await _op_set_username(c, f"{base}{i}")
                print(f"✅ {c.session.filename} → @{base}{i}")
            except Exception as e:
                print(f"❌ {c.session.filename}: {type(e).__name__}")
            if i < len(sub_clients) and await interruptible_sleep(STATE["profile_delay"]):
                break
    finally:
        STATE["running"] = False
    await safe_edit(event, "✅ Done.")


async def _op_join_hash(c, h):
    try:
        await c(ImportChatInviteRequest(h))
    except (UserAlreadyParticipantError, InviteRequestSentError):
        pass


async def _op_join_public(c, u):
    try:
        await c(JoinChannelRequest(u))
    except UserAlreadyParticipantError:
        pass


async def _op_leave(c, chat_id):
    try:
        ent = await c.get_entity(chat_id)
        if isinstance(ent, Channel):
            await c(LeaveChannelRequest(ent))
        elif isinstance(ent, Chat):
            me = await c.get_me()
            await c(DeleteChatUserRequest(ent.id, me.id))
    except ChannelPrivateError:
        pass


async def handle_join(event):
    if not await is_authorized(event):
        return
    arg = event.pattern_match.group(1) if event.pattern_match else None
    if arg:
        parsed = parse_invite(arg)
        if not parsed:
            await safe_edit(event, "❌ Invalid link.")
            return
        kind, val = parsed
        await safe_edit(event, "⏳ Joining...")
        op = _op_join_hash if kind == "hash" else _op_join_public
        await run_on_subs(op, val, delay=STATE["leave_delay"])
        await safe_edit(event, "✅ Done.")
        return
    chat = await event.get_chat()
    if not isinstance(chat, (Channel, Chat)):
        await safe_edit(event, "❌ Not a group.")
        return
    if getattr(chat, "username", None):
        await safe_edit(event, f"⏳ Joining @{chat.username}...")
        await run_on_subs(_op_join_public, chat.username, delay=STATE["leave_delay"])
        await safe_edit(event, "✅ Done.")
        return
    try:
        r = await main_client(ExportChatInviteRequest(chat))
        h = r.link.split("/")[-1].lstrip("+")
    except ChatAdminRequiredError:
        await safe_edit(event, "❌ Not admin. Provide a link.")
        return
    await safe_edit(event, "⏳ Joining...")
    await run_on_subs(_op_join_hash, h, delay=STATE["leave_delay"])
    await safe_edit(event, "✅ Done.")


async def handle_leave(event):
    if not await is_authorized(event):
        return
    chat = await event.get_chat()
    if not isinstance(chat, (Channel, Chat)):
        await safe_edit(event, "❌ Run inside a group.")
        return
    await safe_edit(event, "⏳ Leaving...")
    await run_on_subs(_op_leave, event.chat_id, delay=STATE["leave_delay"])
    await safe_edit(event, "✅ Done.")


async def handle_add_admin(event):
    if not await is_main(event):
        return
    sender = await get_reply_sender(event)
    if not sender:
        await safe_edit(event, "❌ Reply to a user.")
        return
    if sender.id == MAIN_USER_ID:
        await safe_edit(event, "ℹ️ That's the main account.")
        return
    if sender.id in authorized_admins:
        await safe_edit(event, "ℹ️ Already admin.")
        return
    authorized_admins.add(sender.id)
    save_admins()
    await safe_edit(event, f"✅ {sender.first_name or sender.id} promoted.")


async def handle_del_admin(event):
    if not await is_main(event):
        return
    sender = await get_reply_sender(event)
    if not sender:
        await safe_edit(event, "❌ Reply to a user.")
        return
    if sender.id not in authorized_admins:
        await safe_edit(event, "ℹ️ Not an admin.")
        return
    authorized_admins.discard(sender.id)
    save_admins()
    await safe_edit(event, f"✅ {sender.first_name or sender.id} demoted.")


async def handle_list_admins(event):
    if not await is_authorized(event):
        return
    if not authorized_admins:
        await safe_edit(event, "ℹ️ No extra admins.")
        return
    lines = ["**Admins:**"]
    for uid in authorized_admins:
        try:
            u = await main_client.get_entity(uid)
            name = (u.first_name or "") + ((" " + u.last_name) if u.last_name else "")
            lines.append(f"• {name or uid} (`{uid}`)")
        except Exception:
            lines.append(f"• `{uid}`")
    await safe_edit(event, "\n".join(lines), parse_mode="md")


async def handle_m_zs(event):
    if not await is_main(event):
        return
    raw = event.pattern_match.group(1).strip()
    m = re.match(r'^(\d+)\s+(\d+)\s+([\s\S]+)$', raw)
    if not m:
        await safe_edit(event, "❌ Format: `/م زس <min> <count> <text>`", parse_mode="md")
        return
    minutes = int(m.group(1))
    count = int(m.group(2))
    text = m.group(3).strip()
    if count > 100:
        await safe_edit(event, "❌ Max 100.")
        return
    chat = await event.get_chat()
    if not isinstance(chat, (Channel, Chat)):
        await safe_edit(event, "❌ Run inside a group.")
        return
    await cleanup(event)
    await schedule_all(sub_clients, event.chat_id, make_plain_builder(text),
                       interval_sec=minutes * 60, count=count)


async def handle_m_zteks(event):
    if not await is_main(event):
        return
    raw = event.pattern_match.group(1).strip()
    parts = [p.strip() for p in raw.split("|")]
    if len(parts) < 3:
        await safe_edit(event, "❌ Format: `/م زتکس <text> | <sec> | <count>`", parse_mode="md")
        return
    text = parts[0]
    chat_id = event.chat_id
    reply_to_id = None
    idx = 1
    if parts[1].startswith("http") or parts[1].startswith("t.me"):
        ent, mid = await resolve_link(main_client, parts[1])
        if ent is None:
            await safe_edit(event, "❌ Invalid link.")
            return
        chat_id, reply_to_id = ent.id, mid
        idx = 2
    else:
        if event.reply_to_msg_id:
            reply_to_id = event.reply_to_msg_id
    try:
        sec = float(normalize_digits(parts[idx]))
        count = int(normalize_digits(parts[idx + 1]))
    except (ValueError, IndexError):
        await safe_edit(event, "❌ Invalid numbers.")
        return
    if count > 100:
        await safe_edit(event, "❌ Max 100.")
        return
    await cleanup(event)
    await schedule_main_only(chat_id, make_text_builder(text), sec, count, reply_to=reply_to_id)


async def handle_m_zgif(event):
    if not await is_main(event):
        return
    if not os.path.exists(GIF_FILE):
        await safe_edit(event, "❌ No gif saved.")
        return
    raw = event.pattern_match.group(1).strip()
    parts = [p.strip() for p in raw.split("|")]
    chat_id = event.chat_id
    reply_to_id = None
    idx = 0
    if parts and (parts[0].startswith("http") or parts[0].startswith("t.me")):
        ent, mid = await resolve_link(main_client, parts[0])
        if ent is None:
            await safe_edit(event, "❌ Invalid link.")
            return
        chat_id, reply_to_id = ent.id, mid
        idx = 1
    else:
        if event.reply_to_msg_id:
            reply_to_id = event.reply_to_msg_id
        else:
            await safe_edit(event, "❌ Reply or give a link.")
            return
    try:
        sec = float(normalize_digits(parts[idx]))
        count = int(normalize_digits(parts[idx + 1]))
    except (ValueError, IndexError):
        await safe_edit(event, "❌ Invalid numbers.")
        return
    if count > 100:
        await safe_edit(event, "❌ Max 100.")
        return
    await cleanup(event)
    await schedule_main_only(chat_id, None, sec, count, reply_to=reply_to_id, file_path=GIF_FILE)


async def handle_m_list_teks(event):
    if not await is_main(event):
        return
    await safe_edit(event, "⏳ Querying...")
    txt = await list_scheduled_any([main_client], event.chat_id)
    await safe_edit(event, f"**Main scheduled:**\n{txt}", parse_mode="md")


async def handle_m_list_gif(event):
    await handle_m_list_teks(event)


async def handle_m_cancel_teks(event):
    if not await is_main(event):
        return
    n = await cancel_scheduled_any([main_client], event.chat_id)
    await safe_edit(event, f"✅ Cancelled {n}")


async def handle_m_cancel_gif(event):
    await handle_m_cancel_teks(event)


async def handle_m_list_zs(event):
    if not await is_main(event):
        return
    await safe_edit(event, "⏳ Querying subs...")
    txt = await list_scheduled_any(sub_clients, event.chat_id)
    await safe_edit(event, f"**Subs scheduled:**\n{txt}", parse_mode="md")


async def handle_m_cancel_zs(event):
    if not await is_main(event):
        return
    n = await cancel_scheduled_any(sub_clients, event.chat_id)
    await safe_edit(event, f"✅ Cancelled {n}")


async def handle_m_z(event):
    if not await is_main(event):
        return
    raw = event.pattern_match.group(1).strip()
    m = re.match(r'^(\d+(?:\.\d+)?)\s+([\s\S]+)$', raw)
    if not m:
        await safe_edit(event, "❌ Format: `/م ز <min> <text>`", parse_mode="md")
        return
    minutes = float(m.group(1))
    text = m.group(2).strip()
    chat_id = event.chat_id
    await cleanup(event)
    await run_live([main_client], chat_id, make_plain_builder(text), minutes * 60)


SKIP_DELETE = [
    "/شروع", "/ریپ", "/گیف", "/تکس", "/م ",
    "/ادمین", "/حذف ادمین", "/لیست ادمین",
    "/تنظیم گیف", "/حذف گیف", "/تنظیم اسم", "/بیو",
    "/تنظیم پروفایل", "/یوزرنیم", "/جوین", "/لف",
]


async def auto_delete(event):
    if not event.out:
        return
    raw = event.raw_text or ""
    for skip in SKIP_DELETE:
        if raw.startswith(skip):
            return
    await cleanup(event, delay=3)


async def main():
    global main_client, MAIN_USER_ID
    load_state()
    load_admins()
    STATE["cancel_event"] = asyncio.Event()

    main_client = TelegramClient("main", MAIN["api_id"], MAIN["api_hash"])
    for i, s in enumerate(SUBS, start=1):
        sub_clients.append(TelegramClient(f"sub{i}", s["api_id"], s["api_hash"]))

    handlers = [
        (handle_shoroo,          r"^/شروع\s+([\s\S]+)$"),
        (handle_rip,             r"^/ریپ\s+([\s\S]+)$"),
        (handle_gif,             r"^/گیف(?:\s+(.+))?$"),
        (handle_teks,            r"^/تکس\s+([\s\S]+)$"),
        (handle_stop,            r"^/توقف$"),
        (handle_status,          r"^/وضعیت$"),
        (handle_add_mention,     r"^/افزودن$"),
        (handle_remove_mention,  r"^/حذف$"),
        (handle_id,              r"^/آیدی$"),
        (handle_stats,           r"^/آمار$"),
        (handle_m_shoroo,        r"^/م شروع\s+([\s\S]+)$"),
        (handle_m_rip,           r"^/م ریپ\s+([\s\S]+)$"),
        (handle_m_gif,           r"^/م گیف(?:\s+(.+))?$"),
        (handle_m_teks,          r"^/م تکس\s+([\s\S]+)$"),
        (handle_m_z,             r"^/م ز\s+([\s\S]+)$"),
        (handle_m_zs,            r"^/م زس\s+([\s\S]+)$"),
        (handle_m_zteks,         r"^/م زتکس\s+([\s\S]+)$"),
        (handle_m_zgif,          r"^/م زگیف\s+([\s\S]+)$"),
        (handle_m_list_teks,     r"^/م لیست تکس$"),
        (handle_m_list_gif,      r"^/م لیست گیف$"),
        (handle_m_list_zs,       r"^/م لیست زس$"),
        (handle_m_cancel_teks,   r"^/م لغو تکس$"),
        (handle_m_cancel_gif,    r"^/م لغو گیف$"),
        (handle_m_cancel_zs,     r"^/م لغو زس$"),
        (handle_time,            r"^/تایم\s+([\d.]+)$"),
        (handle_parallel,        r"^/همزمان$"),
        (handle_sequential,      r"^/نوبتی$"),
        (handle_text_delay,      r"^/تایم تکس\s+([\d.]+)$"),
        (handle_gif_delay,       r"^/تایم گیف\s+([\d.]+)$"),
        (handle_profile_delay,   r"^/فاصله پروفایل\s+([\d.]+)$"),
        (handle_set_gif,         r"^/تنظیم گیف$"),
        (handle_del_gif,         r"^/حذف گیف$"),
        (handle_name,            r"^/تنظیم اسم\s+([\s\S]+)$"),
        (handle_bio,             r"^/بیو\s+([\s\S]+)$"),
        (handle_photo,           r"^/تنظیم پروفایل$"),
        (handle_username,        r"^/یوزرنیم\s+(\w+)$"),
        (handle_join,            r"^/جوین(?:\s+(\S+))?$"),
        (handle_leave,           r"^/لف$"),
        (handle_add_admin,       r"^/ادمین$"),
        (handle_del_admin,       r"^/حذف ادمین$"),
        (handle_list_admins,     r"^/لیست ادمین$"),
        (auto_delete,            r"^/"),
    ]
    for fn, pat in handlers:
        main_client.add_event_handler(fn, events.NewMessage(pattern=pat))

    print("\n🔐 Logging in main...")
    await main_client.start(phone=MAIN["phone"])
    me = await main_client.get_me()
    MAIN_USER_ID = me.id
    print(f"👑 MAIN_USER_ID = {MAIN_USER_ID}")

    for i, (s, c) in enumerate(zip(SUBS, sub_clients), start=1):
        print(f"🔐 Logging in sub{i}...")
        await c.start(phone=s["phone"])

    print(f"\n✅ Ready. subs={len(sub_clients)} admins={len(authorized_admins)} mode={STATE['mode']}")
    await main_client.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())