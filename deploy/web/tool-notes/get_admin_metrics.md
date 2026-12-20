---
title: "Skool admin metrics in Claude: get_admin_metrics"
description: "get_admin_metrics reads the numbers behind your Skool admin dashboard: total and active members over 30 days, plus a year of daily activity."
h1: get_admin_metrics, total vs. active members over time
related: get_growth, get_leaderboard, list_members, get_discovery_rank
---

## params
- community_slug: Your community, the part after skool.com/.
- range: The time window. Skool only accepts 30d, every other value is refused.

## why
`get_admin_metrics` reads the raw numbers behind your community's admin dashboard: how many members you have and how many of them were active, as a series of points over the last 30 days, the latest count of active members, and a daily activity range that covers a whole year.

It answers whether people are really here, which says more than the member count. A community can grow by 50 members a month and still feel empty if the active line stays flat. Ask your AI to put total and active members next to each other and say what share is active, and you see it in one sentence instead of hovering over a chart.

The year of daily activity is the bonus. "Which weekday is my community most active?" or "Did the challenge in October move activity?" are questions your AI can answer from it, even though the request itself only accepts 30 days.

## ask
- "How many of my members were active in the last 30 days, as a percent?"
- "Did active members go up or down this month?"
- "Which weekday is my community most active, looking at the last year?"
- "Compare activity in the week of the challenge with the week before."

## example
A made-up community, as your AI might summarise the answer:

| Number | Example value |
|---|---|
| total members, today | 1,240 |
| total members, 30 days ago | 1,180 |
| active members, latest | 310 |
| share active | 25 percent |
| busiest weekday over the year | Tuesday |

The real answer has the series as points (value and time) that your AI reads and condenses like this.

## limits
- Only for communities you own or admin.
- The range is fixed at 30 days. Skool refuses 7d, 60d, 90d, 1y and the rest, so don't bother asking for those. The year-long daily activity comes along anyway.
- The answer is passed through as Skool sends it (with secrets removed), not reshaped. Your AI does the reading.
- Visitors, sign-ups and conversion are not in here. Those live in `get_growth`.

## faq
Q: Can I see more than 30 days?
A: The member series covers 30 days, that's all Skool accepts. The daily activity inside the same answer covers a year.
Q: What's the difference to get_growth?
A: This one is about members and activity. `get_growth` is about new people: visitors to your about page, sign-ups, conversion and new MRR.
Q: Does it work for a community I'm only a member of?
A: No. Skool only hands these numbers to owners and admins.
