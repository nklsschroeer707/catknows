---
title: "Approve or decline Skool join requests from your AI"
description: "review_join_request approves or declines one pending Skool application. Draft first, one person per call, refuses ids that aren't in the queue."
h1: review_join_request, letting people in (or not) from the chat
related: list_join_requests, list_members, start_dm
---

## params
- community_slug: The community the request belongs to, from its skool.com address.
- member_id: The applicant's member_id from list_join_requests.
- decision: approve or decline. Nothing else is accepted.
- confirm: false shows a draft and changes nothing. true makes the decision, after you said yes.

## why
`review_join_request` approves or declines one person in your join queue. It's the other half of `list_join_requests`: first your AI reads the queue with you, then it acts on the ones you decided.

The flow I'd use: "go through the queue, tell me who looks fine". The AI reads the answers, suggests "approve Alex and Cleo, decline the link spammer", and then drafts each decision. The draft shows who the request is from. You say yes, it sends that one decision. Then the next.

That sounds slower than a big "approve all" button, and it is a bit slower. It's on purpose. Letting a bot army into a paid community is a mess to clean up, and declining a real person by accident is worse. One person, one draft, one yes.

## ask
- "Approve Example Alex from the join queue."
- "Decline the request with the spam flag, but show me who it is first."
- "Go through the queue and approve everyone who answered all three questions. Ask me before each one."
- "Approve Cleo and send her a short welcome DM afterwards."

## example
The draft for one decision looks roughly like this (an invented applicant):

| Field | Draft |
|---|---|
| status | draft, nothing was changed |
| would_approve | Example Cleo Testcase, applied 3 days ago, no spam flag, her answers |
| next step | show this to you, wait for your yes |

After your yes the same call runs with `confirm=true` and comes back with `approved`, the member_id and the name.

## limits
- Needs the write switch (`CATKNOWS_ALLOW_WRITE=1`). Without it your AI can't even see this tool.
- One person per call. There is no "approve all", and asking your AI for one gives you many small drafts.
- Ids that aren't in the join queue right now are refused. That's a safety catch: the same Skool call would otherwise change the role of an existing member.
- Only for communities you own or moderate.

## faq
Q: Can I auto-approve everyone who applies?
A: There is no button for that. Each call takes one person and starts with a draft. Your AI app is what asks you, so leave its approval prompt on. I'd also not run it on a schedule: approving people should stay a human call.
Q: What happens if I pass the id of someone who is already a member?
A: The tool refuses it. It only accepts ids that are waiting in the join queue at that moment.
Q: Does the applicant get notified?
A: catknows sends the same request as the approve or decline button on Skool's pending page, so whatever Skool does after a click happens here too.
