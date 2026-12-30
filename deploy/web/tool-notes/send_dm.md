---
title: "Reply to Skool DMs with AI help, one by one: send_dm"
description: "send_dm sends a real Skool DM into an existing chat, with a draft for you first. For personal replies with AI help, not for mass messaging."
h1: send_dm, answering a Skool chat with your AI
related: read_dms, list_chat_channels, start_dm, list_members
---

## params
- channel_id: The chat to write into. The id comes from list_chat_channels.
- content: The message text, exactly as it should arrive.
- attachments: Paths of files on the computer catknows runs on (images, PDFs, GIFs), separated by commas. Uploaded when the message is sent, not with the draft.
- confirm: false returns a preview and sends nothing. true sends it, once you approved the text.

## why
`send_dm` sends a direct message into a Skool chat that already exists. Your AI writes a draft, you read it, change it, say yes, and it goes out, as you.

The good use is boring in the best way: you're behind on replies. Your AI reads the chat with `read_dms`, suggests an answer to what the person asked, and you fix the tone before it's sent. You get through the pile faster, and the replies are still yours. Attachments work too, so "send Ella the replay PDF" is one sentence.

The bad use is the one I won't help with: blasting the same message to two hundred members. It's rude, it looks like a bot, and it's how accounts get into trouble. Keep it slow and personal. One person, one message that's really meant for them.

## ask
- "Read my chat with Ella and draft a reply that answers her question about the replay."
- "Send Tom: 'See you Thursday :)'. Show me the draft first."
- "Reply to Mia with the PDF from my desktop and a short thank you."
- "Make the draft warmer and shorter, then send it."

## example
The first call is only a preview. For an invented chat it could look like this:

| Field | Preview |
|---|---|
| status | draft, nothing was sent |
| chat | Example Ella Sample |
| text | Hey Ella :) here's the replay from Thursday, sorry it took a while! |
| attachments | replay-notes.pdf, 240 KB |

The table is simplified for reading: the real preview is called `would_send` and names the chat by its `channel_id`, with more fields. After your yes, the same call runs with `confirm=true` and the answer says `sent`.

## limits
- Needs the write switch (`CATKNOWS_ALLOW_WRITE=1`).
- Draft first. The first call sends nothing, and the server refuses to send before that draft exists. Your AI is told to wait for your yes on the exact text. It is your AI app that asks you, so keep its approval prompt on.
- Only into chats that exist already. A first message to someone you've never written with is `start_dm`, which is a lot more careful.
- Files are paths on the machine catknows runs on. On the hosted server that's not your laptop.
- No mass messaging. Not in a loop, not on a schedule, not "the same text to everyone on level 1". Slow and personal is the only way I'd use it.

## faq
Q: Can I send a DM to all my members at once?
A: No. catknows has no bulk send, and I won't build one. Write to people one at a time.
Q: Does the message come from me or from a bot?
A: From your account, through the same call Skool's chat window uses. The exact text is in the draft you see first.
Q: Can I attach a file?
A: Yes, any file on the computer catknows runs on. The preview lists name, type and size, and the upload happens when the message is sent.
