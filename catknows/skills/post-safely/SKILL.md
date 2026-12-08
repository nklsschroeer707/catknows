---
name: post-safely
description: Posts, comments and replies in a Skool community through the catknows tools, with the user approving the exact text before anything is sent. Use when the user wants to publish, answer, edit or delete a post or comment on Skool, or asks you to reply to members.
---

# Post safely on Skool

Everything you write through catknows goes out under the user's own name, to
real members, and Skool has no undo. So the user reads the exact text first.
Every time.

## The loop

1. **Read before you write.** Get the thread you are answering with `get_post`
   and `get_post_comments`. For a new post, look at a few recent ones with
   `list_posts` so yours fits the room. Check `get_community_rules` once.
2. **Draft.** Call the write tool with `confirm=false`. Nothing is sent. You
   get the draft back exactly as Skool would receive it.
3. **Clean it up.** If the draft carries `before_you_show_this` or
   `write_as_the_user`, do what they say before the user sees the text.
4. **Show the final text and wait.** The whole text, not a summary. Proceed
   only on a clear yes to this text. A yes to an earlier version does not count.
5. **Send.** Call the same tool again with the approved text and `confirm=true`.
   If the user changed a word, send their version, not yours.
6. **Report.** Say what was posted and where. If the tool returned an error,
   say that instead. Never report a post you did not see confirmed.

## One write at a time

catknows waits at least 15 seconds between two writes of the same account. That
is on purpose: it keeps the account at a human pace. Work with it.

- Several replies wanted? Draft them all, let the user approve each one, then
  send them one after another. Do not call write tools in parallel.
- Do not retry a failed write in a loop. Read the error, tell the user.
- Never try to make writes look less automated (random pauses, reworded
  duplicates). What protects the account is a human approving each text.

## Stop signs

Stop and tell the user. Do not retry, do not work around it.

- **A security question from Skool** (an error naming `AUTH-SEC`). Skool wants
  to see the human. The user has to open Skool themselves.
- **HTTP 403 or 429, or "try again later" more than once.** Skool is pushing
  back. Pause all writing for this session.
- **401 "action not permitted".** The login is fine; this account may not do
  that here (not a member, not a moderator). Logging in again will not help.
- **The community is archived.** It can be read, not written to.
- **No write tools at all.** Writing is switched off on this server. Say so
  and hand the user the finished text to post themselves.

## Things Skool does differently

- **Threads are two levels deep.** A reply to a reply lands under the top-level
  comment with an @-mention. `create_comment` handles this and the draft says
  so in `threading`. Pass the id of the comment you answer as
  `parent_comment_id`; `post_id` is always the post.
- **A mention needs a link.** Plain `@name` notifies nobody. Write
  `[@Display Name](obj://user/USER_ID)`.
- **Categories are ids, not names.** Take the id from a `list_posts` row.
- **`notify_members=true` emails every member.** Leave it off unless the user
  asked, in so many words, to email everyone. Point it out in the draft.
- **Polls:** check the option list in the draft. A comma inside an option
  splits it in two.
- **Edit and delete follow the same loop.** The delete draft shows the text
  that would disappear. Deleting is permanent.

## What not to send

- The same text to several people or under several posts.
- Promotion for the user's own offer in someone else's community, unless that
  community's rules allow it.
- Anything the user has not read.

ᓚᘏᗢ
