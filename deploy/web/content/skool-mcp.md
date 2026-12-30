---
slug: skool-mcp
title: "Skool MCP: does Skool have one? Setup, tools, price"
description: "What a Skool MCP is, whether Skool has one, and how to connect Skool to Claude or ChatGPT. Open source, free to self-host, 25 free requests hosted."
h1: "Skool MCP: connect your Skool community to your AI"
label: Skool MCP
updated: 2026-12-30
schema: article
faq:
  - q: "Does Skool have an MCP server?"
    a: "Yes, a search. It finds public groups, posts, lessons and people, only reads, and can't see your members or DMs. To run your own community, use catknows, the unofficial Skool MCP. It works through your own Skool login."
  - q: "Is there a Skool MCP for Claude?"
    a: "Yes. Add https://mcp.catknows.app/mcp as a custom connector in Claude, or install catknows on your computer with pip install skool-mcp-server and register it in Claude Desktop or Claude Code."
  - q: "Can I use a Skool MCP with ChatGPT?"
    a: "Yes, if your plan lets you add a custom MCP server. Go to chatgpt.com/plugins, click the plus button, pick Add custom MCP server and paste https://mcp.catknows.app/mcp. As of December 2026, OpenAI lists this for Business and Enterprise/Edu, in the browser only."
  - q: "Is there a free Skool MCP?"
    a: "catknows is free when you run it on your own computer, and that part stays free forever. The hosted version on my server gives every Skool account 25 free requests a month, and unlimited costs $7 a month or $77 a year."
  - q: "Where is the Skool MCP on GitHub?"
    a: "The code is at github.com/nklsschroeer707/catknows under the MIT licence. The hosted service runs the same code."
  - q: "Is Skool a CRM?"
    a: "Skool keeps your members, their join answers and who pays, spread over several pages. With a Skool MCP your AI reads all of it at once, so you can sort members, spot who went quiet and draft check-ins like you would in a CRM."
  - q: "Can you DM people on Skool with AI?"
    a: "Yes, with catknows your AI can draft a DM, ask you, and then send it. Every write starts as a draft with the exact text."
  - q: "Is catknows affiliated with Skool?"
    a: "No. catknows is independent and unofficial, not affiliated with Skool. It only sees what your own Skool login sees."
---

catknows is the unofficial Skool MCP. I built it so your AI can help you run your community. If you want one that works on your own community, use this one. You connect your own Skool login once, then ask Claude, ChatGPT or any AI that speaks MCP about your members, posts, comments and DMs. Free on your own computer. On my server in Germany you get 25 free requests a month, and unlimited is $7 a month. <!-- Quelle: deploy/web/faq.html (origin/hosted-mcp c007683), gelesen 20.12.2026; Antwort Titelfrage nach Gegenprüfung Punkt 8 -->

Some paid Skool tools charge $99 a month or more. <!-- Quelle: raw/catknows-seo/2026-12-20/j-konkurrenz-komplett-funktionsluecken.md, Zeile Nr. 4 ($99 Standard, $299 Premium), 20.12.2026; bewusst ohne Gleichsetzung der Daten (Gegenprüfung Punkt 2) --> Hosted catknows starts free and is $7 a month for unlimited. Self-hosted is free.

## What is a Skool MCP?

MCP stands for Model Context Protocol. It's an open standard that lets AI apps use outside tools ([modelcontextprotocol.io](https://modelcontextprotocol.io)). An MCP server is the part that offers those tools. A Skool MCP server offers tools for Skool: list your members, read posts and comments, read your DMs, check your Discovery rank.

You never call a tool yourself. You ask in normal words, like "Who joined this month but never posted?", and your AI picks the tools it needs. catknows asks Skool with your login, and the answer lands in your chat.

Skool shows members, posts and DMs on separate pages. Your AI can look at all three at once.

## Does Skool have an MCP server?

Yes, but it's a search. Skool's own one at catalog.skool.com finds public groups, posts, lessons, people and help articles. It sees only what anyone sees without logging in, so it can't read your members or your DMs, and it can't post anything. <!-- Quelle: catalog.skool.com, Startseite + tools/list (8 Werkzeuge, nur lesen), gelesen 30.12.2026 -->

To run your own community, use catknows, the unofficial Skool MCP. It works with your own members, posts, comments and DMs. It is independent and unofficial, not affiliated with Skool. It talks to the same private endpoints skool.com's own website uses, through your own logged-in session. So it sees what you see when you log in to Skool, and nothing more.

