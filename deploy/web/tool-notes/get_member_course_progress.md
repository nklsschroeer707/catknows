---
title: "Skool course progress per member, via MCP"
description: "get_member_course_progress shows how far one member is in each of your Skool courses: lessons done, percent, and which courses they can open."
h1: get_member_course_progress, who actually finished your course
related: list_members, get_classroom, get_course_tree, search_members
---

## params
- community_slug: Your community, the bit after skool.com/.
- member_id: The member's membership id from a list_members record (not their skool_id).

## why
`get_member_course_progress` tells you how far one member got in each course of your community. Per course: the title, whether they have access, how many lessons there are, how many they ticked off, and the percent.

This is the "did they actually watch it?" tool. Somebody asks for a refund, or complains the course didn't help, or you want to check on a coaching client before your call. Without catknows that means clicking through Skool member by member. With catknows you ask your AI and it pulls it while you're still typing your coffee order.

It also plays nicely with the member list. Your AI can take everyone who joined in the last month, check their progress one by one, and tell you who's stuck at zero percent. That's the list I'd write a friendly nudge to.

## ask
- "How far is Example Jana in my courses?"
- "Check the course progress of everyone who joined in November and tell me who is below 10 percent."
- "Has this member finished the onboarding course?"
- "Which courses does Tom have access to, and how much of each did he do?"

## example
For one made-up member, the answer reads like this:

| Course | Access | Lessons | Done | Percent |
|---|---|---|---|---|
| Start here (example) | yes | 6 | 6 | 100 |
| The 30 day sprint (example) | yes | 24 | 7 | 29 |
| VIP deep dive (example) | no | 12 | 0 | 0 |

Your AI then says something like "finished onboarding, stuck in week 2 of the sprint, has no VIP access". Course names and numbers here are invented.

## limits
- Admin only. If you're not an admin of that community, Skool answers 401 or 403 and the tool passes that on.
- One member per call. For a whole cohort your AI makes one call per person, which is fine for dozens, slow for thousands.
- It needs the `member_id` from a `list_members` record. Handle or name alone is not enough, so your AI looks the person up first.
- "Done" means lessons the member ticked off as complete. Someone who watched everything but never clicked "mark as done" shows up as not finished.

## faq
Q: Can a normal member see other people's course progress with this?
A: No. Skool only gives it to admins, and catknows only reads what your account may see.
Q: Does it show progress for all members at once?
A: No, one member per call. Ask your AI for a group and it loops through them, one request each.
