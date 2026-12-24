---
name: telegram-ai-channels-digest
description: Use when reading or fixing Reza's Telegram AI-channel digest.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [telegram, digest, cron, ai-news, bale]
    related_skills: [telegram-bots, hermes-cron-jobs, x-timeline-digest]
---

# Telegram AI Channels Digest → Bale

## When to Use
Reza asks what's new in his Telegram AI channels, the twice-daily digest is missing or noisy, a channel is added/removed, or the Telegram user session expires.

## How it works
- **Session**: a Telethon *user* session (not a bot) at `~/.hermes/scripts/tg-agent-user.session` (chmod 600), api_id 2040 (Telegram Desktop), read-only usage (`get_entity` + `iter_messages` only — never sends). The login was done once by Reza himself in Terminal via `~/.hermes/scripts/tg-login.py` (phone / code / 2FA typed by him, nothing stored). Uses the Hermes venv (`~/.hermes/hermes-agent/venv/bin/python`, telethon + python-socks installed).
- **Fetch script**: `~/.hermes/scripts/tg-channels-fetch.py`
  - Channels list is `CHANNELS` inside the script. `@LynsocialGlobal_bot` is intentionally excluded — it is a shop bot posting ~50 stock/price promos a day.
  - Per-channel watermark (last seen message id) in `tg-channels-seen.json`; a channel with no watermark starts from the last 24h (`FIRST_RUN_HOURS`).
  - Resolves usernames, skips service messages, records `text/video/reel/photo/voice/document` kind, views, date (Tehran), and `t.me` link. Captions count as text; a media post without caption is kept as `(no caption)` so reels still show up.
  - Writes full text to `tg-channels-latest.md` + JSON to `tg-channels-latest.json`; prints a compact digest (700 chars/post cap, `TOTAL_NEW N posts across M channels`) which the cron prompt injects. Prints `NO_NEW_TG` when nothing new.
  - Connection chain: SOCKS 10810 → SOCKS 10808 → direct. Telethon wants the tuple form `("socks5", "127.0.0.1", port, True)` — a `socks5h://…` string fails with "Proxy of unknown format". Direct currently works fine from this Mac, so the proxy legs are only fallback.
- **Cron job**: `88eb165c8e20` «خلاصه کانال‌های هوش مصنوعی تلگرام», `0 9,21 * * *` Asia/Tehran, deliver `bale`, `--script tg-channels-fetch.py --interpreter ~/.hermes/hermes-agent/venv/bin/python --no-wrap-response`, pinned `--provider custom:avalai-dseekv4.1 --model deepseek-v4.1-flash`. Prompt (Persian, plain text no Markdown) clusters posts across channels by story, names covering channels in parentheses, max 5 sections, links only for top 5, skips ads/promos/memes.
- Channels (17 active): algoticlab, Mohammad_zammani, reza_jafari_ai, LLMEngineers, MatinSenPaii, TechTube, HomeAI, jadivarlog, Ai_NewsTv, Ai_Tv, AI_DeepMind, eventai, Shirazi_AI_Search, AIgazette, ai_python, pytens, dumannewsletter. Note `@HomeAI` and `@AIgazette` are both titled «مجله هوش مصنوعی» — different channels.

## Media rule (standing, also in USER.md)
- Digest covers **text and photo posts** only. A video/reel/voice post **with** a text caption is summarized from the caption text only — never describe the audio/video itself.
- Video/reel/voice/audio posts **without** text are NOT summarized: the script prints `LINK_ONLY_MEDIA N ...` and writes `~/.hermes/scripts/tg-channels-linkonly.txt`; the digest ends with a one-line «🎬 N ویدیو/صدای بدون متن هم بود…». When Reza asks for one, reply with the **direct `t.me` link** so he can open it in the Telegram app on his phone.
- Backfill (first-time, last 50 posts each): `tg-channels-backfill.py [N]` (does not touch the watermark) → `tg-backfill-compact.txt` / `tg-backfill-full.md` / `tg-backfill-linkonly.txt`; `tg-backfill-summarize.py` sends per-channel chunks to AvalAI deepseek and writes `tg-backfill-summaries.md` for the final digest + wiki page `digests/telegram-ai-channels-YYYY-MM-DD.md`.

## Procedure
1. On-demand read (Reza says «چی جدید اومده»): run the fetch script directly with the venv python and summarize yourself — do NOT also `hermes cron run`, that would deliver a duplicate to Bale.
2. Seeing full text of a truncated post: read `~/.hermes/scripts/tg-channels-latest.md`.
3. Reset watermark to re-report: `echo '{}' > ~/.hermes/scripts/tg-channels-seen.json` (next run takes last 24h).
4. Add a channel: append its username to `CHANNELS`, run the script once (it resolves and reports `UNRESOLVED:` names if any fail).
5. Session revoked / `session not authorized`: ask Reza to run `~/.hermes/hermes-agent/venv/bin/python ~/.hermes/scripts/tg-login.py` in Terminal again (it must be him — never ask for phone/code/2FA in chat).
6. Test end-to-end: `hermes cron run 88eb165c8e20` (background, it blocks), then read the newest `~/.hermes/cron/output/88eb165c8e20/*.md` `## Response` and confirm job `last_status: ok`, `last_delivery_error: null`.

## Pitfalls
- **Terminal `^M` instead of Enter** during login: line discipline got mangled; `Ctrl+C`, run `stty sane`, retry — or press `Ctrl+J` instead of Enter.
- **`PhoneNumberInvalidError`**: Telethon needs `+9893…`; `tg-login.py` auto-prefixes `+98` if Reza types bare digits.
- **Prompt create/edit blocked on U+200C**: strip ZWNJ (`replace('\u200c',' ')`) into a scratch file before passing `--prompt`/positional prompt.
- **Bale format**: plain text only, no `**`/`*`/`#`. Keep the strict Digest rules block in the prompt; Reza will notice raw markdown.
- **Don't include bot chats in CHANNELS** — bot DMs (`…_bot`) are chatty promo streams, not news.
- **`tg-channels-linkonly.txt` is per-run** — it is overwritten every fetch; the backfill's 35 caption-less media links live in `tg-backfill-linkonly.txt`.
- Reactivating a revoked session or adding many channels can trip Telegram flood-wait; keep `MAX_PER_CHANNEL` modest (60).
