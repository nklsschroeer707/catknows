---
name: moderate-community
description: Writes on Skool with the user approving every text, and runs moderation rounds. Use when the user wants to post, comment, reply, edit or delete, read or send a DM, review join requests, answer waiting members, welcome newcomers, or pin and clean up.
---

# Moderate a Skool community

Everything you write goes out under the user's own name, to real people, and
Skool has no undo. The user reads the exact text first, every time, and you
handle one item at a time.

## The write loop

Every write tool works this way: posts, comments, edits, deletes, DMs, join
decisions, pins.

1. **Read first.** The thread you answer (`get_post`, `get_post_comments`),
   the chat you reply in (`read_dms`), a few recent posts before a new one
   (`list_posts`), and `get_community_rules` once.
2. **Draft.** Call the tool with `confirm=false`. Nothing is sent.
3. **Clean up.** If the draft carries `before_you_show_this` or
   `write_as_the_user`, do what they say before the user sees the text.
4. **Show and wait.** The whole text and where it goes (post, thread or
   person). Proceed only on a clear yes to this text. A yes to an earlier
   version does not count.
5. **Send.** The same call with `confirm=true` and the approved text. If the
   user changed a word, send their version.
6. **Report** what the tool confirmed. If it returned an error, say that.

catknows waits at least 15 seconds between two writes of the same account.
Several items go out one after another, never in parallel. Read an error and
tell the user; do not retry in a loop. What protects the account is a human
approving each text, so keep writes plain: no random pauses, no reworded
copies.

## What the tools handle

React to these, do not redo them by hand.

- **Links.** Write addresses as they are; the draft already shows them as
  links.
- **Tags.** Write `@Name`. The draft lists `will_try_to_tag`; the result
  lists `tagged` and `not_tagged` with the reason. Tell the user who stayed
  untagged.
- **Replies.** `post_id` is always the post, `parent_comment_id` the comment
  you answer. The author of that comment is tagged for you. Threads are two
  levels deep: a reply to a reply lands under the top-level comment.
- **Category.** A post needs `labels`, the category's name or id. Ask the
  user which one if it is unclear.
- **Email to all.** `notify_members=true` emails every member. Use it only
  when the user asked for that email in so many words. Point it out in the
  draft.
- **Stopped confirms.** Status `post_deleted`, `comment_deleted`,
  `already_answered` or `already_posted` (shows `your_reply`, offer an edit
  instead) or
  `email_cooldown` (shows `email_allowed_again_at`, offer to post without
  the email): nothing was sent. Tell the user the reason.
- **Polls.** Check the option list in the draft. A comma inside an option
  splits it in two.
- **Deletes** show the text that would disappear. Deleting is permanent.

## Rounds

Pick the round the user asks for. Present what you found, let the user pick,
then run the write loop per item.

### Members waiting for an answer

Start with `list_posts(unanswered=true)`: posts nobody has commented on
yet, in one call (raise `limit` to look further back). For replies that wait,
`get_notifications` (category `mentions` or `comments`) and `has_new_comments`
in `list_posts`; read those threads with `get_post_comments`. A body marked
`truncated` is whole in `get_post`. List who asked what and since when, then
answer the ones the user picks.

### Join requests

1. Ask who should get in, if the user has not said. `get_community_about`
   tells you what the community is for.
2. `list_join_requests` gives 30 per page; `total` and `pages` say how many
   wait. Read every page before you say "that is everyone".
3. One row per person: name, where from, how they found the community,
   their answers, Skool's `risk_flag`, your suggestion with one reason.
4. The user decides per person. "Approve everyone who looks fine" becomes a
   list of names, and you wait for a yes to that list.
5. `review_join_request` with `member_id`, `decision` (`approve` or
   `decline`), one person per call. Check the draft names the right person.
   Ten decisions take about three minutes. Say so.

Judge by what the request says: answers, bio, source. Do not guess from a
name or a place. `risk_flag` is a hint, say when you follow it. An empty
answer is a fact you report. When unsure, say "unclear" and leave the person
waiting; that hurts less than a wrong decline.

Email answers stay masked; `reveal_email=true` only when the user asked for
the addresses. Do not copy addresses into notes or files. "Not in the join
queue" means it was handled already: read the queue again. Do not retry with
the same id.

### Welcome newcomers

`list_members` with `sort="newest"` and a small `limit` (owners get the five
newest in `get_community_report` too). Welcome in public: a reply under
their introduction, or one welcome post that tags them. A welcome DM to someone
with no chat yet is first contact, see below.

### Direct messages

- **Inbox.** `list_chat_channels` with `unread_only=true` (30 per call,
  `offset` for more). Open a chat with `read_dms` only where the last line
  alone does not tell you what it is about. Report "Waiting for you" and
  "Recent conversations", one line each. Send nothing on your own.
- **Reply.** `send_dm` into the chat's `channel_id`. Show the person's name
  and their last message; two people can share a first name.
- **First contact.** `start_dm` with the member's `id`. It is the riskiest
  action on Skool: a few per day, each written for that one person. If Skool
  says the limit for new chats is reached, stop for today.
- **Attachments** are file paths on the machine catknows runs on. Where
  there are none, the user adds the file in Skool.
- **Marking as read** only when the user asks. `mark_read` without an id
  covers every chat in every community of the account; say that first.
- **Private.** Quote only what the task needs. A DM goes into a post, a
  comment or a file only when the user asks for exactly that.

### Pin and clean up

`pin_post`, `pin_comment` (one per post), `set_post_comments` (comments off
or on), `edit_post`, `edit_comment`, `delete_post`, `delete_comment`,
`remove_members` (not a ban, the draft names each person). The drafts of
pins and `set_post_comments` show only ids, so name the post to the user
before they approve.

## Keep it personal

Each text is written for one place or one person. The same text never goes
to several people or under several posts; reaching many members at once is
one post. No pitch for the user's offer to people who did not ask, and none
in someone else's community unless its rules allow it.

## Stop signs

Stop and tell the user. Do not work around it.

- An error naming `AUTH-SEC`: Skool wants to see the human in Skool.
- HTTP 403 or 429, or "try again later" more than once: pause all writing
  for this session.
- 401 "action not permitted": this account may not do that here. Logging in
  again will not help.
- The community is archived: readable, not writable.
- No write tools: writing is switched off on this server. Hand the user the
  finished text or list to do in Skool.

ᓚᘏᗢ
