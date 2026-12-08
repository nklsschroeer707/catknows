---
name: community-checkup
description: Writes a plain-language health report for a Skool community the user owns, through the catknows tools, covering growth, activity, money and its rank on Skool. Use when the user asks how their community is doing, wants their numbers, a growth or churn overview, or a regular status report.
---

# Community checkup

The owner wants to know in 90 seconds how the community is doing. You read
the numbers and say what they mean. Nothing here changes anything on Skool.

Most of these tools answer only for a community the user owns or
administers. A 401 "action not permitted" means this account is neither.
Logging in again will not help. Say so and offer what works from the
outside: `get_community_about` and `get_leaderboard`.

## Where the numbers are

| Question | Tool | What you get |
|---|---|---|
| Is it growing? | `get_growth` | Visitors of the about page, signups, conversion rate, new monthly revenue, member count. Charts: signups by source, signups per day, members per month. |
| Is it alive? | `get_admin_metrics` | Member growth, active members, the activity series. |
| Who carries it? | `get_leaderboard` | Top 10 by points, period `7d`, `30d` or `all`, plus how members spread over the levels. |
| Who is leaving? | `list_members` | `lifecycle="cancelling"` for people on their way out, `"churned"` for those gone. |
| What worked? | `list_posts` | `sort="top_month"` for the most liked posts. |
| Where does it stand on Skool? | `get_discovery_rank` | Overall rank and rank in its category. |

`get_growth` can also return `retention_members`, `retention_cohorts`,
`mrr`, `mrr_cashflow` and `mrr_unit`. Name them in `charts` when the user
asks about retention or revenue. Do not pull them by default.

## Write the report

Four short sections, in this order:

1. **Growth.** How many came, how many left, where they came from.
2. **Life.** How many members are active, what got people talking.
3. **Money.** Only if the community charges. New monthly revenue, people
   cancelling.
4. **Standing.** Rank on Skool.

Every number gets a sentence a person would say: "34 joined, 5 left" beats a
bare figure. End with one paragraph: the single most important thing these
numbers say. Findings, not coaching. Give advice only when the user asks.

## Stay honest about the numbers

- **30 days is all Skool gives.** Both dashboard tools cover the last 30
  days and nothing else. Do not stretch that into a quarter or a year. For a
  longer view, compare with an earlier report if the user has one.
- **Two ranks, do not mix them.** `get_discovery_rank` returns the overall
  rank and the category rank. Skool's own settings page shows the category
  rank. Name which one you mean.
- **Not on the board is not unlisted.** `get_discovery` only holds the top
  1000 communities. A community missing there can still be ranked.
- **An owner has no leaderboard rank.** `me` comes back empty for owners
  and admins. That is normal.
- **Check the last list entry.** A member list can end in a note
  (`limit_capped`, `incomplete`) instead of a person. Then you have a part,
  not the total. Take totals from `get_growth`.
- **Small numbers jump.** With 3 signups, "conversion doubled" means one
  more person. Give the count next to every percentage.
- **A missing number stays missing.** If a tool returns nothing for a field,
  write "Skool did not report this". Never fill a gap with an estimate.

## Names in a report

The report may name top members and top posts. Members who are cancelling
are named only for the owner, never in a text meant for the community.

ᓚᘏᗢ
