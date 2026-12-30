---
slug: blog/skool-mcp-update-skills
title: "Skool MCP update: 25% lighter tool list and 6 skills"
description: "I cut the catknows tool list by a quarter, from 26,901 to 20,218 tokens in Claude Code, and added six skills. What changed and how to get it."
h1: "catknows update: a lighter tool list and six skills"
label: "Update: six skills"
updated: 2026-12-30
published: 2026-12-08
schema: blogposting
faq:
  - q: "What is a skill in an MCP server?"
    a: "A skill is a short how-to that your AI loads only when it needs it, so you don't have to explain the same task every time. catknows ships six of them."
  - q: "Do skills save tokens?"
    a: "No. In my measurement the six skill headers cost about 660 tokens. The saving came from making the tool descriptions shorter."
  - q: "How do I get the update?"
    a: "On hosted catknows you already have it. If you run catknows yourself, tell your AI to update catknows, or run pip install -U skool-mcp-server, then reconnect your AI app once."
---

## The short version

- The tool list of catknows, my open-source Skool MCP server, got about a quarter shorter: from 26,901 to 20,218 tokens in Claude Code. No tool was removed.
- catknows now ships six skills, little how-tos your AI loads when it needs them.
- Surprise: the skills don't save tokens. The shorter tool list does.
- Hosted users have it already. Self-hosted: tell your AI "update catknows".

I announced this in [catknows](https://www.skool.com/cat-knows-1423/the-best-skool-mcp-just-got-better), my Skool community, on 8 December 2026. This is the longer version with all the numbers, including the one I didn't expect.

## Why the tool list costs you something

An MCP server tells your AI which tools it has. Each tool comes with a name, a description and the fields it takes. That's how the [Model Context Protocol](https://modelcontextprotocol.io) works. Some AI apps load that whole list into every single request, before you've even typed a word. A long list eats into the space your AI has for your actual question, and on paid APIs it costs money.

So I measured it. At that time catknows had 63 tools.

| Where I measured | Before | After | Change |
|---|---|---|---|
| Hosted catknows in Claude Code | 26,901 tokens | 20,218 tokens | -25% |
| catknows on my computer in Claude Code | 25.2k tokens | 19.7k tokens | -22% |
| OpenAI tokenizer (o200k_base) | 16,229 tokens | 12,060 tokens | -26% |
| Characters (name, description, fields) | 63,153 | 46,593 | -26% |

No tool got bigger. The most expensive ones shrank the most: [`create_post`](/tools/create-post) went from about 1,100 tokens to 867, [`list_members`](/tools/list-members) from about 1,100 to 769.

## How I made it shorter

Two steps, and neither removed any knowledge.

First, the boring part. Every description had four spaces of indentation on each line, and every field had an automatic title that repeated its name. Both went out. Not a single word of meaning was lost.

Second, I rewrote 38 descriptions with the same facts in fewer words. Old developer notes like "measured on this date" went out. What your AI needs to use the tool well stayed in.

There's now a [test](https://github.com/nklsschroeer707/catknows/blob/main/test_catalog_lean.py) that reads the tool list through a real MCP client and fails when the list grows past a character budget I set. So it can't quietly get fat again.

Who gains the most? Apps that load all tools at once, with roughly 6,700 tokens less per request. Claude Code normally loads tools only when it needs them, so there the gain is smaller.

## The surprise: skills don't save tokens

I expected skills to make catknows cheaper. They don't. Each skill has a short header your AI always sees, and the six headers together cost about 660 tokens in Claude Code. The saving came only from the shorter tool list. Net, it's still clearly a plus.

I also thought about moving all the how-to knowledge out of the tool descriptions and into skills. I dropped that idea. Many AI apps don't load skills at all, so in those apps the tools would have become harder to use.

## The six skills

A skill is a little how-to your AI loads when it needs it, so you don't explain the same thing every time. You can read all six on [GitHub](https://github.com/nklsschroeer707/catknows/tree/main/catknows/skills).

- post-safely: your AI shows you the draft and asks before it posts
- know-your-members: find and understand your members
- build-a-course: build a course in your classroom
- review-join-requests: go through join requests one by one
- message-safely: read your inbox, draft DMs, and ask you before sending one
- community-checkup: a quick health report on growth, activity, money and rank

Two of them are about safety on purpose. When your AI can post and DM as you, I want the careful way to be the default way.

## Where skills work

Skills over MCP were in public beta in Claude and Claude Code when I shipped this ([Anthropic's article](https://claude.com/resources/articles/skills-over-mcp-tasks-and-more)). I tested them in Claude Code. ChatGPT didn't load them at that time.

In Claude Code 2.1.331 or newer, type `/` and then `catknows`. You see two skills at a time, arrow down shows all six. On Team plans, an owner has to switch on skills for connectors in the organization settings first.

![Claude Code after typing slash and catknows: two catknows skills, community-checkup and message-safely, with the hint that arrow down shows all six](/media/blog-skills-claude-code.jpg)

*Illustration of what you see in Claude Code. Arrow down shows the other four.*

One thing I learned the hard way: after a server update it took about 15 minutes until Claude Code showed the new skills. My server delivered all six the whole time. If they're missing, wait a bit before you start debugging.

## How to get the update

- Hosted: you already have it. Nothing to do. Hosted is $7 a month or $77 a year.
- On your own computer: tell your AI "update catknows", or run `pip install -U skool-mcp-server`. Reconnect your AI app once afterwards. Self-hosted is free forever.

A member asked under the post what exactly they had to update. On hosted, the answer was nothing at all. And no, there's no extra plan for skills.

## Since then

catknows kept growing after this update. It now has 76 tools: 36 that read and 40 that write. If you run it yourself, the writing ones stay hidden until you switch writing on. Every write shows you the exact text first. Skool's terms may forbid automated access, and using catknows could put your account at risk. Every tool is listed on the [tools page](/tools).

## Not connected yet?

Make an account on [https://catknows.app](/), connect your Skool, then add `https://mcp.catknows.app/mcp` to your AI. The clicks are in the [Claude guide](/skool-mcp/claude) and the [ChatGPT guide](/skool-mcp/chatgpt). Want it on your own machine? See the [free open-source guide](/skool-mcp/free-open-source). New to all of this? Start with the [Skool MCP overview](/skool-mcp). More posts are on the [blog](/blog).

Which skill is missing for you? Tell me in the catknows community what you do in Skool again and again, and I'll try to turn it into a skill 🐾

## Where the numbers come from

- Token counts: measured by me on 8 December 2026, the same 63 tools before and after. Claude Code numbers come from its `/context` command (for hosted, the sum per tool), the OpenAI numbers from the o200k_base tokenizer, the characters from name, description and input fields.
- 1,100 to 867 and 1,100 to 769: the same measurement, per tool.
- 6,700 tokens: the hosted difference above, for apps that load every tool at once.
- 660 tokens for the skill headers: Claude Code, same day.
- 15 minutes: I restarted my server at 13:34 and Claude Code showed all six skills at 13:49.
- 76 tools, 36 read and 40 write: counted in the [code on GitHub](https://github.com/nklsschroeer707/catknows) on 30 December 2026.
- Prices: the catknows [FAQ](/faq).

## About the author

I'm Niklas Schröer. I'm a founder, not a developer, and I build catknows on my own. I run [catknows](https://www.skool.com/cat-knows-1423/about), my Skool community, where I try every update first. The code is on [GitHub](https://github.com/nklsschroeer707/catknows) under the MIT licence. You find me on [Skool](https://www.skool.com/@niklas) too.
