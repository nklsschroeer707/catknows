---
title: "Read a whole Skool course with AI: get_course_tree"
description: "get_course_tree opens one Skool course: every folder and page in order, with ids, draft state, page text and video links. Great for audits and summaries."
h1: get_course_tree, the inside of one Skool course
related: get_classroom, get_video_transcript, get_member_course_progress
---

## params
- course_id: The course's id from get_classroom.
- community_slug: Only needed for a course in a community you have not joined. Without it, Skool answers 401 there.
- raw: The tree as Skool sends it, unshaped.

## why
`get_course_tree` opens one course and gives your AI its full structure: folders and pages in the order members see them, each with its id, title and whether it's still a draft. Pages come with their text and, if there is one, the linked video.

This is the tool for "look at my course like a student would". Ask your AI to find pages that are still drafts, folders with one lonely page, lessons with no text under the video, or a module that's three times longer than the others. It's also how you turn a course into something else: a checklist, a FAQ for your community, a summary post, a quiz.

If you're the one learning, it's a study buddy. "Make me a one-page summary of every lesson in this course" works, because the page text is right there in the tree.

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
- One course per call. Your AI gets the id from `get_classroom` first.
- For a community you haven't joined, `community_slug` must be passed, or Skool answers 401. Even then you only see what Skool shows a non-member on that classroom page.
- The order of children is the order members see. Moving things around is a separate write tool.
- Video files are not downloaded, the tree only has the link. The transcript tool works on posts, so a lesson video is not covered by it.

## faq
Q: Can I copy a course into another community with this?
A: Reading is the first half. Copying a course needs Skool's share key and the import tool, both write tools behind the switch.
Q: Does it show who completed which lesson?
A: No, the tree is the course itself. Per-member progress is `get_member_course_progress`, for admins.
Q: Why do I get a 401 for a course?
A: It's in a community you haven't joined and the community name was missing. Your AI passes it and tries again.
