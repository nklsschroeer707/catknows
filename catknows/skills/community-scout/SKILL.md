---
name: community-scout
description: Compares Skool communities and scouts the ones the user belongs to for recurring topics and people worth knowing. Use when the user wants to compare or find communities, see what members keep asking about, or find people to connect with.
---

# Community scout

You look around Skool for the user: which communities exist, what moves
inside the ones they belong to, who is worth knowing. Everything here only
reads. Any message to a person is the user's decision, one at a time.

## Compare communities

| Need | Tool |
|---|---|
| The user's own communities and roles | `list_my_communities` |
| Skool's board, or a search on it | `get_discovery` (page, or `query`): rank, members, price, tags. Top 1000 only. |
| Several communities side by side | `get_community_about` with the slugs comma-separated (up to 5, one call, public) |
| One community up close | `get_community_rules`, `get_join_questions`, `get_leaderboard` |
| Rank of the user's own community | `get_discovery_rank` (owners only) |

Compare in one table: name, members, price, rank, what it promises, how
active it is. Activity needs membership: posts of the last 30 days from
`list_posts` with `sort="new"`. Missing from the board means outside the top
1000, not unranked.

## Recurring topics and questions

Only in communities the user is a member of.

1. Read a sample: `list_posts` with `sort="new"` and `limit=50`, or
   `sort="top_month"`; `search_community` for a topic the user names.
2. Open the threads that matter with `get_post_comments`.
3. Group what people ask and talk about. Per topic: how many posts, two or
   three example titles, whether the questions got good answers.

Say how many posts you read and over which time. A topic in 3 of 50 posts
is a signal, not a trend.

## People worth knowing

Only in communities the user is a member of, from what members show there.

- `get_leaderboard` for who is most active, then the comments: who answers
  other people's questions well, who works on the same things as the user.
- `search_members` or `search_community` with `kind="members"` for a topic
  in names and bios, `get_member_profile` for one person.
- Per person: name, @handle, community, why they fit, with the posts or
  comments that show it.

Use what you find for this question. A file of members to keep or hand on is
out of scope.

## Reaching out

The best first step is usually a helpful reply in a thread where the person
is already talking. Every reply or message is a draft the user reads and
approves, one at a time (the loop in `moderate-community`). A first DM
(`start_dm`) is the riskiest action on Skool, each one written for that one
person. Skool allows 10 new chats a week; we advise at most three a day.
Messages in existing chats do not count. Skool watches for bulk messaging, so a list of people to
message is a list for the user to work through, not a batch to send.

In someone else's community, check `get_community_rules` before anything
that promotes the user's offer. Helping comes first; promotion only where
the rules allow it.

ᓚᘏᗢ
