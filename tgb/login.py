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
    found = False
    async for d in c.iter_dialogs():
        if d.is_channel and CHANNEL_HINT.lower() in (d.name or "").lower():
            found = True
            print("channel:", d.name, "| id:", d.id)
            n = 0
            async for m in c.iter_messages(d.entity, limit=5):
                n += 1
                print("--- recent", m.date.isoformat(), (m.text or "")[:400].replace("\n", " / "))
            pins = await c.get_messages(d.entity, ids=None, limit=5, filter=__import__("telethon").tl.types.InputMessagesFilterPinned())
            for m in pins:
                print("--- pinned", m.date.isoformat(), (m.text or "")[:800].replace("\n", " / "))
    if not found:
        print("signal channel NOT found in dialogs")

asyncio.run({"send": send, "signin": signin, "check": check}[STEP]())
