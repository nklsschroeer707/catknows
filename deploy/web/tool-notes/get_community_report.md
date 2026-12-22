---
title: "Skool community checkup in one call: get_community_report"
description: "get_community_report answers how your Skool community is doing: growth, active members, new and leaving members, rank, top 5 and unanswered posts."
h1: get_community_report, your community's health in one answer
related: get_member_invoices, get_leaderboard, list_members
---

## params
- community_slug: The community, the part after skool.com/ in its address.
- charts: Extra dashboard charts, separated by commas. Empty by default. Possible: signups_by_source, signups_by_day, retention_members, retention_cohorts, mrr, mrr_cashflow, mrr_unit.

## why
`get_community_report` is the checkup. One question, "how is my community doing?", and your AI gets everything it needs in a single answer instead of seven or eight separate lookups.

It starts with the About page numbers: members, people online, posts, courses and what joining costs. Then the owner side of the dashboard for the last 30 days: about page visitors, sign ups, the conversion between the two, new monthly revenue and members per month. Activity comes next, total and active members today compared with 30 days ago, so you see whether the people who joined are actually showing up.

After that the people. The five newest members and up to 20 members who are cancelling, with the date their paid time ends, so you can write to them before they are gone. Your Discovery rank, overall and in your category. The top 5 of the last 30 days on the leaderboard and where you stand. And the last 30 posts: how many came in the last week, how much talk they got, which ones nobody answered yet and which ones did best.

Each part stands on its own. If one source fails, that part says so and the rest of the report still arrives. Ask for a community you are only a member of and the owner numbers say "not available" instead of failing the whole call.

## ask
- "How is my community doing this month?"
- "Who is cancelling, and when does their access end?"
- "Which posts from this week are still waiting for an answer?"
- "Did active members go up since last month, and what share of everyone is active?"
- "Show me sign ups by source and tell me which channel works best."

## example
For an invented community, the way your AI might sum it up:

| Part | Example |
|---|---|
| members, online | 1,240 members, 38 online |
| last 30 days | 2,400 visitors, 168 sign ups, 7 percent conversion |
| active members | 310 now, 280 thirty days ago |
| cancelling | 4 people, the first loses access on 3 January |
| unanswered posts | 2 of the last 30 |
| Discovery | rank 412, rank 9 in its category |

Your AI might add: "Activity is up, but two questions from Tuesday have no reply yet. Want me to draft answers?"

## limits
- Growth, activity, new and cancelling members and the rank are owner and admin numbers. For other communities they read "not available", the About page, the leaderboard and the posts still come.
- The dashboard numbers cover the last 30 days. A longer daily history only exists if you run catknows' snapshot job in your own install, which keeps it in your vault. The hosted service does not keep one.
- Only the last 30 posts are read, enough for a picture of the current month in most communities. For older posts use `list_posts`.
- Every chart you add makes the answer longer. Ask for the ones you need.

## faq
Q: Where did the separate growth and admin numbers tools go?
A: They are part of this report now. Their numbers are in it, and the extra growth charts come with the charts parameter.
Q: Does it change anything in my community?
A: No. It only reads.
Q: Can a regular member use it?
A: Yes, for the public parts: the About numbers, the leaderboard and the recent posts. The dashboard, the member lists and the rank are for owners and admins.
