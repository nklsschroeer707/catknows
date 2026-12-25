"""Post due rows from posts.csv to Skool, using your local catknows. No AI needed.

How it works:
  1. Reads posts.csv (one row = one post).
  2. A row is "due" when its time ("when") has passed and "status" is empty.
  3. For each due row it asks catknows for a draft, then confirms it (confirm=true).
  4. It writes status=posted and the post link back into posts.csv,
     so the next run never posts the same row twice.

Run it by hand:   python post_due.py
Run it on a timer: see the cron line in README.md next to this file.
"""
import asyncio
import csv
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from mcp import Client, StdioServerParameters

# Change this to the catknows command from your Claude Desktop config
# (the absolute path inside your venv). Windows: ...\.venv\Scripts\skool-mcp-server.exe
CATKNOWS = os.environ.get("CATKNOWS_COMMAND", "/absolute/path/to/.venv/bin/skool-mcp-server")
CSV_FILE = Path(__file__).with_name("posts.csv")


def is_due(row):
    """True when the row has no status yet and its time is now or earlier."""
    if row["status"].strip():
        return False
    when = datetime.fromisoformat(row["when"])  # e.g. 2026-12-24 09:00 (your local time)
    if when.tzinfo is None:
        when = when.astimezone()  # no timezone written = this computer's timezone
    return when <= datetime.now(timezone.utc)


async def ask(catknows, args):
    """Call catknows' create_post and read its JSON answer."""
    answer = await catknows.call_tool("create_post", args)
    return json.loads(answer.content[0].text)


async def post_row(catknows, row):
    """Draft first, then the same call with confirm=true. Returns the post link."""
    args = {"community_slug": row["community"], "title": row["title"],
            "content": row["body"], "labels": row["category"]}
    draft = await ask(catknows, args)
    print("Draft:", draft.get("status"), draft.get("would_post", {}).get("will_try_to_tag", ""))
    result = await ask(catknows, {**args, "confirm": True})
    if result.get("status") != "posted":
        raise RuntimeError(f"Not posted: {result}")
    print("Tagged:", result.get("tagged", "nobody"), "| not tagged:", result.get("not_tagged", "-"))
    return result["post"].get("url", "")


async def main():
    with CSV_FILE.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    due = [r for r in rows if is_due(r)]
    print(f"{len(due)} post(s) due")
    if not due:
        return
    # Writes must be switched on for catknows; we pass your environment along.
    server = StdioServerParameters(command=CATKNOWS, env={**os.environ, "CATKNOWS_ALLOW_WRITE": "1"})
    async with Client(server) as catknows:
        for i, row in enumerate(due):
            if i:
                await asyncio.sleep(60)  # one post a minute, like a human
            try:
                row["link"] = await post_row(catknows, row)
                row["status"] = "posted"
                print("Posted:", row["title"], row["link"])
            except Exception as error:
                row["status"] = "error"  # fix the row, clear status, it runs again
                print("Failed:", row["title"], error)
    with CSV_FILE.open("w", newline="", encoding="utf-8") as f:  # save the new status
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


asyncio.run(main())
