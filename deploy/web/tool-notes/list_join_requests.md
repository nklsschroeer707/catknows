---
title: "Skool join requests and answers, read by your AI"
description: "list_join_requests shows pending Skool applications with every answered join question, source, location and Skool's spam flag. E-mails come masked."
h1: list_join_requests, your pending applications in one view
related: review_join_request, list_members, search_members
---

## params
- community_slug: The community whose queue you want, from its skool.com address.
- query: Only requests whose name, bio or answers contain this text. Upper or lower case doesn't matter.
- page: Which page of the queue, 30 requests per page.
- reveal_email: Print e-mail addresses in full. Off by default, and it should stay off unless you really need the address.

## why
`list_join_requests` reads the queue of people waiting to get into your community. For each one: name, bio, when they applied, where from, how they found you, Skool's own spam flag, and every answer they gave to your join questions.

If you run a private community with questions at the door, you know the drill. A pile of requests on a Monday, some of them bots, some of them perfect fits, and you read every answer in a tiny box. Your AI is good at exactly this kind of reading. Ask it to sort the queue into "clearly fine", "clearly spam" and "look yourself", and you only spend your attention on the third pile.

It's also handy for questions like "how did this week's applicants find us?". The `source` field says where they came from, and a quick count across the queue tells you which channel works.

## ask
- "Who is waiting in my join queue? Summarise each answer in one line."
- "Which pending requests have Skool's spam flag?"
- "Find the applicant who mentioned 'podcast' in their answers."
- "Group this week's requests by how they found us."

## example
Asking "who's waiting?" might give a summary like this. The applicants are made up for the example.

| Name | Applied | Found us via | Spam flag | Answer in short |
|---|---|---|---|---|
| Example Alex Sample | 2 h ago | Skool network | no | runs a yoga studio, wants the course |
| Example Bo Placeholder | yesterday | direct | yes | "great group check my link" |
| Example Cleo Testcase | 3 days ago | affiliate | no | asked about the coaching tier |

E-mail answers show up masked, like `a***@example.com`.

## limits
- Only for communities you own or moderate. Everyone else gets nothing here.
- 30 requests per page. Your AI walks the pages for a big queue.
- E-mail addresses come masked on purpose. `reveal_email` prints them in full. Use it only when you want to write to an applicant, never just to "look closer".
- The text search sees what's printed. A masked address can't be found by searching for the real one.
- This tool only reads. Approving or declining is `review_join_request`, which needs the write switch.

## faq
Q: Can my AI approve the requests too?
A: Yes, with `review_join_request`, once you switch writing on. It drafts each decision and waits for your yes, one person at a time.
Q: Why are the e-mail addresses hidden?
A: Deciding on a person almost never needs their address, so catknows masks it by default. You can ask for it in full when you need to write to someone.
Q: Does reading the queue change anything for the applicant?
A: No. Reading is just reading, the request stays exactly where it is.
