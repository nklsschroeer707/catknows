---
title: "Top-earning Skool communities by MRR, read by your AI"
description: "get_revenue_leaderboard reads Skool's top-earning board: top 100 overall or top 50 per category, with MRR, growth, traffic and your own standing."
h1: get_revenue_leaderboard, who earns the most on Skool
related: get_discovery, get_discovery_rank, get_community_report
---

## params
- category: Empty for the overall top 100, or a category name like hobbies or tech (or its id) for that category's top 50.
- limit: How many rows you want back, at most what the board has.

## why
`get_revenue_leaderboard` reads Skool's own board of top-earning communities, the "games" leaderboard inside the Skoolers community. Overall it's the top 100, per category the top 50. Each row: global and category rank, the community, the owner with their revenue badge, monthly recurring revenue and its growth in dollars, and traffic.

Why look at it? Because it's the closest thing to real numbers about what works on Skool. Which categories make money? How big is the gap between place 10 and place 50? Is a fast-growing community in your niche doing something you should study? Your AI can read the board and summarise patterns instead of you staring at it.

If your own community shows up, the answer includes your standing: global rank, category rank and MRR. That's a fun number to track, and a humbling one.

## ask
- "Show me the top 20 earning Skool communities and their MRR."
- "Which category has the most communities in the top 100?"
- "Top 50 in the tech category: which ones grew fastest this month?"
- "Am I on the revenue leaderboard? Where?"

## example
Invented rows, to show the shape:

| Rank | Community | MRR | Growth this month |
|---|---|---|---|
| 1 | Example Money Club | $410,000 | +$12,000 |
| 2 | Example Fitness Crew | $180,000 | +$3,500 |
| 3 | Example Coding School | $95,000 | -$1,200 |

Every owner also carries Skool's revenue badge, from 🍀 $3k up to 🐐 $1m. Names and numbers here are made up.

## limits
- Needs an account that is a member of the Skoolers community. Without it you get `status: not available` and the reason, no rows.
- Top 100 overall, top 50 per category. Nothing beyond that exists on the board.
- Money is in whole dollars, monthly.
- This is public data about other owners. Look and learn, don't build a profile collection of people out of it.

## faq
Q: Why do I get "not available"?
A: You need to be a member of the Skoolers community on Skool, that's where the board lives. Without membership the tool says "not available".
Q: Is my own community on it?
A: If it ranks, the answer has a `me` part with your global rank, category rank and MRR.
