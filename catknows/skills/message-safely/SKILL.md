---
name: message-safely
description: Reads the user's Skool direct messages and writes replies through the catknows tools, with the user approving the exact text and the recipient before anything is sent. Use when the user asks what is in their inbox, who wrote to them, or wants to answer or send a direct message on Skool.
---

# Message safely on Skool

A direct message goes to one real person, under the user's own name, and
cannot be taken back. So the user sees who gets it and the exact words
first. Every time.

## Check the inbox

1. `list_chat_channels` with `unread_only=true` shows who is waiting. One
   call returns at most 30 chats, use `offset` for more.
2. Open a chat with `read_dms` only where the last line alone does not tell
   you what it is about. `count` is how many of the latest messages you get,
   newest last. There are no pages, ask for the window you need.
3. Answer in two parts: **Waiting for you** (who, last line, when) and
   **Recent conversations** (one line each). Mark what clearly needs an
   answer. Send nothing on your own.

## Reply

1. **Find the chat.** The channel id comes from `list_chat_channels`.
   `send_dm` writes into an existing chat only. No chat with that person
   yet? Then the user starts it in Skool, you cannot.
2. **Make sure it is the right person.** Show the name and the last message
   of that chat. Two people can share a first name.
3. **Draft.** `send_dm` with `confirm=false`. Nothing is sent. You get the
   message back as it would go out.
4. **Clean it up.** If the draft carries `before_you_show_this` or
   `write_as_the_user`, do what they say before the user sees the text.
5. **Show the final text and wait.** The whole text and the recipient.
   Proceed only on a clear yes to this text. A yes to an earlier version
   does not count.
6. **Send.** The same call with the approved text and `confirm=true`. If
   the user changed a word, send their version.
7. **Report** who got what. If the tool returned an error, say that
   instead.

## One message, one person

- catknows waits at least 15 seconds between two writes of the same account.
  Several replies go out one after another, never in parallel.
- Never send the same text to several people. That is how accounts get
  flagged, and how people stop reading. If the user wants to reach many
  members at once, that is a post, not a row of messages.
- No cold pitches for the user's offer to people who did not ask.
- Do not retry a failed send in a loop. Read the error, tell the user.

## Files

`attachments` takes file paths on the machine catknows runs on. The draft
only lists them, the upload happens on send. On the hosted service there
are no attachments: send the text and let the user add the file in Skool.

## Marking as read

`mark_chat_read` and `mark_all_chats_read` change what looks unread. Use
them only when the user asks. `mark_all_chats_read` hits every chat in
every community of the account, say that in plain words before you confirm.

## Messages are private

Quote only what the task needs. Do not copy a private message into a post,
a comment or a file unless the user asks for exactly that.

## Stop signs

Stop and tell the user. Do not retry, do not work around it.

- An error naming `AUTH-SEC`: Skool wants to see the human.
- HTTP 403 or 429: Skool is pushing back. Pause all writing for this session.
- No `send_dm` tool: writing is switched off on this server. Hand the user
  the finished text to send themselves.

ᓚᘏᗢ
