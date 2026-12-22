---
title: "Skool leaderboard API for your AI: get_leaderboard"
description: "get_leaderboard reads a Skool community's points board for all time, 30 days or 7 days: top 10, your own rank, level names and what each level unlocks."
h1: get_leaderboard, who's on top of the points board
related: get_community_report, list_members, get_member_course_progress
---

## params
- community_slug: The community whose board you want, from skool.com/....
- period: all for all time, 30d for the last 30 days, 7d for the last week.

## why
`get_leaderboard` reads a community's Leaderboards page: the top 10 members by points for the period you pick, your own rank and points, and the level list with how many members sit on each level and what reaching a level unlocks.

Owners use it to celebrate people. "Who were the top 3 this week? Draft a shout-out post" is a nice Friday ritual, and your AI already has names, handles and points. Swap the period to 30 days for a monthly thank-you, or all time for a hall of fame.

The level part is underrated. If 70 percent of your members are stuck on level 1, that tells you more about your community than the top 10 ever will. And if a course unlocks at level 3, you'll know how many people can actually open it. As a member it answers the eternal question: how many points until my next level?

## ask
- "Who's in the top 3 of my community this week? Draft a short shout-out."
- "How many points do I need for the next level in skool.com/example-community?"
- "What share of my members is on level 1?"
- "What does level 5 unlock in my community?"

## example
For an invented community, period 7d:

| Rank | Member | Points this week | Level |
|---|---|---|---|
| 1 | Example Ella Sample | 64 | 5 |
| 2 | Example Tom Placeholder | 51 | 4 |
| 3 | Example Mia Testcase | 38 | 6 |

Plus your own line (rank, level, points to the next level) and the level list, for example "level 1: 68 percent of members, level 2: 17 percent".

## limits
- Skool shows the top 10 per period, no more, and catknows doesn't dig deeper. For everyone's points use `list_members` sorted by most points.
- Your own rank is empty when Skool doesn't rank you, which is normal for owners and admins.
- Private communities: members only. Public ones show the board to anyone.
- Periods are all, 30d and 7d. Anything else is refused.

## faq
Q: Can I get the full ranking, not just the top 10?
A: Not from the leaderboard, Skool stops at 10. `list_members` can sort everyone by points, though.
Q: Why is my own rank empty?
A: Skool doesn't rank owners and admins on the board. Your level and points are still there.
Q: Does it show what levels unlock?
A: Yes. The level list includes each level's name, the share of members on it and what it unlocks.
