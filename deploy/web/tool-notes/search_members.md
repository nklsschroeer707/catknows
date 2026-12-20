---
title: "Find a Skool member by name: search_members"
description: "search_members uses Skool's @mention search so your AI finds one person fast: handle, id, points and level. At most 7 hits, no contact data."
h1: search_members, finding one person in a big Skool community
related: list_members, start_dm, get_member_course_progress
---

## params
- community_slug: The community to search in, as in skool.com/your-community.
- query: The name or part of it. Required, an empty search is refused.
- limit: 1 to 7. Only makes the answer shorter, Skool never sends more than 7.
- raw: Skool's records as sent, with secrets and e-mail keys removed.

## why
`search_members` answers the small question "who is that?" without loading the whole member list. You type an @ in a Skool comment, a little box pops up with names. That box is exactly what this tool asks.

A typical case: somebody writes "Sarah from the Tuesday call said..." and I have no idea which of the four Sarahs in the community that is. Or I want to send a DM, check course progress, look at someone's points. All of those need the person's handle or id first, and scrolling 2,000 members for it is silly.

So your AI calls `search_members` with the name, gets up to seven hits with handle, id, points and level, and picks the right one with you. It's the usual first step before anything that's about one person.

## ask
- "Who is Sarah in my community? I need her handle."
- "Find the member called Jonas and tell me his level and points."
- "Is there anyone named Priya in skool.com/my-community?"
- "Look up Marc and then show me his course progress."

## example
Ask "find Sarah in my community" and you might get this back. These are invented example people, not real members.

| Name | Handle | Level | Points |
|---|---|---|---|
| Example Sarah Sample | @sarah-sample-1234 | 4 | 112 |
| Example Sarah Placeholder | @sarah-placeholder | 1 | 2 |

Then your AI asks you which Sarah you meant, or guesses from context ("the one on level 4 is the active one").

## limits
- Never more than 7 hits, and there is no next page. If the person you want isn't in there, make the name more specific (first and last name) instead of asking for more.
- It searches names. To also search bios or get the membership id that some admin actions need, your AI uses Skool's community search instead.
- No e-mail or other contact data comes back, ever.
- Names and bios are personal data. Use the result for the task you're doing, don't build a collection out of it.

## faq
Q: Why only 7 results?
A: That's what Skool's own @mention box shows, and catknows sends exactly the request that box sends. Asking for more just gets lowered to 7.
Q: What's the difference to list_members?
A: `list_members` walks the whole list and can filter by level, tier or activity. `search_members` finds one name fast. Your AI picks the right one depending on what you ask.
Q: Can I get someone's e-mail address this way?
A: No. The tool removes e-mail keys before the answer reaches your AI.
