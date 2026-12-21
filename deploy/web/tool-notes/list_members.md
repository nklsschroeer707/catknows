---
title: "Skool MCP list_members: export members with AI"
description: "list_members hands your AI the member list of a Skool community: points, level, last active, and for admins who pays, who cancels and whose card failed."
h1: list_members, your Skool member list inside the AI chat
related: search_members, get_member_invoices, get_member_course_progress, pull_to_vault
---

## params
- community_slug: Which community. It's the part after skool.com/ in the address bar.
- limit: How many members you want back. One call stops at 200.
- raw: Skool's own unmodified JSON instead of the tidy records. Big, at most 30 per call.
- lifecycle: Which members: active, cancelling, churned or banned. Empty is Skool's normal view.
- sort: Order of the list: newest, last_active or most_points.
- filters: Flags separated by commas, all must match: admins, online, trials, monthly, annual, one_time, free.
- tiers: Tier names separated by commas, any of them matches (standard, premium, vip).
- course_ids: Course ids separated by commas (from get_classroom). Members must match all of them.
- offset: Where to continue when the last answer said there are more.
- levels: Levels 1 to 9 separated by commas, for example 1,2.
- inactive_days: Only members who haven't been active for at least this many days. 365 finds everyone who went quiet a year ago.

## why
`list_members` is the tool your AI uses when you ask anything about the people in your Skool community. Who joined last week, who went quiet, who is on premium, whose payment bounced. It reads the same member list you see on the Members tab, just without you scrolling through it for twenty minutes.

Exporting members to a spreadsheet and squinting at it is fine once. Doing it every day is a punishment. I'd rather ask Claude "who joined since Monday and hasn't posted yet?" and get a short list I can do something with.

If you're an admin you see more: each record carries the payment side too (tier, whether they pay, `payment_failed`, `cancelling`, paid until, lifetime value). So "whose card failed this month?" is one sentence instead of a trip through the billing screens.

## ask
- "Who joined my community in the last 7 days? Just names and when."
- "List everyone on level 1 or 2 who was active this week."
- "Whose payment failed? Sort by lifetime value."
- "Show me the members who are cancelling, newest first."
- "Who hasn't been active for a year? Names and last active date."
- "Export all premium members as a table with points and last active date."

## example
Ask "who joined this week and is still on level 1?" and the answer looks roughly like this. The names are made up for this page, they are not real members.

| Name | Level | Points | Last active |
|---|---|---|---|
| Example Ella Sample | 1 | 3 | today |
| Example Tom Placeholder | 1 | 0 | 4 days ago |
| Example Mia Testcase | 1 | 1 | yesterday |

Your AI usually adds a line of its own, something like "Tom hasn't been back since he joined, maybe a welcome DM?". That part is the AI thinking, the table is what the tool returned.

## limits
- One call gives at most 200 members. When there are more, the last entry says so (`limit_capped` with `next_offset`) and your AI calls again. You don't need to do anything, but a big community takes a few calls.
- As a regular member Skool only shows you the first page of the list. catknows respects that on purpose, a higher `limit` won't help. Moderators, admins and owners get every page.
- If Skool stops serving pages halfway, the last entry says `incomplete`. Then the list is not the whole community, and a good AI tells you so.
- There are no e-mail addresses in these records. Members' names and activity are still personal data, so treat the export like you would treat a customer list.
- Filters combine with AND. "Annual OR free" means two calls, which your AI merges.

## faq
Q: Can I export my Skool members to a CSV with this?
A: Yes, ask your AI for a table or a CSV and it builds one from what `list_members` returns. E-mail addresses are not included, the tool never hands them out.
Q: Why do I only get some of the members?
A: Either the community has more than 200 and your AI has to page through, or you're a regular member there. Skool only gives regular members the first page, and catknows doesn't work around that.
Q: Does it work for communities I don't own?
A: Yes, for any community you're a member of. You just see less: no payment data, and only the first page of members.
