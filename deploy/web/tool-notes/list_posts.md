---
title: "Read your Skool feed with AI: the list_posts tool"
description: "list_posts gives your AI the posts of a Skool community, sorted by activity, newest or top, filtered by category, author or unread. Up to 200 per call."
h1: list_posts, the Skool feed your AI can read for you
related: get_post_comments, create_post, pull_to_vault, list_members
---

## params
- community_slug: The community whose feed you want, from skool.com/....
- limit: How many posts. One call stops at 200, or 30 with raw.
- raw: Skool's unmodified post trees. Very large, keep the limit small.
- sort: activity (new comments bubble up), new, or top_day, top_week, top_month, top_year, top_all.
- unread_only: Only posts you haven't opened yet.
- category: A feed category by name ("feedback") or by id.
- author: Only posts this member created, by @handle or full name.
- offset: Where to continue when the last answer said there are more.

## why
`list_posts` is how your AI reads the feed of a Skool community: titles, authors, likes, comment counts, the text itself, the category, and whether there are new comments you haven't seen.

A morning in a community usually starts with "what happened while I slept?". Scrolling the feed answers that, slowly. Asking "what's new since yesterday, and which posts have unanswered questions?" answers it in one go. My favourite part is the `unread_only` filter: it only returns posts you haven't opened, so your AI doesn't summarise stuff you already read.

The `author` filter is great for a different job. "Show me everything Example Jana ever posted" gives a complete list of the posts she created, not posts that just mention her. Handy before a call with a member, or when you want to feature someone's best work.

## ask
- "What's new in my community since yesterday? Only what I haven't read."
- "Show me the top posts of this month and why they worked."
- "List every post in the 'wins' category from the last two weeks."
- "Which posts have questions nobody answered yet?"
- "Give me all posts created by @example-jana."

## example
"What are the top posts this week?" could come back like this. Titles and authors are invented for the example.

| Post | Author | Likes | Comments | Category |
|---|---|---|---|---|
| My first $1k month (example) | Example Ella Sample | 48 | 21 | wins |
| Which mic do you use? (example) | Example Tom Placeholder | 12 | 30 | general |
| Week 3 check-in thread (example) | Example Mia Testcase | 9 | 44 | accountability |

Each post also carries its id and its URL name, which the other post tools need.

## limits
- At most 200 posts per call. With more, the last entry says `limit_capped` and `next_offset`, and your AI continues.
- With `author` set, sort, category and unread don't apply. You get that person's posts, most recent activity first. An ambiguous name comes back with the handles to choose from.
- An unknown category name errors with the list of existing ones, which is handy.
- `raw` returns huge trees and can blow past what your AI can read in one answer. Leave it off.
- Comments are not inside the list, only the count. The full thread comes from `get_post_comments`.

## faq
Q: Can it read posts in communities I'm not a member of?
A: No. Skool doesn't hand out members-only feeds, and catknows never sees more than your account does.
Q: How do I only get posts I haven't read?
A: Ask for unread posts. Your AI sets `unread_only`, and Skool returns only the ones you haven't opened.
Q: How do I get more than 200 posts?
A: Just ask for them. The answer tells your AI where to continue (`next_offset`), and it calls again in the same order.
