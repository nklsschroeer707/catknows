---
title: "List Skool courses with AI: the get_classroom tool"
description: "get_classroom returns the course tiles of a Skool classroom: title, description, module count, access, privacy and draft state, ready for your AI."
h1: get_classroom, what's in a Skool classroom
related: get_course_tree, get_video_transcript, get_member_course_progress
---

## params
- community_slug: The community whose classroom you want, from skool.com/....
- offset: Where to continue when a classroom has more than 100 courses. The answer names the number as `next_offset`.

## why
`get_classroom` lists the courses in a community's Classroom tab. Per course: its id, title, a short description (first 300 characters), the number of modules, whether the connected account has access, who can open it in words (open to all members, from level 3, Premium and up) and whether it's still a draft.

For your own community this is the inventory check. "Which courses are still drafts?", "Which ones are locked behind a level nobody reaches?", "Write me a one-line summary of every course for the welcome post." Your AI gets the list and does the boring part.

For communities you're in as a member it's a reading list: "What's in this classroom and where should I start, given I'm a beginner?" And it's always the first step before going deeper, because the course id it returns is what `get_course_tree` needs to open a course and read its pages.

## ask
- "What courses are in my classroom, and which are still drafts?"
- "Which courses in skool.com/example-community can I open?"
- "Write a short overview of every course for my welcome post."
- "Which course is locked behind a level, and which level?"

## example
For an invented classroom:

| Course | Modules | Your access | Who can open it | Draft |
|---|---|---|---|---|
| Start here (example) | 3 | yes | open to all members | no |
| The 30 day sprint (example) | 5 | yes | from level 3 | no |
| VIP deep dive (example) | 4 | no | VIP only | no |
| Spring bootcamp (example) | 2 | yes | open to all members | yes |

Each row also carries the course id and a description, which your AI can summarise or use for the next step.

## limits
- This is the course list only. Folders, pages and lesson text are inside each course, read with `get_course_tree`.
- Descriptions are cut at 300 characters to keep the answer small.
- One answer holds up to 100 courses. If there are more, it says so and your AI asks for the rest. catknows reads at most 300 courses of one classroom and tells you when it stopped there.
- `has_access` is about the account you connected. It can say yes while your members are still locked out, so ask about `access` when you want to know what they can open. Purchase and time unlock are named, but catknows has not tested them on a real course.
- What you see depends on your account. As a member you see what the classroom shows you, including courses you can't open, marked as no access.

## faq
Q: Can it see courses I don't have access to?
A: It lists them, like Skool shows the locked tile, with access set to no. It can't open what your account can't open.
Q: How do I read the lessons inside a course?
A: Ask your AI to open the course. It takes the id from this list and calls `get_course_tree`, which has every folder and page.
