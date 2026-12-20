---
title: "Skool growth stats with AI: visitors, sign-ups, MRR"
description: "get_growth reads your Skool admin dashboard: about-page visitors, sign-ups, conversion, new MRR, sources, plus retention and MRR charts. Last 30 days."
h1: get_growth, where your new Skool members come from
related: get_admin_metrics, get_discovery_rank, get_member_invoices, list_members
---

## params
- community_slug: The community you own, from its skool.com address.
- charts: Which charts to include, separated by commas. Default: signups_by_source, signups_by_day, members. Also possible: retention_members, retention_cohorts, mrr, mrr_cashflow, mrr_unit. Empty gives just the headline numbers.

## why
`get_growth` reads the growth side of your Skool admin dashboard for the last 30 days: how many people viewed your about page, how many signed up, the conversion rate between the two, new MRR and your member count. On top come charts: where sign-ups came from (Skool's network, affiliates, direct), sign-ups per day, and members per month since you started.

This is the "is my marketing working?" tool. You posted a video on Monday, did sign-ups move? Is your about page converting, or are people looking and leaving? Did the affiliate push bring anyone? Your AI reads the numbers and answers in plain words, and it can do the math the dashboard leaves to you.

Ask for the extra charts and you get retention and money too. Retention cohorts show whether the people who joined in a given month stuck around. The MRR charts show how your monthly revenue moved. That's a monthly review in one question.

## ask
- "How did my community grow in the last 30 days? Visitors, sign-ups, conversion."
- "Where did my new members come from this month?"
- "Which day had the most sign-ups, and what did I post that day?"
- "Show me retention by cohort and tell me which month's members stayed best."
- "How much new MRR did I add this month?"

## example
For an invented community:

| Number | Example value |
|---|---|
| about page visitors | 2,400 |
| sign-ups | 168 |
| conversion rate | 0.07 (7 percent) |
| new MRR | 420 |
| sign-ups by source | Skool network 61, direct 92, affiliate 15 |

Your AI might add: "Most new members came directly, so your own links work better than Discovery right now."

## limits
- Only for communities you own or admin.
- Last 30 days only. A longer daily history exists only if you run catknows' snapshot job, which stores it in your vault.
- `conversion_rate` is sign-ups divided by about-page visitors, worked out by catknows. If either number is missing, it stays empty.
- The more charts you ask for, the longer the answer. Ask for the ones you need.

## faq
Q: Can I see growth for longer than 30 days?
A: The dashboard numbers cover 30 days. The members chart goes back per month since founding, and the snapshot job can keep a daily history in your vault.
Q: Does it show revenue?
A: New MRR is in the headline numbers. The charts mrr, mrr_cashflow and mrr_unit show more when you ask for them.
Q: What counts as a visitor?
A: Someone who viewed your community's about page, as Skool counts it.
