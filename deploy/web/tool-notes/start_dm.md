---
title: "First DM to a Skool member, drafted with AI: start_dm"
description: "start_dm opens a new Skool chat with one member and sends your approved first message. Skool allows 10 new chats a week, so pick them well."
h1: start_dm, the first message to someone new
related: send_dm, search_members, list_members, review_join_request
---

## params
- community_slug: A community you and the member are both in, from its skool.com address.
- user_id: The member's id from list_members or search_members.
- content: The first message. Required, an empty one is refused.
- confirm: false sends nothing and opens nothing. true opens the chat and sends, after you approved.

## why
`start_dm` writes to a member you have no chat with yet. It opens the conversation and sends your first message, as you. If a chat already exists, the message simply goes there.

When I'd use it: a new member introduced themselves and mentioned something you can genuinely help with. Or someone did great in a challenge and deserves a personal "that was awesome". Your AI looks the person up, drafts a message that refers to what they wrote, and you approve it word by word.

A first message to a stranger is the riskiest thing an account can do on Skool. It's exactly what spammers do, and Skool allows 10 new chats a week. That's why this tool is built to be slow: one person per call and a draft every time. When Skool says the limit is reached, catknows stops and tells you. Then open no more new chats for now. The chats you already have keep working.

## ask
- "Example Jonas introduced himself yesterday and asked about pricing. Draft a short personal hello."
- "Write to the member who won this week's challenge and congratulate her. Show me first."
- "Find Priya and start a chat: I'd like to feature her post in the newsletter."

## example
The draft for an invented member:

| Field | Draft |
|---|---|
| status | draft, nothing was sent |
| community | my-community |
| to | Example Jonas Sample (user id from the member list) |
| text | Hey Jonas, saw your intro about the bakery, love it :) the pricing module is in the classroom, want me to point you to the right lesson? |

The table is simplified for reading: the real draft is called `would_send`, names the person by `user_id` and has more fields. After your yes, the real call comes back with the new chat's id and `new_conversation: true`.

## limits
- Needs the write switch (`CATKNOWS_ALLOW_WRITE=1`).
- Skool allows 10 new chats a week. Never in bulk, not in a loop, not on a schedule, not for "everyone who joined this week".
- If that limit is reached (HTTP 429), nothing was sent. Don't open a new chat with this person or anyone else for now. Chats you already have go on, with [`send_dm`](/tools/send-dm).
- You must share a community with the person, and you name that community.
- The draft also carries a short "not verified" note, because first contact through this tool hasn't been run live yet. Your AI should show it to you.

## faq
Q: How many new chats can I start on Skool?
A: Skool allows 10 new chats a week. That number comes from Skool's own page. Once it's reached, catknows stops and tells you, and you can still write in the chats you already have.
Q: Can I use this for cold outreach to members of other communities?
A: Please don't. Unasked first messages look like spam to everyone, Skool included, and they put your account at risk. Use it for people who'd be glad to hear from you.
Q: What if we already have a chat?
A: Then the message goes into that chat and `new_conversation` is false. Nothing breaks.
