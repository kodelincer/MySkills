#!/usr/bin/env python3
"""One-time interactive login for the AI-channels readability session.

Run in a normal Terminal:
    ~/.hermes/hermes-agent/venv/bin/python ~/.hermes/scripts/tg-login.py

Asks for phone number (international format, e.g. +9891...), the login code
Telegram sends to the app, and the 2FA password if set. Saves the session to
~/.hermes/scripts/tg-agent-user.session (chmod 600). Afterwards only the
read-only fetch script uses it; no password is stored.
"""
import asyncio
import getpass
import os
import sys

from telethon import TelegramClient

SESSION = os.path.expanduser("~/.hermes/scripts/tg-agent-user.session")
API_ID = 2040
API_HASH = "b18441a1ff607e10a989891a5462e627"


async def main():
    # try the failover router, then v2rayN, then direct
    proxies = [(10810,), (10808,), None]
    client = None
    for p in proxies:
        try:
            c = TelegramClient(SESSION, API_ID, API_HASH,
                               proxy=("socks5", "127.0.0.1", p[0], True) if p else None)
            await c.connect()
            if await c.is_user_authorized():
                me = await c.get_me()
                print(f"already logged in as {me.first_name} (@{me.username})")
                await c.disconnect()
                return
            client = c
            print(f"connected (proxy={p})")
            break
        except Exception as e:  # noqa: BLE001
            print(f"connect via {p} failed: {e}")
    if client is None:
        print("could not connect to Telegram")
        sys.exit(1)

    phone = input("Phone (+98...): ").strip().replace(" ", "").replace("-", "")
    if phone.startswith("00"):
        phone = "+" + phone[2:]
    elif not phone.startswith("+"):
        phone = "+98" + phone.lstrip("0")
    await client.sign_in(phone=phone)
    try:
        await client.sign_in(code=input("Login code: ").strip())
    except Exception as e:  # noqa: BLE001
        if "password" in str(e).lower():
            await client.sign_in(password=getpass.getpass("2FA password: "))
        else:
            raise
    me = await client.get_me()
    print(f"OK logged in as {me.first_name} (@{me.username})")
    await client.disconnect()
    os.chmod(SESSION, 0o600)


if __name__ == "__main__":
    asyncio.run(main())
