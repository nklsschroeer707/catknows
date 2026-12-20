---
title: "Search Skool Discovery from your AI: get_discovery"
description: "get_discovery reads one page of Skool's Discovery board or its search: rank, name, price, members and category tags. Research a niche before you build."
h1: get_discovery, Skool's Discovery board as data
related: get_discovery_rank, get_revenue_leaderboard, get_leaderboard
---

## params
- page: Which page, about 30 communities each. Pages 1 to 34 cover the top 1000.
- query: Search words, like the search box on skool.com/discovery. Empty gives the global ranking.

## why
`get_discovery` reads Skool's Discovery page: the public list where Skool ranks communities. Without a search you get the global ranking, top 1000, about 30 per page. With a search word you get what the Discovery search box returns for it. Each row has the rank, the community's name and address, price, member count and its category tags, plus the list of categories.

This is market research for people thinking about starting or repositioning a community. "Which chess communities are on Discovery, what do they charge, how big are they?" used to mean an afternoon with a spreadsheet. Now it's a question. Same for "how many fitness communities in the top 1000 are free?" or "what price do the top 20 in my niche ask for?".

It's also a reality check for your own positioning. If the search for your topic shows twelve communities with the same promise, your about page needs a sharper angle.

## ask
- "Search Skool Discovery for 'chess' and show me name, price and members."
- "How many communities in the top 1000 are free, and how many charge?"
- "What do the top 10 communities about copywriting charge per month?"
- "Look at pages 1 to 3 of Discovery and group them by category."

## example
A search for an invented niche might come back like this. These communities are made up for the example.

| Rank | Community | Price | Members | Tags |
|---|---|---|---|---|
| 1 | Example Chess Club | free | 8,200 | hobbies |
| 2 | Example Endgame Lab | $29 / month | 1,100 | hobbies, education |
| 3 | Example Openings Academy | $9 / month | 640 | education |

With a search, `rank` is the place in that search and `total_ranked` says how many hits there are.

## limits
- The global board stops at the top 1000. Your own community's place beyond that comes from `get_discovery_rank`.
- No filters other than the search words. Skool's filter menu is not sent, so your AI pulls pages and filters itself.
- One page per call. Reading all 34 pages is 34 calls, which is fine now and then, not every hour.
- This is public data about other people's communities. Look, compare, learn. Don't rebuild Skool's directory or profile owners with it.

## faq
Q: Can I find my own community's rank with this?
A: Only if it's in the top 1000. For your true rank, at any position, use `get_discovery_rank` as the owner.
Q: Do I need to be a member of those communities?
A: No. Discovery is public, so any logged-in account can read it.
Q: Can I filter by language or price?
A: Not on Skool's side. Your AI pulls the pages and filters by price or tags itself.
