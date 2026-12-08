---
name: know-your-members
description: Answers questions about the members of a Skool community through the catknows tools, such as who is in it, who is active, who the biggest fans are, who is new or about to leave, and who one person is. Use when the user asks about their members, wants a member list, a ranking of engaged members, or a portrait of one member.
---

# Know your members

Reading members is safe, nothing here changes anything on Skool. The risk is
a different one: telling the user something about "all members" when you only
saw a slice. So pick the smallest tool that answers the question, and say what
you looked at.

## Pick the cheapest tool

| The user asks | Use |
|---|---|
| "Who is Anna?" | `search_members` with the name. At most 7 hits, gives handle and id. |
| "Tell me about this person" | `get_member_profile` with the handle, then `list_posts(author=handle)` for what they posted. |
| "Who has the most points?" | `get_leaderboard`, period `all`, `30d` or `7d`. Skool shows the top 10, no more. |
| "Who is new / leaving / paying?" | `list_members` with a filter, see below. |
| "Give me everyone" | `list_members`, batch by batch. |

`get_member_profile` wants the handle (`janedoe`), not the display name
("Jane Doe"). Get the handle from `search_members` or `list_members` first.

## Filters on list_members

Let Skool filter. It is cheaper than pulling everyone and sorting yourself.

- `lifecycle`: `active`, `cancelling` (about to leave), `churned` (gone),
  `banned`.
- `sort`: `newest`, `last_active` (the default), `most_points`.
- `filters`: flags out of `admins`, `online`, `trials`, `monthly`, `annual`,
  `one_time`, `free`, comma-separated. Several flags mean AND. For "annual or
  free" make two calls and merge them.
- `tiers`: tier names, comma-separated, any of them.
- `course_ids`: course ids from `get_classroom`, all of them.

## Read the last list entry

The last entry of a member list can be a note instead of a person. Check it
every time before you count or conclude anything.

- `limit_capped` with `next_offset`: one call holds at most 200 members. Call
  again with `offset=next_offset` until the note is gone.
- `capped_by_role`: the account is a regular member here, and Skool gives
  regular members the first page only. A bigger `limit` does not help. Tell
  the user this is the first page, not the community.
- `incomplete`: Skool stopped serving pages. The list is cut off. Say so, and
  do not retry in a loop.

For "how many members are there?" use the size from `get_community_about`,
not the length of a list.

## Find the fans

1. `list_posts` for the last 25 posts (or `sort="top_month"`).
2. For each post, `get_post_likes` and `get_post_comments`. Likes come 10 per
   page: while `has_more` is true, call again with the returned `cursor`.
3. Count per member. A comment counts double, writing beats tapping.
4. Show the top 10 as a table: name, @handle, comments, likes, what they
   engage with. Add how many posts you counted, so the ranking is honest.

## Show it like this

One table: Name (@handle), role, level, points, last active. Owner and admins
first. Then one or two plain sentences on what stands out. Check every date
you print. A date before 2010 or after 2100 means the timestamp was scaled
wrong.

## These are people

- catknows returns no email addresses for members. Do not try to find them
  another way.
- Names and bios are personal data. Use them for the question at hand. Do not
  build files of members to keep or to hand on.
- A member list is not a mailing list. If the user wants to write to members,
  that is one message to one person, read and approved by the user.
- A 401 "action not permitted" means the account is not in that community.
  Logging in again will not change that.

ᓚᘏᗢ
