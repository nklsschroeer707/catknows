---
slug: blog/rebuild-99-skool-tool
title: "I rebuilt a $99 a month Skool tool with one prompt"
description: "Follow-up DMs, cancel alerts, keyword replies, member tags and planned posts for Skool, done with one AI prompt and catknows instead of $99 a month."
h1: "I rebuilt a $99 a month Skool tool with one prompt"
label: "$99 tool, one prompt"
updated: 2026-12-30
published: 2026-12-15
schema: blogposting
faq:
  - q: "Can AI send follow-up DMs on Skool?"
    a: "Yes, with a Skool MCP server like catknows and a prompt. Your AI finds chats with no answer, drafts a follow-up for each person, asks you, and sends the ones you pick."
  - q: "What does the prompt not do?"
    a: "It doesn't handle failed payments yet, it doesn't send the very first DM to a new member, and it never runs while you sleep. You start it once a day."
  - q: "Where do I get the prompt?"
    a: "It's in the course Keep your money in my Skool community catknows, open for Premium members."
---

## The short version

- Some Skool tools charge $99 a month to send your follow-up DMs. I rebuilt most of that with one prompt and catknows, my open-source Skool MCP server.
- You paste the prompt into Claude or ChatGPT, say "run my desk" once a day, read the list and say yes. The prompt tells your AI to wait for that.
- Safety rules are baked in: 5 messages a day in week one, then 10, only in daytime, minutes apart.
- It can't do failed payments yet, and it never runs on its own.

