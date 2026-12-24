#!/usr/bin/env python3
"""Fetch new posts from Reza's AI Telegram channels for the twice-daily digest.

Run (cron script or manual):
    ~/.hermes/hermes-agent/venv/bin/python ~/.hermes/scripts/tg-channels-fetch.py

Reads all channels in CHANNELS with the saved user session, keeps a per-channel
seen-message-id watermark in tg-channels-seen.json, writes the full text to
tg-channels-latest.md and prints a compact digest to stdout (injected into the
cron agent prompt). Prints NO_NEW_TG when nothing is new.
"""
import asyncio
import json
import os
import sys
from datetime import datetime, timedelta, timezone

from telethon import TelegramClient
from telethon.tl import types

HERE = os.path.dirname(os.path.abspath(__file__))
SESSION = os.path.join(HERE, "tg-agent-user.session")
SEEN_FILE = os.path.join(HERE, "tg-channels-seen.json")
LATEST_MD = os.path.join(HERE, "tg-channels-latest.md")
LATEST_JSON = os.path.join(HERE, "tg-channels-latest.json")
API_ID = 2040
API_HASH = "b18441a1ff607e10a989891a5462e627"
TEHRAN = timezone(timedelta(hours=3, minutes=30))
MAX_PER_CHANNEL = 60
MAX_TEXT_STDOUT = 700   # per post, stdout digest
FIRST_RUN_HOURS = 24    # on a channel with no watermark, start from this window

# @LynsocialGlobal_bot intentionally excluded: it is a shop bot posting 50+ stock/price promos a day.
CHANNELS = [
    "algoticlab", "Mohammad_zammani", "reza_jafari_ai",
    "LLMEngineers", "MatinSenPaii", "TechTube", "HomeAI", "jadivarlog",
    "Ai_NewsTv", "Ai_Tv", "AI_DeepMind", "eventai", "Shirazi_AI_Search",
    "AIgazette", "ai_python", "pytens", "dumannewsletter",
]


def connect():
    """Return a connected TelegramClient, trying the proxy chain then direct."""
    async def _try():
        for p in (10810, 10808, None):
            try:
                c = TelegramClient(SESSION, API_ID, API_HASH,
                                   proxy=("socks5", "127.0.0.1", p, True) if p else None)
                await c.connect()
                if await c.is_user_authorized():
                    return c
                await c.disconnect()
                raise RuntimeError("session not authorized — run tg-login.py first")
            except RuntimeError:
                raise
            except Exception as e:  # noqa: BLE001
                print(f"# connect via {p} failed: {e}", file=sys.stderr)
        raise RuntimeError("cannot connect to Telegram")
    return _try()


def media_kind(m):
    if m.video:
        if isinstance(m.video, types.DocumentAttributeVideo) and m.video.round_message:
            return "reel"
        return "video"
    if m.photo:
        return "photo"
    if m.voice or m.audio:
        return "voice"
    if m.document:
        return "document"
    if m.poll:
        return "poll"
    if m.geo:
        return "location"
    return "text"


async def main():
    seen = {}
    if os.path.exists(SEEN_FILE):
        try:
            seen = json.load(open(SEEN_FILE))
        except Exception:  # noqa: BLE001
            seen = {}
    client = await connect()

    cutoff = datetime.now(timezone.utc) - timedelta(hours=FIRST_RUN_HOURS)
    out_stdout = []
    out_md = [f"# Telegram AI channels — {datetime.now(TEHRAN):%Y-%m-%d %H:%M} (Tehran)", ""]
    out_json = {}
    linkonly = []
    missing = []
    total = 0
    new_seen = dict(seen)

    for name in CHANNELS:
        key = name.lower()
        try:
            ent = await client.get_entity(name)
        except Exception as e:  # noqa: BLE001
            missing.append(f"{name} ({type(e).__name__}: {e})")
            continue
        title = getattr(ent, "title", None) or getattr(ent, "first_name", name)
        last_id = int(seen.get(key, 0) or 0)
        kwargs = dict(limit=MAX_PER_CHANNEL, reverse=True)
        if last_id:
            kwargs["min_id"] = last_id
        else:
            kwargs["offset_date"] = cutoff
        try:
            msgs = [m async for m in client.iter_messages(ent, **kwargs)]
        except Exception as e:  # noqa: BLE001
            missing.append(f"{name} (iter failed: {type(e).__name__}: {e})")
            continue
        items = []
        for m in msgs:
            if m.action:  # service messages (join, pin, ...)
                continue
            txt = (m.text or "").strip()
            kind = media_kind(m)
            if not txt and kind == "text":
                continue
            if not txt and kind in ("video", "reel", "voice", "audio"):
                # reels/videos/audio without text: NOT summarized — direct link only
                linkonly.append(f"@{name} [{m.id}] {m.date.astimezone(TEHRAN):%Y-%m-%d %H:%M} | {kind} | views {getattr(m,'views',None)} | https://t.me/{name}/{m.id}")
                continue
            items.append({
                "id": m.id,
                "date": m.date.astimezone(TEHRAN).strftime("%Y-%m-%d %H:%M"),
                "kind": kind,
                "views": getattr(m, "views", None),
                "text": txt,
                "link": f"https://t.me/{name}/{m.id}",
            })
        if msgs:
            new_seen[key] = max(new_seen.get(key, 0), max(m.id for m in msgs))
        if not items:
            continue
        total += len(items)
        out_json[name] = items
        out_md.append(f"## {title} (@{name}) — {len(items)} new")
        out_stdout.append(f"=== @{name} ({title}) — {len(items)} new ===")
        for it in items:
            head = f"[{it['id']}] {it['date']} | {it['kind']}"
            if it["views"] is not None:
                head += f" | views {it['views']}"
            head += f" | {it['link']}"
            out_stdout.append(head)
            body = it["text"] if it["text"] else "(no caption)"
            out_md.append(f"### {head}\n\n{body}\n")
            if len(body) > MAX_TEXT_STDOUT:
                body = body[:MAX_TEXT_STDOUT] + f" …[+{len(it['text'])-MAX_TEXT_STDOUT} chars, full text in tg-channels-latest.md]"
            out_stdout.append(body)
            out_stdout.append("")

    await client.disconnect()

    # persist new watermarks + full text even if empty (missing list is reported)
    json.dump(new_seen, open(SEEN_FILE, "w"), indent=1)
    open(os.path.join(HERE, "tg-channels-linkonly.txt"), "w").write("\n".join(linkonly))
    open(LATEST_MD, "w").write("\n".join(out_md) + ("\n\n## Link-only media (video/audio without text — NOT summarized)\n" + "\n".join(linkonly) if linkonly else ""))
    json.dump(out_json, open(LATEST_JSON, "w"), ensure_ascii=False, indent=1)

    if missing:
        out_stdout.insert(0, "UNRESOLVED: " + "; ".join(missing))
    if total == 0:
        print("NO_NEW_TG")
        if missing:
            print("UNRESOLVED: " + "; ".join(missing))
        return
    print(f"TOTAL_NEW {total} posts across {len(out_json)} channels "
          f"(full text: {LATEST_MD})")
    if linkonly:
        print(f"LINK_ONLY_MEDIA {len(linkonly)} video/audio posts without text — not summarized, "
              f"links in {os.path.join(HERE, 'tg-channels-linkonly.txt')}; if Reza asks, give him the direct t.me link.")
    print("\n".join(out_stdout))


if __name__ == "__main__":
    asyncio.run(main())
