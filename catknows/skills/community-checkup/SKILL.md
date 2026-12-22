---
name: community-checkup
description: Reports how a Skool community is doing and who its members are. Use when the user asks for their numbers, growth, churn, revenue or rank, a status report, who is active, new or leaving, who the fans are, or who one member is.
---

# Community checkup

You read the numbers and the members and say what they mean. Nothing here
changes anything on Skool. The risk is a different one: reporting on "all
members" from a slice. Use the smallest tool that answers, and say what you
looked at.

The dashboard tools answer only for a community the user owns or
administers. A 401 "action not permitted" means this account is neither;
logging in again will not help. Offer what works from outside:
`get_community_about` and `get_leaderboard`.

## Health report

| Question | Tool |
|---|---|
| Is it growing? | `get_growth`: about-page visitors, signups, conversion, new monthly revenue, member count, signups by source and per day. |
| Is it alive? | `get_admin_metrics`: member growth, active members, activity. |
| Who carries it? | `get_leaderboard`, period `7d`, `30d` or `all`: top 10 and the spread over levels. |
| Who is leaving? | `list_members` with `lifecycle="cancelling"` or `"churned"`. |
| What worked? | `list_posts` with `sort="top_month"`. |
| Where does it stand? | `get_discovery_rank`: overall rank and category rank. |

`get_growth` also has `retention_members`, `retention_cohorts`, `mrr`,
`mrr_cashflow` and `mrr_unit`; name them in `charts` when the user asks about
retention or revenue. Do not pull them by default.

Write four short sections: **Growth**, **Life**, **Money** (only if the
community charges), **Standing**. Each number gets a sentence a person would
say: "34 joined, 5 left". End with one paragraph on the single most important
thing. Findings, not coaching; advice only when asked.

## Members

| The user asks | Use |
|---|---|
| "Who is Anna?" | `search_members` (at most 7 hits, gives handle and id). |
| "Tell me about this person" | `get_member_profile` with the handle, then `list_posts(author=handle)`. |
| "Who has the most points?" | `get_leaderboard` (top 10 only). |
| "Who is new, leaving, paying?" | `list_members` with filters. |
| "Everyone" | `list_members`, batch by batch. |

`get_member_profile` wants the handle (`janedoe`), not the display name.

Filters on `list_members`: `lifecycle` (`active`, `cancelling`, `churned`,
`banned`), `sort` (`newest`, `last_active`, `most_points`), `filters` (flags
out of `admins`, `online`, `trials`, `monthly`, `annual`, `one_time`, `free`;
several mean AND, so "annual or free" is two calls), `tiers`, `course_ids`,
`inactive_days`.

**Fans:** take the last 25 posts (or `sort="top_month"`), read
`get_post_likes` (10 per page, follow `cursor` while `has_more`) and
`get_post_comments`, count per member with a comment worth two likes. Show
the top 10 with name, @handle, comments, likes, and how many posts you
counted.

Show members as one table: name (@handle), role, level, points, last active;
owner and admins first.

## Honest numbers

- **The last list entry can be a note.** `limit_capped` with `next_offset`:
  call again with that `offset`. `capped_by_role`: a regular member gets the
  first page only, say so. `incomplete`: Skool stopped serving pages, the
  list is cut off; do not retry in a loop. Totals come from `get_growth` or
  the size in `get_community_about`, never from a list's length.
- **30 days is all the dashboards give.** For a longer view, compare with an
  earlier report.
- **Two ranks.** Name whether you mean the overall or the category rank
  (Skool's settings page shows the category rank). `get_discovery` holds only
  the top 1000, so missing there is not unranked.
- **Owners have no leaderboard rank.** An empty `me` is normal for them.
- **Small numbers jump.** Give the count next to every percentage.
- **Missing stays missing.** Write "Skool did not report this", never an
  estimate. A date before 2010 or after 2100 is a scaling error, not a date.

## These are people

catknows returns no member email addresses. Do not try to find them
another way. Use names and
bios for the question at hand, not for files to keep or hand on. People who
are cancelling are named for the owner only, never in a text for the
community. A member list is not a mailing list.

ᓚᘏᗢ