I first posted this in [catknows](https://www.skool.com/cat-knows-1423/i-rebuilt-a-99-skool-tool-with-one-prompt), my Skool community, on 15 December 2026. It got 21 likes and 26 comments in five days. This is the longer version: what it does, the rules that keep your account safe, and where it falls short.

## The math

$99 a month is $1,188 a year. Hosted catknows is $7 a month, so you keep $1,104 of that. Run catknows on your own computer and you keep all of it, because self-hosted is free forever.

For a wider view: as of December 2026, hosted Skool tools with MCP access cost anywhere from about $15 to $299 a month.

I like paying for software that saves me time. I don't like paying $99 a month for something my AI can already do with the right instructions 😼

## What the desk does

I called the prompt a "community desk". It's built to give you:

- Follow-ups. Your AI finds chats where you asked something and got no answer for 2 days, and writes a new message for each person.
- Members who cancel. You see them on the same day, with a draft for the ones you already talked to.
- Keywords. Someone writes your word under a post and gets your link as a DM or as a reply.
- Tags. New, waiting, cancelling, left, plus your own tags and pipeline stages.
- Planned posts. You write a post today, and it goes out when you run the desk on the day you picked.
- One report a day, numbers first.

![A chat with an AI: the user writes "run my desk", the AI shows a desk report with 3 new members, 1 cancelling, 6 chats with no answer, 2 keyword hits and five drafted rows, the user answers "yes, not 3", and the AI confirms 3 messages and 1 post sent](/media/blog-desk-report.jpg)

*How one day with the desk is meant to look. It's a mock-up with sample data and made-up names, and the $1,188 is the self-hosted case.*

Under the hood it's just catknows tools your AI already has over [MCP](https://modelcontextprotocol.io): [reading your DMs](/tools/read-dms), listing members by status, reading comments, [sending DMs](/tools/send-dm) and creating posts. Every one of them is on the [tools page](/tools).

## A day with the desk

1. Connect catknows first. The [Claude guide](/skool-mcp/claude) or the [ChatGPT guide](/skool-mcp/chatgpt) shows the clicks.
2. Open a new chat and paste the prompt. Change two lines at the top: your community and your time zone.
3. Write "run my desk".
4. Read the report. The very first run only shows drafts and sends nothing, even if you say yes.
5. At the end your AI gives you a text block called "desk memory". Save it in a note. If your AI can write files, it saves the memory itself.
6. Next day: new chat, paste the prompt, paste the memory, "run my desk".
7. Look at the list. "yes" sends all rows. "yes, not 3" keeps row 3 at home.

In Claude you can put the prompt into a Project, then you only paste the memory each day.

## The safety rules

These are inside the prompt, and I asked everyone to leave them in:

- 5 messages a day in the first week, then 10
- only between 08:00 and 22:00 in your time zone
- 1 to 3 minutes between two messages
- 2 follow-ups per person at most, and none after they answer
- a full stop for the day when Skool gives an error

The desk runs when you start it, not while you sleep. You say one sentence a day, and the prompt tells your AI to show you every text before it sends. Your AI app should ask you too, so keep its approval prompt on. I built it like that on purpose, because an account that sends like a robot is exactly the kind of thing I'd expect Skool to block.

The risk is real, too. catknows uses Skool's private endpoints. Skool's terms may forbid automated access, and using catknows could put your account at risk. The details are in [LEGAL.md](https://github.com/nklsschroeer707/catknows/blob/main/LEGAL.md). Test it in a small or private community first. These DMs go out as you.

## What happened on my own community

Before I published anything I ran the desk in the catknows community.

In a test, one run wanted to send 27 messages on a day with a limit of 5. That's exactly the robot behaviour I don't want. So I changed the prompt: the list now stops at the daily limit and the rest waits. The next test spread it out, 6 rows on day one and 5 on day two. Follow-ups dropped from 18 to 5, because the prompt now skips chats that are too young or already finished.

The keyword part found 12 hits in 99 comments under one post, from 11 people.

Then a real run, read only. It found 2 chats worth a follow-up. I sent neither. One of them asked a person about a post they had already deleted, and the prompt only sees the chat, not the feed. A message like that would have been embarrassing. That's the reason you read the list before you say yes.

## What it can't do

- Failed payments. In the post I wrote that Skool doesn't show them to catknows. I was wrong about that part. Since then I found that each member's invoices can be read, and catknows has [a tool for it](/tools/get-member-invoices). The desk just doesn't use it yet.
- The first DM to a new member. The desk follows up on chats that already exist. For the first hello, use the "Auto DM new members" plugin in your Skool settings. It has a Pro badge, so whether you have it depends on your Skool plan.
- Working on its own. You start it. It never runs at night.
- Your whole inbox. It reads your 20 newest chats per run.

## What members did with it

One member let their AI compare the prompt with an app they had built for themselves. The app already did most of it, but the AI found three things missing and started building those in. Another one wanted the member tags most. A third said their next step is their own dashboard for planned posts. That's the part I like most: people take the prompt apart and build their own thing.

## Get the prompt

The full prompt and the lesson are in the course "Keep your money 😼" in the [catknows classroom](https://www.skool.com/cat-knows-1423/classroom/b293fbcc). It's open for Premium members.

New to catknows? Start with the [Skool MCP overview](/skool-mcp). If you'd rather run everything on your own machine, the [free open-source guide](/skool-mcp/free-open-source) walks you through it. More posts like this one are on the [blog](/blog).

Run it once and tell me in the catknows community what your first desk report said. I want to see the numbers 👀

## Where the numbers come from

- $99 a month: the price on the paid tool's own Skool About page when I looked on 12 December 2026. I'm leaving the name out on purpose.
- $15 to $299 a month: the public price pages of hosted Skool tools with MCP access, checked in December 2026.
- $7 a month: the hosted price in my [FAQ](/faq). Free forever for self-hosted is my own promise, made in December 2026.
- 21 likes and 26 comments: the community post, counted on 20 December 2026.
- 27 messages, 6 and 5 rows, 18 to 5 follow-ups, 12 keyword hits and the real run: my own test runs of the prompt in the catknows community on 12 December 2026. The real run only read, it sent nothing.
- The safety rules and the 20 newest chats: written into the prompt itself.
- Not run live yet: sending, tags and planned posts. I only tested those in dry runs.
- The member reactions: comments under the community post, summed up without names.

## About the author

I'm Niklas Schröer. I'm a founder, not a developer, and I build catknows on my own. I run [catknows](https://www.skool.com/cat-knows-1423/about), my Skool community, where I test everything on my own members first. The code is on [GitHub](https://github.com/nklsschroeer707/catknows) under the MIT licence. You find me on [GitHub](https://github.com/nklsschroeer707) and on [Skool](https://www.skool.com/@niklas).
