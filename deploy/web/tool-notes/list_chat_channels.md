---
title: "Skool DM inbox in your AI: list_chat_channels"
description: "list_chat_channels shows your Skool chats with participants, last message and read receipts. Ask your AI who is waiting for an answer from you."
h1: list_chat_channels, your Skool inbox at a glance
related: read_dms, send_dm, start_dm
---

## params
- offset: How many chats to skip, to look further back.
- limit: How many chats per call. Skool refuses more than 30.
- unread_only: Only chats with unread messages. Nothing unread gives an empty list.

## why
`list_chat_channels` lists your Skool DMs: who each chat is with, the last message, and whether there's something unread. Every chat also gets a small read receipt: who wrote last, and if it was you, whether they've read it yet.

That read receipt is the reason I like this tool. "Which DMs are waiting for an answer from me?" is a question the Skool chat window makes you answer by clicking through every conversation. Your AI just checks who wrote last and hands you the list. The reverse works too: "who did I message this week and never read my message?" tells you where a follow-up makes sense and where it would be pushy.

It's also the first step for everything else in DMs. Reading a conversation or answering in it needs the chat's id, and that id comes from here.

## ask
- "Do I have unread DMs on Skool? Who from?"
- "Which chats are waiting for a reply from me?"
- "Who hasn't read my last message yet?"
- "Show me my 10 most recent Skool conversations."

## example
"Who's waiting for an answer?" might look like this. The people are invented for this page.

| Chat with | Last message from | Read by them | Last message |
|---|---|---|---|
| Example Ella Sample | them | n/a | "Quick question about the replay..." |
| Example Tom Placeholder | me | yes | "See you Thursday :)" |
| Example Mia Testcase | me | no | "Here's the link we talked about" |

Ella needs an answer from you. Tom read yours. Mia hasn't opened it yet.

## limits
- At most 30 chats per call, that's Skool's limit. Your AI pages back with `offset` for older ones.
- `read_by_recipient` only says something when your message is the last one. When they wrote last it's empty, there's nothing of yours to read.
- The read time (`read_at_latest`) is the moment they read it or a bit later, not always the exact second.
- The last message is shown with its first 200 characters. The whole conversation comes from `read_dms`.
- Listing only reads, it sends nothing.
- Chats are always live, they're not cached like other reads.

## faq
Q: Can it read the messages too?
A: This tool lists the chats. The messages themselves come from `read_dms`, which takes a chat id from this list.
Q: Can I see if someone read my DM?
A: Yes, when your message is the last one in the chat. The read receipt says true or false.
Q: Does it work in every community at once?
A: Yes. Skool chats belong to your account, so you get all of them in one list.
