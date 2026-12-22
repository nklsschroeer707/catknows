---
title: "Read a whole Skool course with AI: get_course_tree"
description: "get_course_tree opens one Skool course: every folder and page in order, with ids, draft state, page text and video links. Great for audits and summaries."
h1: get_course_tree, the inside of one Skool course
related: get_classroom, get_video_transcript, get_member_course_progress
---

## params
- course_id: The course's id from get_classroom, or its title (then with community_slug).
- community_slug: Needed for a course in a community you have not joined (without it, Skool answers 401 there), for a course named by its title and for lesson transcripts.
- pages: Read the lessons as plain text instead of the tree: "all", a range like "1-10", or a folder id.

## why
`get_course_tree` opens one course and gives your AI its full structure: folders and pages in the order members see them, each with its id, title and whether it's still a draft. Pages come with their text and, if there is one, the linked video.

This is the tool for "look at my course like a student would". Ask your AI to find pages that are still drafts, folders with one lonely page, lessons with no text under the video, or a module that's three times longer than the others. It's also how you turn a course into something else: a checklist, a FAQ for your community, a summary post, a quiz.

If you're the one learning, it's a study buddy. With `pages="all"` the lessons come in order as plain text, and lesson videos uploaded to Skool come with their transcript. "Make me a one-page summary of every lesson in this course" then works in one or two calls.

## ask
- "Open my 'Start here' course and list every page that's still a draft."
- "Which lessons in the sprint course have a video but no text?"
- "Turn the course structure into a checklist I can pin in the community."
- "Summarise each lesson of this course in two sentences."

## example
An invented course, as your AI might lay it out:

| Order | Type | Title | Draft |
|---|---|---|---|
| 1 | folder | Week 1 (example) | no |
| 1.1 | page | Welcome and setup (example) | no |
| 1.2 | page | Your first win (example) | yes |
| 2 | folder | Week 2 (example) | no |
| 2.1 | page | Find your niche (example) | no |

Pages also carry `content` (the lesson text) and `video_link` when there is a video. The real answer is a nested tree, the table is your AI's flat view of it.

## limits
- One course per call. Your AI gets the id from `get_classroom`, or names the course by its title.
- For a community you haven't joined, `community_slug` must be passed, or Skool answers 401. Even then you only see what Skool shows a non-member on that classroom page.
- The order of children is the order members see. Moving things around is a separate write tool.
- Video files are not downloaded. Transcripts come only for videos uploaded to Skool and only when reading with `pages`; YouTube, Loom or Vimeo videos are marked, not read.
- One answer holds about 60,000 characters and at most 8 transcripts. `next` says which pages follow, and your AI asks for them.

## faq
Q: Can I copy a course into another community with this?
A: Reading is the first half. Copying a course needs Skool's share key and the import tool, both write tools behind the switch.
Q: Does it show who completed which lesson?
A: No, the tree is the course itself. Per-member progress is `get_member_course_progress`, for admins.
Q: Why do I get a 401 for a course?
A: It's in a community you haven't joined and the community name was missing. Your AI passes it and tries again.