### What Skool gives you and what catknows adds

| What your AI can do | Skool's own MCP | catknows |
|---|---|---|
| Find communities, with prices and ratings | ✓ | ✓ |
| Search posts and lessons in all public communities | ✓ | ✓ |
| Search Skool's help articles | ✓ | ✓ |
| Read the communities you're in, private ones too | ✗ | ✓ |
| See who joined, who pays, who went quiet | ✗ | ✓ |
| Read and answer your DMs | ✗ | ✓ |
| Write posts, comments, courses and events | ✗ | ✓ |
| Let people in who ask to join | ✗ | ✓ |
| Work without a Skool login | ✓ | ✗ |

<!-- Quelle: catalog.skool.com, Startseite + tools/list, gelesen 30.12.2026; catknows: docs/TOOLS.md (76 Werkzeuge) -->
Before catknows writes anything, it gives your AI a draft and tells it to wait for your yes. The server refuses to send before that draft exists. Members, payments and join requests need the right role in that community, like on Skool itself.

You can check everything yourself:

- The code is open source under the MIT licence, on [GitHub](https://github.com/nklsschroeer707/catknows). The hosted service runs the code you can read.
- It's on PyPI as `skool-mcp-server` (and `catknows`), version 0.3.0. <!-- Quelle: plan-skool-mcp-nummer-1-2026-12-20.md, Protokoll A1-Rest + A4, 20.12.2026 -->
- It's listed in the MCP Registry at registry.modelcontextprotocol.io as `io.github.nklsschroeer707/catknows`. <!-- Quelle: plan-skool-mcp-nummer-1-2026-12-20.md, Protokoll A4, 20.12.2026 -->

## Is there a Skool API behind it?

Only a private one: Skool's website runs on an undocumented API, and catknows uses it through your login, so you don't need an API key. What exists from Skool itself, and how to get its Zapier key, is on my [Skool API page](/skool-api). <!-- Quelle: skool-re-funktionskarte-community-settings-2026-11-12.md, Abschnitt 1.9 Plugin 6, 12.11.2026 -->

## What can you ask a Skool MCP?

Anything your Skool login can see. Start with this one:

```text
Which Skool communities am I in?
```

If you get a list with your roles and member counts, it works. Then ask what a dashboard can't answer:

- Who joined this month but never posted?
- Who pays me but has gone quiet since last month?
- Read the last 50 posts. What do my members actually struggle with?
- Which questions were asked twice and never answered?
- Summarize my unread DMs and draft replies to the urgent ones.
- Which communities rank above mine on Discovery, and what do they charge?
- Write my monthly report: growth, top posts, who needs a check-in.

### Is Skool a CRM?

Not really. Skool keeps your members, their join answers and who pays, spread over several pages. With a Skool MCP your AI reads all of it at once, so you can sort members, spot who went quiet and draft check-ins like you would in a CRM.

### Can you DM people on Skool?

Yes, and your AI can help. With writing on, catknows lets your AI draft a DM, ask you, and then send it. Every write starts as a draft with the exact text.

## How to set up a Skool MCP

There are two ways. Same code, it just runs in a different place.

| | On my server (hosted) | On your computer (self-hosted) |
|---|---|---|
| Price | 25 free requests a month, unlimited for $7 a month or $77 a year | Free forever |
| You install | Nothing | Python 3.10 or newer, in a terminal |
| Your phone | Works in the Claude app after setup on a computer | Your computer must be on |
| Writing (posts, DMs, courses) | On, every write is draft first | Off until you switch it on |
| Export to an Obsidian vault | No | Yes |

Step by step for each app:

- [Skool MCP for Claude](/skool-mcp/claude): the Claude app, Claude Desktop and Claude Code
- [Skool MCP for ChatGPT](/skool-mcp/chatgpt): which plans can add it, and the clicks
- [Skool MCP for Cursor](/skool-mcp/cursor): one entry in mcp.json
- [Skool MCP for OpenClaw](/skool-mcp/openclaw): one command, then a probe
- [Free Skool MCP](/skool-mcp/free-open-source): install catknows on your own computer

### Hosted: no install

1. Create an account on [https://catknows.app](/) and confirm your email.
2. Click Connect Skool. Skool's normal login page opens, streamed from my server. Log in like always, with email and password or Google or Apple.
3. Add this address to your AI:

```text
https://mcp.catknows.app/mcp
```

In Claude: open [claude.ai/customize/connectors](https://claude.ai/customize/connectors), click "+ Add", then "Add custom connector". Paste the address, click "Continue", then "Add" and Connect, and log in with your catknows account. <!-- wie skool-mcp/claude.md, Way 1, dort mit Quellen -->

In ChatGPT: go to [chatgpt.com/plugins](https://chatgpt.com/plugins), click the plus button and pick "Add custom MCP server". Name it catknows, paste the address and log in with your catknows account. You don't need Developer Mode for this. As of December 2026, OpenAI lists custom MCP servers for Business and Enterprise/Edu, in the browser only. If you don't see the button, your plan can't do it. <!-- Quelle: help.openai.com/en/articles/12584461 + developers.openai.com/api/docs/guides/developer-mode, gelesen 20.12.2026 (Gegenprüfung B5 Punkt 3 und 9) -->

Do it once on a computer. After that, catknows is also there in the Claude phone app. Other AI apps that speak MCP can use the same address. <!-- Gegenprüfung Punkt 12: Gemini/Meta AI ohne Beleg für echten Gebrauch, darum nicht genannt -->

Every Skool account gets 25 free requests a month on hosted, no community membership needed. For unlimited, you pay with Premium in [catknows](https://www.skool.com/cat-knows-1423/about), my Skool community. Use the same Skool account you connected to catknows. Skool takes the payment, so I never see your card.

### Self-hosted: free, with pip

You need Python 3.10 or newer. <!-- Quelle: werkzeuge/catknows README.md Quick start (origin/main e7c761c), 20.12.2026 --> Works on macOS, Linux and Windows. On macOS or Linux:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install skool-mcp-server
playwright install chromium          # on Linux: playwright install --with-deps chromium
```

On Windows (PowerShell):

```powershell
py -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install skool-mcp-server
playwright install chromium
```

Then tell your AI where the server is. In Claude Code:

```bash
claude mcp add catknows -- /absolute/path/to/.venv/bin/skool-mcp-server
```

In Claude Desktop (Settings, Developer, Edit Config), Cursor or any other MCP app, register it as a stdio server and point it at the command inside your venv:

```json
"catknows": {
  "command": "/absolute/path/to/.venv/bin/skool-mcp-server"
}
```

On Windows the command is `.venv\Scripts\skool-mcp-server.exe`. Use the absolute path, because your AI app doesn't activate the venv for you.

The first time your AI uses catknows, a browser window opens once for the Skool login. After that the session is reused. On a machine without a screen, set `CATKNOWS_COOKIE` to your Cookie header instead.

Want your AI to write too? Add one line to the config:

```json
"catknows": {
  "command": "/absolute/path/to/.venv/bin/skool-mcp-server",
  "env": { "CATKNOWS_ALLOW_WRITE": "1" }
}
```

Updating is `pip install -U skool-mcp-server`, or just tell your AI "update catknows". Reconnect your AI app once afterwards.

## Which tools does the Skool MCP have?

Run it yourself and catknows has 76 tools. Out of the box only the 36 reading tools are on. The 40 writing tools show up when you switch writing on, and until then your AI can't even see them. <!-- Quelle: werkzeuge/catknows catknows/mcp_server.py (main 658fb0b, 0.3.0: 15 seltene Werkzeuge zu 4, get_community_report statt get_growth + get_admin_metrics), list_tools gezählt 22.12.2026: 35 ohne, 75 mit Schreib-Schalter -->

| Area | Read (always on) | Write (with the switch) |
|---|---|---|
| Members | [`list_members`](/tools/list-members), [`search_members`](/tools/search-members), `get_member_profile`, [`get_member_course_progress`](/tools/get-member-course-progress), [`get_member_invoices`](/tools/get-member-invoices), [`list_join_requests`](/tools/list-join-requests), `get_join_questions`, `get_follows` | [`review_join_request`](/tools/review-join-request), `set_join_questions`, `set_member_tier`, `remove_members` |
| Posts and comments | [`list_posts`](/tools/list-posts), `get_post`, [`get_post_comments`](/tools/get-post-comments), `get_post_likes`, `search_community`, `get_file_download_url`, [`get_video_transcript`](/tools/get-video-transcript) | [`create_post`](/tools/create-post), `edit_post`, `delete_post`, `create_comment`, `edit_comment`, `delete_comment`, `vote_post`, `pin_post`, `pin_comment`, `set_post_comments`, `follow_post` |
| DMs and chat | [`list_chat_channels`](/tools/list-chat-channels), [`read_dms`](/tools/read-dms) | [`send_dm`](/tools/send-dm), [`start_dm`](/tools/start-dm), `mark_read` (chats and notifications) |
| Classroom | [`get_classroom`](/tools/get-classroom), [`get_course_tree`](/tools/get-course-tree) | `create_course`, `create_course_item`, `update_course_item`, `duplicate_course_item`, `move_course_item`, `delete_course_item`, `publish_course`, `set_course_drip`, `move_course_to_folder`, `create_course_share_key`, `import_course` |
| Calendar | [`get_calendar`](/tools/get-calendar) | [`create_calendar_event`](/tools/create-calendar-event), `update_calendar_event`, `delete_calendar_event` |
| Community setup | `get_community_about`, `get_community_rules`, `get_community_levels`, `get_sidebar_links` | `update_about_description`, `set_community_images`, `edit_about_media`, `edit_category`, `edit_sidebar_link`, `set_tier_benefits` |
| Numbers and Discovery | [`get_community_report`](/tools/get-community-report), [`get_leaderboard`](/tools/get-leaderboard), [`get_discovery`](/tools/get-discovery), `get_discovery_rank`, `get_revenue_leaderboard` | |
| Notifications | `get_notifications`, `get_notification_settings` | `set_notification_setting` |
| You and catknows | `login_to_skool` (self-hosted), `list_my_communities`, `update_catknows` (self-hosted), [`pull_to_vault`](/tools/pull-to-vault) (self-hosted) | `update_my_profile` |

The hosted version has no vault export, because my server isn't allowed to write to your disk, and no login or update tool, because you connect Skool on https://catknows.app and I keep the server up to date. It has two tools of its own instead: one makes it forget your Skool login, one shows the upgrade card. <!-- Quelle: catknows/mcp_server.py (seo-website nach Merge tier-benefits, 20.12.2026): forget_skool_session nur bei sessions.enabled(), pull_to_vault nur ohne; show_upgrade nur hosted (upgrade_app.py, 21.12.2026), login_to_skool + update_catknows seit 22.12.2026 nur ohne sessions.enabled(), Zahl je Version auf /tools aus build-tools.py; früher gemessen hosted list_tools 83 vor set_tier_benefits (l-claude-chatgpt-verzeichnis.md) --> Every tool with what it does, and the count for each version, is on the [tools page](/tools).

### How writing stays safe

With writing on, three guards stay. The writing tools are draft first: the server refuses to send before a draft exists. Your AI app is what asks you, so keep its approval prompt on. If you set up a scheduled post, it goes out without another click. Emailing all members of a community is a separate switch on top.

Test writing in a private community first. These posts and DMs go out as you.

## What does a Skool MCP cost?

| Way | Price |
|---|---|
| On your own computer | $0, forever |
| On my server, free plan | $0 for 25 requests a month |
| On my server, unlimited | $7 a month or $77 a year, paid as Premium in the catknows community |
| VIP in the catknows community | $67 a month, with nothing extra on purpose |

<!-- Quelle: deploy/web/faq.html Abschnitt „What does it cost?“ (origin/hosted-mcp c007683), 20.12.2026 -->

As of December 2026, hosted Skool tools with MCP access cost anywhere from about $15 to $299 a month. <!-- Quelle: raw/catknows-seo/2026-12-20/j-konkurrenz-komplett-funktionsluecken.md Zeilen Nr. 3, 4, 8 ($15 bis $299/Monat), 20.12.2026; Gegenprüfung Punkt 1 --> VIP is for people who want to chip in so everyone else doesn't have to.

Made your catknows account before 18 November 2026, 9am Berlin time? Then hosted is free for you. <!-- Quelle: deploy/web/faq.html Abschnitt „I signed up early“, 20.12.2026 --> If you cancel, hosted keeps working until your paid period ends. After that you are on the free plan with 25 requests a month, and you get one email. <!-- Quelle: catknows/billing.py (State.refused, MAIL_BODY) + quota.py, gelesen 30.12.2026 --> Your account and your Skool connection stay, and nothing gets deleted.

## Is a Skool MCP safe?

Here is what happens with your data on the hosted version:

- You type your Skool password on Skool's own login page, in a browser on my server that is streamed to your screen. It passes through my server and is never stored.
- I keep the login: an encrypted cookie, and the browser profile that stays logged in to Skool so your connection holds.
- Your Skool data isn't stored. It's fetched when you ask, used for the answer, and gone. The server keeps your account email, that Skool login and 30 days of technical usage records. <!-- Quelle: deploy/web/faq.html Abschnitt „What is stored on the server?“, 20.12.2026 -->
- The server is in Nürnberg, Germany, under GDPR, with a signed processing agreement with the hoster. Details are in the [privacy policy](/privacy) and the [processing agreement](/dpa).
- You can disconnect any time, which deletes the cookie and the browser profile. Logging out of all devices on Skool kills every copy of the session anywhere, including mine.

Self-hosted, nothing goes through my server at all.

catknows uses Skool's private endpoints. It reads only what your account can see and pauses between requests. Skool's terms may forbid automated access, and using catknows could put your account at risk. Whether that's ok is your call. The details are in [LEGAL.md](https://github.com/nklsschroeer707/catknows/blob/main/LEGAL.md). More answers are in the [FAQ](/faq).

## Who uses it?

These numbers come from my own server and my own community:

- 89 confirmed accounts on the hosted version, 63 of them with Skool connected, on 19 December 2026. <!-- Quelle: daten/vault/skool-mirror/trends/hosted-catknows.jsonl, Zeile 2026-12-19, Feld stand -->
- 16,147 tool calls on my server in 30 days, from 20 November to 19 December 2026. <!-- Quelle: hosted-catknows.jsonl, Summe tool_aufrufe 20.11. bis 19.12.2026, nachgerechnet 20.12.2026 -->
- By app in the same 30 days: Claude Cowork 5,788, Claude Code 3,594, ChatGPT 2,894, Codex 1,598, plus smaller clients and my own testing. <!-- Quelle: hosted-catknows.jsonl, Summe clients 20.11. bis 19.12.2026 (openai-mcp/1.0.0 = ChatGPT, openai-mcp (Codex) = Codex), nachgerechnet 20.12.2026; Rest 2.273 = PersonalAgent, ClaudeArtifacts, Claude-User, ClaudeAI, inkl. Eigentests (Gegenprüfung Punkt 7) -->
- [The catknows community on Skool](https://www.skool.com/cat-knows-1423/about), where people share what they build with it, had 159 members on 20 December 2026. <!-- Quelle: daten/vault/skool-mirror/trends/catnose-community.jsonl, 2026-12-20 08:01 UTC -->

In the catknows community, the owner of a Skool community with 2,600+ members wrote on 17 August 2026: "Got catknows connected to Claude in a couple of minutes. … The part I appreciate most is that it's draft-first: it shows me the exact post before anything goes live." <!-- Quelle: deploy/web/index.html, Zitatblock Abschnitt proof (öffentlich auf catknows.app, ohne Namen), 20.12.2026 -->

## What a Skool MCP can't do

- It only sees what you see. Communities you never joined show only what Skool shows everyone: the About page and the Discovery listing.
- Video transcripts work for videos hosted on Skool. Videos from YouTube, Loom or Vimeo have no transcript to fetch.
- Answers are cached for up to ten minutes, so a number you just changed can lag a little. Any write clears the cache.
- One call returns at most a few hundred rows. When a list was cut short, the result says so.
- The streamed Skool login works best in a desktop browser, and you add catknows to your AI there too. After that it's also in the Claude phone app.

<!-- Quelle Liste (zehn Minuten, einige hundert Zeilen): deploy/web/faq.html Abschnitt „What it can’t do“, 20.12.2026 -->

## From the blog

On the [blog](/blog) I write up what I build with catknows, with the numbers. Start with [how I rebuilt a $99 a month Skool tool with one prompt](/blog/rebuild-99-skool-tool) or [the update that made the tool list a quarter lighter](/blog/skool-mcp-update-skills).

## About the author

I'm Niklas Schröer. I build catknows on my own and run its Skool community [catknows](https://www.skool.com/cat-knows-1423/about), where I use it every day. If you try it, tell me there what you asked your AI first, I'm curious :) You find me on [GitHub](https://github.com/nklsschroeer707) and on [Skool](https://www.skool.com/@niklas).

[Create my account](/auth/login?register=1)

[Join catknows on Skool](https://www.skool.com/cat-knows-1423/about)
