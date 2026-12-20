---
title: "First DM to a Skool member, drafted with AI: start_dm"
description: "start_dm opens a new Skool chat with one member and sends your approved first message. A few per day at most, it's the riskiest action on Skool."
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

A first message to a stranger is the riskiest thing an account can do on Skool. It's exactly what spammers do, and Skool has a limit for new conversations. That's why this tool is built to be slow: one person per call, a draft every time, and when Skool says "limit reached" catknows stops and tells you to try again tomorrow.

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
- A few per day, never in bulk. Not in a loop, not on a schedule, not for "everyone who joined this week".
- If Skool's limit for new conversations is reached (HTTP 429), nothing was sent. Stop for today. Don't retry with this person or anyone else.
- You must share a community with the person, and you name that community.
- The draft also carries a short "not verified" note, because first contact through this tool hasn't been run live yet. Your AI should show it to you.

## faq
Q: How many new DMs can I send per day?
A: I don't know Skool's exact number. Keep it to a few personal messages a day. When Skool answers with its limit, catknows stops and tells you.
Q: Can I use this for cold outreach to members of other communities?
A: Please don't. Unasked first messages look like spam to everyone, Skool included, and they put your account at risk. Use it for people who'd be glad to hear from you.
Q: What if we already have a chat?
A: Then the message goes into that chat and `new_conversation` is false. Nothing breaks.
