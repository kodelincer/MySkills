#!/usr/bin/env python3
"""Summarize the backfill compact listing per channel via AvalAI (deepseek).

Reads tg-backfill-compact.txt, chunks each channel's posts (~13k chars),
calls the AvalAI chat API, merges multi-chunk channels, writes
tg-backfill-summaries.md. Key read from ~/.hermes/.env (never printed).
"""
import concurrent.futures as cf
import json
import os
import re
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
COMPACT = os.path.join(HERE, "tg-backfill-compact.txt")
OUT = os.path.join(HERE, "tg-backfill-summaries.md")
ENV = os.path.expanduser("~/.hermes/.env")
CHUNK = 13000


def key():
    for line in open(ENV):
        if line.startswith("HERMES_CUSTOM_API_AVALAI_IR_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("no AvalAI key")


K = key()
SYS = ("تو یک دستیار خلاصه‌سازی خبرهای هوش مصنوعی هستی. ورودی، فهرست پست‌های یک کانال تلگرام است: "
       "هر پست با یک خط سربرگ [id] تاریخ | نوع | لینک t.me و بعد متن آن. "
       "خروجی: بولت‌های فارسیِ فشرده و بدون هیچ Markdown (نه ** نه # نه `). "
       "هر بولت: یک خط «• خلاصهٔ خبر (اعداد/نام مدل/نسخه را دقیق نگه دار) — <لینک>». "
       "پست‌های هم‌موضوع را در یک بولت ادغام کن. تبلیغ، پرومو، فروش اکانت/دوره تخفیفی، تبریک و میم را حذف کن. "
       "حداکثر ۱۴ بولت. هیچ مقدمه یا توضیح اضافه ننویس.")


def call(messages, retries=3):
    body = json.dumps({"model": "deepseek-v4.1-flash", "temperature": 0.2,
                       "messages": messages}).encode()
    for a in range(retries):
        try:
            req = urllib.request.Request("https://api.avalai.ir/v1/chat/completions", data=body,
                                         headers={"Content-Type": "application/json",
                                                  "Authorization": f"Bearer {K}"})
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.load(r)["choices"][0]["message"]["content"].strip()
        except Exception as e:  # noqa: BLE001
            if a == retries - 1:
                return f"(خطا در خلاصه‌سازی: {e})"
            time.sleep(3 * (a + 1))
    return ""


def chunks(s, n=CHUNK):
    parts, cur = [], ""
    for block in s.split("\n[")[1:]:
        blk = "[" + block
        if len(cur) + len(blk) > n and cur:
            parts.append(cur)
            cur = blk
        else:
            cur += ("\n" + blk if cur else blk)
    if cur:
        parts.append(cur)
    return parts


def main():
    raw = open(COMPACT).read()
    sections = re.split(r"\n##### ", raw)
    jobs = []
    for sec in sections[1:]:
        head, _, body = sec.partition("\n")
        m = re.search(r"@(\S+)", head)
        ch = m.group(1) if m else "?"
        pieces = chunks(body)
        for i, p in enumerate(pieces):
            jobs.append((ch, i, len(pieces), p))

    print(f"{len(jobs)} chunks for {len(sections)-1} channels", flush=True)
    results = {}

    def work(j):
        ch, i, n, p = j
        md = [{"role": "system", "content": SYS},
              {"role": "user", "content": f"کانال @{ch} (بخش {i+1} از {n}):\n\n{p}"}]
        return ch, i, n, call(md)

    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        for ch, i, n, out in ex.map(work, jobs):
            results.setdefault(ch, {})[i] = out
            print(f"done @{ch} chunk {i+1}/{n} ({len(out)} chars)", flush=True)

    lines = ["# Backfill summaries (last 50 posts per channel)", ""]
    for ch, d in results.items():
        parts = [d[i] for i in sorted(d)]
        if len(parts) > 1:
            merged = call([{"role": "system", "content": SYS},
                           {"role": "user", "content": f"این خلاصه‌های چندبخشی از کانال @{ch} را در یک لیست واحد ادغام کن:\n\n" + "\n\n".join(parts)}])
        else:
            merged = parts[0]
        lines += [f"## @{ch}", merged, ""]
    open(OUT, "w").write("\n".join(lines))
    print("WROTE", OUT, len("\n".join(lines)))


if __name__ == "__main__":
    main()
