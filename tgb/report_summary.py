#!/usr/bin/env python3
"""Build one PLAIN (unencrypted) dry-run report folder for the PRIVATE repo.

usage: report_summary.py STATE_DIR OUT_DIR RUN_ID [AT_ISO]

Writes into OUT_DIR: run.log, decision-log.jsonl, state.json, REPORT_FA.md,
at.txt and (only if it contains no secret value) copytrader.db.
Every text file is scrubbed: values of secret-looking environment variables,
phone numbers, bot/API tokens and long session-like strings are replaced.
Prints only counts (safe for a PUBLIC Actions log).
"""
import datetime as dt
import glob
import json
import os
import re
import shutil
import sqlite3
import sys

TEHRAN = dt.timezone(dt.timedelta(hours=3, minutes=30))
SECRET_ENV = re.compile(r"(TOKEN|KEY|HASH|SECRET|SESSION|PASS|API_ID|ALLOWED_USERS|CHAT_ID|2FA|PHONE)", re.I)
PATTERNS = [
    re.compile(r"\d{8,10}:[A-Za-z0-9_-]{30,}"),                 # telegram bot token
    re.compile(r"AIza[0-9A-Za-z_-]{30,}"),                       # google key
    re.compile(r"gsk_[A-Za-z0-9]{20,}"),                         # groq key
    re.compile(r"(ghp|gho|ghs|ghu)_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"x-access-token:[^@\s\"']+"),
    re.compile(r"(?<![A-Za-z0-9_+/=-])[A-Za-z0-9_+/=-]{200,}"),  # session strings / blobs
    re.compile(r"(?<![\w.])\+?(?:98|0)9\d{9}(?![\w.])"),         # Iranian mobile
    re.compile(r"(?<![\w.])\+\d{10,14}(?![\w.])"),               # intl phone
]


def secret_values():
    vals = set()
    for k, v in os.environ.items():
        if not v or not SECRET_ENV.search(k):
            continue
        for part in [v] + re.split(r"[,\s]+", v):
            part = part.strip()
            if len(part) >= 5:
                vals.add(part)
    return sorted(vals, key=len, reverse=True)


SECRETS = secret_values()


def scrub(text):
    n = 0
    for s in SECRETS:
        if s in text:
            n += text.count(s)
            text = text.replace(s, "***")
    for p in PATTERNS:
        text, k = p.subn("***", text)
        n += k
    return text, n


def tehran(ts):
    try:
        if isinstance(ts, (int, float)):
            d = dt.datetime.fromtimestamp(float(ts), dt.timezone.utc)
        else:
            d = dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.replace(tzinfo=dt.timezone.utc)
        return d.astimezone(TEHRAN).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return str(ts)[:16]


def cell(v, n=90):
    s = "" if v is None else str(v)
    s = s.replace("\n", " ").replace("|", "/").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def num(v, d=6):
    if v is None:
        return "-"
    try:
        return f"{float(v):.{d}g}"
    except Exception:
        return str(v)


def main():
    state, out, run_id = sys.argv[1], sys.argv[2], sys.argv[3]
    at = sys.argv[4] if len(sys.argv) > 4 else dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    os.makedirs(out, exist_ok=True)
    hits = 0

    # text files
    log_txt = ""
    p = os.path.join(state, "run.log")
    if os.path.isfile(p):
        with open(p, "rb") as fh:
            fh.seek(max(os.path.getsize(p) - 3000000, 0))
            log_txt = fh.read().decode("utf-8", "replace")
        log_txt, k = scrub(log_txt); hits += k
        open(os.path.join(out, "run.log"), "w").write(log_txt)
    decisions = []
    for p in glob.glob(os.path.join(state, "*.jsonl")):
        t, k = scrub(open(p, encoding="utf-8", errors="replace").read()); hits += k
        open(os.path.join(out, os.path.basename(p)), "w").write(t)
        if os.path.basename(p) == "decision-log.jsonl":
            for line in t.splitlines():
                try:
                    decisions.append(json.loads(line))
                except Exception:
                    pass

    # database -> state.json (+ raw db only if clean)
    tables = {}
    dbp = os.path.join(state, "copytrader.db")
    if os.path.isfile(dbp):
        tmp = os.path.join(out, ".db.tmp")
        s = sqlite3.connect(dbp); d = sqlite3.connect(tmp); s.backup(d); d.close(); s.close()
        c = sqlite3.connect(tmp)
        for (name,) in c.execute("select name from sqlite_master where type='table'"):
            cur = c.execute(f'select * from "{name}"')
            cols = [x[0] for x in cur.description]
            tables[name] = [dict(zip(cols, r)) for r in cur.fetchall()]
        c.close()
        raw = open(tmp, "rb").read()
        if any(sv.encode() in raw for sv in SECRETS):
            os.remove(tmp); db_note = "omitted (secret value found)"
        else:
            os.replace(tmp, os.path.join(out, "copytrader.db")); db_note = "included"
    else:
        db_note = "missing"
    sj, k = scrub(json.dumps(tables, ensure_ascii=False, indent=1, default=str)); hits += k
    open(os.path.join(out, "state.json"), "w").write(sj)
    tables = json.loads(sj)

    open(os.path.join(out, "at.txt"), "w").write(f"{at}\n{run_id}\n")

    # ---------- Persian summary ----------
    status = {r["client_order_id"]: r["status"] for r in tables.get("simulated_order_status", [])}
    algos = tables.get("simulated_algo_orders", [])
    last_id = max([r.get("message_id") or 0 for r in tables.get("processed_messages", [])] or [0])
    L = []
    L.append("# گزارش کپی‌تریدر — حالت آزمایشی (DRY RUN، بدون سفارش واقعی)\n")
    L.append(f"- زمان گزارش (تهران): **{tehran(at)}**")
    L.append(f"- شمارهٔ اجرا (Run): `{run_id}`")
    L.append(f"- آخرین پیام پردازش‌شدهٔ کانال: **{last_id}**")
    L.append("- همهٔ اعداد شبیه‌سازی‌اند؛ هیچ سفارشی به صرافی نرفته است.\n")

    L.append("## پوزیشن‌های باز")
    pos = [r for r in tables.get("simulated_positions", []) if float(r.get("quantity") or 0) != 0]
    if pos:
        L.append("| نماد | جهت | مقدار | ارزش (USDT) | میانگین ورود | اهرم | حد ضرر | تارگت‌ها |")
        L.append("|---|---|---|---|---|---|---|---|")
        for r in pos:
            mine = [a for a in algos if a.get("symbol") == r.get("symbol") and a.get("position_side") == r.get("position_side")
                    and status.get(a.get("client_order_id")) not in ("CANCELED", "FILLED", "EXPIRED", "REJECTED")]
            sl = ", ".join(num(a["stop_price"]) for a in mine if "STOP" in str(a.get("stop_order_type", "")).upper()) or "-"
            tp = ", ".join(num(a["stop_price"]) for a in mine if "TAKE" in str(a.get("stop_order_type", "")).upper()) or "-"
            L.append(f"| {r['symbol']} | {r['position_side']} | {num(r['quantity'])} | {num(r.get('notional_usdt'))} | "
                     f"{num(r.get('avg_entry_price'))} | {r.get('leverage')}x | {sl} | {tp} |")
    else:
        L.append("پوزیشن بازی وجود ندارد.")
    L.append("")

    L.append("## سفارش‌های در انتظار (لیمیت‌های فعال)")
    pend = [r for r in tables.get("simulated_pending_orders", [])
            if status.get(r.get("client_order_id")) not in ("CANCELED", "FILLED", "EXPIRED", "REJECTED")]
    if pend:
        L.append("| نماد | سمت | جهت | قیمت | ارزش (USDT) | اهرم | حد ضرر | زمان ثبت | شناسه |")
        L.append("|---|---|---|---|---|---|---|---|---|")
        for r in pend:
            L.append(f"| {r['symbol']} | {r['side']} | {r['position_side']} | {num(r['price'])} | {num(r.get('notional_usdt'))} | "
                     f"{r.get('leverage')}x | {num(r.get('stop_loss'))} | {tehran(r.get('created_at'))} | `{r['client_order_id']}` |")
    else:
        L.append("سفارش در انتظاری وجود ندارد.")
    L.append("")

    L.append("## آخرین سیگنال‌ها و تصمیم‌ها (جدیدترین بالا)")
    fa = {"executed": "اجرا شد", "ignored": "نادیده", "rejected": "رد شد", "duplicate": "تکراری", "alert": "هشدار", "failed": "خطا"}
    if decisions:
        L.append("| زمان | پیام | نتیجه | عمل | نماد/جهت | دلیل | متن پیام |")
        L.append("|---|---|---|---|---|---|---|")
        for dd in decisions[-20:][::-1]:
            sig = dd.get("signal") or {}
            st = dd.get("status", "")
            L.append(f"| {tehran(dd.get('ts'))} | {dd.get('message_id')} | {fa.get(st, st)} | {sig.get('action', '')} | "
                     f"{cell(sig.get('symbol') or '')} {cell(sig.get('direction') or '')} | {cell(dd.get('reason'), 70)} | {cell(dd.get('text'), 80)} |")
    else:
        L.append("هنوز تصمیمی ثبت نشده.")
    L.append("")

    L.append("## خطاها و هشدارها (در run.log همین گزارش)")
    L.append("(سطح CRITICAL با رویداد `alert` یعنی پیام هشداری که برای شما به تلگرام فرستاده شد، نه لزوماً خرابی.)")
    recs = []
    for line in log_txt.splitlines():
        if line.startswith("{"):
            try:
                recs.append(json.loads(line))
            except Exception:
                pass
    bad = [r for r in recs if str(r.get("level", "")).upper() in ("WARNING", "ERROR", "CRITICAL")]
    cnt = {}
    for r in bad:
        cnt[r.get("level")] = cnt.get(r.get("level"), 0) + 1
    L.append("تعداد: " + (", ".join(f"{k}: {v}" for k, v in sorted(cnt.items())) or "هیچ خطا یا هشداری نیست ✅"))
    watch = ["poll_failed", "channel_access_lost", "channel_access_restored", "handler_failed", "reconcile_failed",
             "vision_read", "vision_failed", "llm_fallback_failed", "listener_connected"]
    ev = {w: sum(1 for r in recs if r.get("msg") == w) for w in watch}
    L.append("رویدادهای مهم: " + ", ".join(f"{k}={v}" for k, v in ev.items() if v) if any(ev.values()) else "رویداد مهمی نیست.")
    if bad:
        L.append("\n| زمان | سطح | رویداد | جزئیات |")
        L.append("|---|---|---|---|")
        for r in bad[-12:][::-1]:
            extra = {k: v for k, v in r.items() if k not in ("ts", "level", "logger", "msg", "channel_id")}
            L.append(f"| {tehran(r.get('ts'))} | {r.get('level')} | {cell(r.get('msg'), 40)} | {cell(json.dumps(extra, ensure_ascii=False), 110)} |")
    L.append("")
    L.append("## فایل‌های این پوشه")
    L.append("- `run.log`: لاگ کامل ربات (JSON هر خط)")
    L.append("- `decision-log.jsonl`: هر پیام کانال و تصمیم ربات")
    L.append("- `state.json`: کل وضعیت (پوزیشن‌ها، سفارش‌ها، سیگنال‌ها) به‌صورت خوانا")
    L.append(f"- `copytrader.db`: پایگاه‌دادهٔ ربات ({'موجود' if db_note == 'included' else 'حذف شد'})")
    rep, k = scrub("\n".join(L) + "\n"); hits += k
    open(os.path.join(out, "REPORT_FA.md"), "w").write(rep)
    print(f"plain report built: decisions={len(decisions)} positions={len(pos)} pending={len(pend)} warn_err={len(bad)} scrubbed={hits} db={db_note}")


if __name__ == "__main__":
    main()
