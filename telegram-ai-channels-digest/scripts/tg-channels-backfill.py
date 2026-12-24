#!/usr/bin/env python3
"""One-off backfill: last N posts of every AI channel.

    ~/.hermes/hermes-agent/venv/bin/python ~/.hermes/scripts/tg-channels-backfill.py [N] [--start K] [--count C]

Writes full text to tg-backfill-full.md and a compact listing (300 chars/post)
to tg-backfill-compact.txt, split into per-channel sections. Caption-less
video/voice/audio posts are collected as link-only entries (LINKONLY lines).
Does NOT touch tg-channels-seen.json.
"""
import asyncio
import json
import os
import sys
from datetime import timedelta, timezone

from telethon import TelegramClient
from telethon.tl import types

HERE = os.path.dirname(os.path.abspath(__file__))
SESSION = os.path.join(HERE, "tg-agent-user.session")
FULL_MD = os.path.join(HERE, "tg-backfill-full.md")
COMPACT = os.path.join(HERE, "tg-backfill-compact.txt")
LINKONLY = os.path.join(HERE, "tg-backfill-linkonly.txt")
API_ID, API_HASH = 2040, "b18441a1ff607e10a989891a5462e627"
TEHRAN = timezone(timedelta(hours=3, minutes=30))
CHANNELS = [
    "algoticlab", "Mohammad_zammani", "reza_jafari_ai", "LLMEngineers",
    "MatinSenPaii", "TechTube", "HomeAI", "jadivarlog", "Ai_NewsTv", "Ai_Tv",
    "AI_DeepMind", "eventai", "Shirazi_AI_Search", "AIgazette", "ai_python",
    "pytens", "dumannewsletter",
]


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
    return "text"


async def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 50
    start = 0
    if "--start" in sys.argv:
        start = int(sys.argv[sys.argv.index("--start") + 1])
    count = len(CHANNELS)
    if "--count" in sys.argv:
        count = int(sys.argv[sys.argv.index("--count") + 1])
    names = CHANNELS[start:start + count]

    client = TelegramClient(SESSION, API_ID, API_HASH)
    await client.connect()
    compact, full, links = [], [], []
    meta = {}
    for name in names:
        ent = await client.get_entity(name)
        msgs = [m async for m in client.iter_messages(ent, limit=n)]
        items, only = [], []
        for m in msgs:
            if m.action:
                continue
            txt = (m.text or "").strip()
            kind = media_kind(m)
            rec = {
                "id": m.id, "date": m.date.astimezone(TEHRAN).strftime("%m-%d %H:%M"),
                "kind": kind, "views": getattr(m, "views", None), "text": txt,
                "link": f"https://t.me/{name}/{m.id}",
            }
            if not txt and kind in ("video", "reel", "voice"):
                only.append(rec)
            elif txt or kind != "text":
                items.append(rec)
        meta[name] = {"title": getattr(ent, "title", name), "posts": len(items), "linkonly": len(only)}
        compact.append(f"\n##### @{name} ({meta[name]['title']}) — {len(items)} text/photo posts, {len(only)} link-only media")
        full.append(f"\n## @{name} ({meta[name]['title']})")
        for r in items:
            head = f"[{r['id']}] {r['date']} | {r['kind']} | {r['link']}"
            compact.append(head)
            compact.append(r["text"][:300] + ("…" if len(r["text"]) > 300 else ""))
            full.append(f"### {head}\n\n{r['text']}\n")
        for r in only:
            links.append(f"@{name} [{r['id']}] {r['date']} {r['kind']} {r['views'] or 0} {r['link']}")
    await client.disconnect()
    open(COMPACT, "w").write("\n".join(compact))
    open(FULL_MD, "w").write("\n".join(full))
    open(LINKONLY, "w").write("\n".join(links))
    json.dump(meta, open(os.path.join(HERE, "tg-backfill-meta.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(meta, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
