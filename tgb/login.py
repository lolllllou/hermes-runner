import asyncio, base64, json, os, sys
from telethon import TelegramClient, errors
from telethon.sessions import StringSession

STEP = sys.argv[1]
API_ID = int(os.environ["TGB_API_ID"].strip())
API_HASH = os.environ["TGB_API_HASH"].strip()
PHONE = os.environ["TGB_PHONE"].strip().replace(" ", "")
PENDING = "tgb/pending.json"
SESSION_OUT = "tgb/session.txt"
CHANNEL_HINT = "ALGOSMART"

async def send():
    c = TelegramClient(StringSession(), API_ID, API_HASH, device_model="TAJNOX listener B", system_version="1.0", app_version="1.0")
    await c.connect()
    r = await c.send_code_request(PHONE)
    json.dump({"s": c.session.save(), "h": r.phone_code_hash}, open(PENDING, "w"))
    print("code sent, type:", type(r.type).__name__)
    await c.disconnect()

async def signin():
    p = json.load(open(PENDING))
    c = TelegramClient(StringSession(p["s"]), API_ID, API_HASH, device_model="TAJNOX listener B", system_version="1.0", app_version="1.0")
    await c.connect()
    code = os.environ["TGB_CODE"].strip().replace(" ", "")
    try:
        await c.sign_in(PHONE, code, phone_code_hash=p["h"])
    except errors.SessionPasswordNeededError:
        await c.sign_in(password=os.environ["TGB_2FA"])
    me = await c.get_me()
    print("signed in as account B, user id ends", str(me.id)[-3:])
    open(SESSION_OUT, "w").write(c.session.save())
    await report(c)
    await c.disconnect()

async def check():
    c = TelegramClient(StringSession(open(SESSION_OUT).read()), API_ID, API_HASH)
    await c.connect()
    assert await c.is_user_authorized(), "session not authorized"
    await report(c)
    await c.disconnect()

async def report(c):
    # public repo logs: print only counts, never channel content
    async for d in c.iter_dialogs():
        if d.is_channel and CHANNEL_HINT.lower() in (d.name or "").lower():
            print("signal channel found, id:", d.id)
            return
    print("signal channel NOT found in dialogs")

async def study():
    import os, json
    from telethon.tl.types import InputMessagesFilterPinned
    c = TelegramClient(StringSession(open(SESSION_OUT).read()), API_ID, API_HASH)
    await c.connect()
    assert await c.is_user_authorized()
    ent = await c.get_entity(int(os.environ.get("TGB_CHANNEL", "-1002570267285")))
    os.makedirs("out/media", exist_ok=True)
    rows, voices, imgs = [], 0, 0
    pinned = {m.id for m in await c.get_messages(ent, limit=50, filter=InputMessagesFilterPinned())}
    async for m in c.iter_messages(ent, limit=int(os.environ.get("TGB_LIMIT", "1500"))):
        kind = "text"
        if m.voice: kind = "voice"
        elif m.audio: kind = "audio"
        elif m.video or m.video_note: kind = "video"
        elif m.photo: kind = "photo"
        elif m.document: kind = "document"
        r = {"id": m.id, "date": m.date.isoformat(), "kind": kind, "text": m.text or "", "pinned": m.id in pinned,
             "reply_to": m.reply_to_msg_id, "edit": m.edit_date.isoformat() if m.edit_date else None,
             "views": m.views, "fwd": bool(m.fwd_from), "grouped": m.grouped_id}
        if kind in ("voice", "audio") and voices < 60 and (m.file.size or 0) < 15_000_000:
            r["file"] = await m.download_media(file=f"out/media/{m.id}"); voices += 1
        elif kind == "photo" and imgs < 80:
            r["file"] = await m.download_media(file=f"out/media/{m.id}"); imgs += 1
        rows.append(r)
    ids = [int(i) for i in os.environ.get("TGB_IDS", "3,7,8,9,425,802").split(",") if i]
    for m in await c.get_messages(ent, ids=ids):
        if m: rows.append({"id": m.id, "date": m.date.isoformat(), "kind": "guide", "text": m.text or "", "pinned": True, "reply_to": None, "edit": None, "views": m.views, "fwd": False, "grouped": None,
                           "file": (await m.download_media(file=f"out/media/g{m.id}")) if (m.voice or m.audio) else None})
    json.dump(rows, open("out/messages.json", "w"), ensure_ascii=False)
    print("study dump: messages", len(rows), "voices", voices, "photos", imgs)
    await c.disconnect()

asyncio.run({"send": send, "signin": signin, "check": check, "study": study}[STEP]())
