---
title: "Summarise a Skool comment thread with get_post_comments"
description: "get_post_comments loads the whole nested comment thread of one Skool post, replies included, so your AI can summarise it or find open questions."
h1: get_post_comments, every reply under a Skool post
related: list_posts, create_post, list_members
---

## params
- community_slug: The community the post lives in, from its skool.com address.
- post_id: The post's Skool id. Your AI gets it from list_posts.
- raw: Skool's thread as it comes, unshaped. Large.

## why
`get_post_comments` loads the full comment thread of one post: every comment, every reply underneath, who wrote it and when. The feed only shows you counts. This is where the actual conversation is.

The best use I know: a post with 80 comments that you don't have time to read. "Summarise the thread, list the questions nobody answered, and tell me who's frustrated" turns twenty minutes of scrolling into a short list. Same for a feedback thread after a launch, an intro thread where you want to greet the people you missed, or a challenge where every reply is a check-in you want to count.

It also feeds the write side. If you want to answer someone, your AI needs the comment's id to reply in the right place, and that id comes from here.

## ask
- "Summarise the comments under the post 'Week 3 check-in'."
- "Which questions in that thread are still unanswered?"
- "Who replied to my announcement, and what were the main reactions?"
- "Count how many people checked in under today's accountability post."

## example
For an invented feedback post, a summary from the thread could read:

| Who | Said | Answered? |
|---|---|---|
| Example Ella Sample | Loves the new module, asks for subtitles | no |
| Example Tom Placeholder | Video 4 won't load on his phone | yes, by an admin |
| Example Mia Testcase | Wants a cheat sheet as PDF | no |

What the tool really returns is a list: one record per comment with its id, author, text, upvotes, time, attached files and the id of the comment it replies to. Pinned comments are in there too. The table is what your AI makes of it.

## limits
- You need the post's id, not its URL name. Your AI takes it from `list_posts`, so just name the post and let it look.
- Skool threads are two levels deep: comments and replies under them. There is nothing deeper to load.
- A really long thread is a long answer. For big threads ask for a summary, not a copy.
- Only works for posts your account can see, which means communities you're a member of.

## faq
Q: Can the AI reply to a comment it found?
A: Yes, with the write switch on. It drafts the reply under the right comment and waits for your go. Replies stay one at a time, never a loop.
Q: Does it include likes on comments?
A: Each comment carries its upvote count. Who liked the post itself comes from a separate likes tool.
