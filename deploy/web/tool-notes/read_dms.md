---
title: "Read and summarise Skool DMs with Claude: read_dms"
description: "read_dms loads the messages of one Skool chat, oldest to newest, with files. Ask your AI what you promised someone or what a long chat was about."
h1: read_dms, catching up on one Skool conversation
related: list_chat_channels, send_dm, start_dm, search_members
---

## params
- channel_id: The chat's id from list_chat_channels.
- count: How many of the most recent messages you want. More than 50 is fine, catknows walks back for you.
- raw: Skool's messages exactly as sent, instead of the tidy records.

## why
`read_dms` loads the messages of one Skool chat: who wrote what, when, plus file names and links of anything attached. Newest last, so it reads like the conversation itself.

Why you'd want your AI to read a DM instead of you: long chats with members you coach, where you forgot what you promised three weeks ago. "What did I tell Example Ella about the replay, and did I send it?" is a question that is hard to answer by scrolling late at night. Your AI can, and it quotes the message.

It's also the step before writing back. If you want help with a reply, the AI should know the conversation first. Read, then draft, then you decide.

## ask
- "Read my chat with Ella and tell me what she's asking for."
- "What did I promise Tom in our DMs last month?"
- "Summarise the last 100 messages with Example Mia in five bullet points."
- "Did anyone send me a PDF in DMs this week? Check my unread chats."

## example
For an invented chat, the summary might be:

| When | From | Message |
|---|---|---|
| Mon 9:12 | Example Ella Sample | Can I get the replay of Thursday's call? |
| Mon 9:40 | me | Sure, sending it tonight |
| Wed 8:03 | Example Ella Sample | Still waiting for the link :) |

Your AI would add: "You promised the replay on Monday and haven't sent it." Ouch, but useful.

## limits
- One chat per call, by its id. Your AI finds the id in `list_chat_channels` when you name the person.
- Skool hands out 50 messages per request. Ask for more and catknows walks back through the history in steps, which takes a few seconds longer.
- With unread messages, catknows also walks forward from where you last read, so the unread ones aren't skipped.
- Reading through catknows is reading. It doesn't send anything. Whether Skool counts it as "seen" is not something I've measured, so don't rely on it either way.
- DMs are private. Use what you read for that conversation, don't feed someone's messages into a public post.

## faq
Q: Can it read every DM I ever got?
A: Every chat your account has, one chat at a time. Ask for a bigger `count` to go further back in one chat.
Q: Can my AI answer the message for me?
A: It can draft an answer, and with the write switch on, send it after you approved the text. That's `send_dm`.
