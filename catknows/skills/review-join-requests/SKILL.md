---
name: review-join-requests
description: Goes through the pending join requests of a Skool community through the catknows tools and approves or declines them one person at a time, on the user's decision. Use when the user wants to see who asked to join, check applicants, or let people in or turn them away.
---

# Review join requests

Somebody asked to join and is waiting. You prepare the decision, the user
makes it. Works for communities the user owns or moderates.

## The loop

1. **Know the door policy.** Ask the user who should get in, if they have not
   said. `get_community_about` and `get_community_rules` tell you what the
   community is for.
2. **Read the queue.** `list_join_requests` returns 30 per page. `total` and
   `pages` say how many are waiting. Read every page before you say "that is
   everyone".
3. **Lay it out.** One row per person: name, where they are from, how they
   found the community, their answers to the join questions, Skool's
   `risk_flag`, and your suggestion with one short reason.
4. **Let the user decide.** Per person. "Approve everyone who looks fine" is
   not a decision yet: answer with the list of names that would mean, and
   wait for a yes to that list.
5. **Draft.** `review_join_request` with the person's `member_id`,
   `decision` (`approve` or `decline`) and `confirm=false`. Nothing changes.
   The draft shows whose request it is. Check it is the right person.
6. **Do it.** The same call with `confirm=true`. One person per call.
7. **Report.** Who is in, who was declined, who is still waiting.

## One at a time

catknows waits at least 15 seconds between two writes of the same account.
Ten decisions take about three minutes. Say so, then send them one after
another. Never in parallel.

## Judge fairly

- `risk_flag` is Skool's guess at spam. A hint, not a verdict. Say when you
  follow it and when not.
- Stick to what the request says: answers, bio, source. Do not guess from a
  name or a place.
- An empty answer is a fact you report. Whether it is a reason to decline is
  the user's call.
- If you cannot tell, say "unclear" and leave the person in the queue.
  Waiting hurts less than a wrong decline.

## Email addresses

Addresses in the answers come out masked, like `a***@example.com`. Keep it
that way. Use `reveal_email=true` only when the user asked for the addresses,
for example to write to an applicant. Never to "look closer". Do not copy
addresses into notes or files.

`query` searches names, bios and answers as printed. With the addresses
masked, searching for an address finds nothing.

## When it does not work

- **"REFUSED, not in the join queue":** the request is gone, most likely
  handled already. Read the queue again. Do not retry with the same id.
- **401 "action not permitted":** this account is neither owner nor
  moderator here. Logging in again will not help.
- **An error naming `AUTH-SEC`, or HTTP 403 or 429:** stop, tell the user,
  decide nothing more in this session.
- **No `review_join_request` tool:** writing is switched off on this server.
  Give the user your list, they click through it in Skool.

ᓚᘏᗢ
