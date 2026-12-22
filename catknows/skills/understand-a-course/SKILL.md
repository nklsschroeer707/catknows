---
name: understand-a-course
description: Reads a Skool course the user has access to and turns it into a summary, answers, a quiz or a study plan. Use when the user wants to learn from, summarise, study or ask about a course in a community they belong to.
---

# Understand a course

The user is a member and wants to get the most out of a course. You read it
for them and teach it back. Nothing here changes anything on Skool.

## Find the course

1. `list_my_communities` gives the community slugs.
2. `get_classroom` lists the courses with `id`, `has_access` and
   `num_modules`. `has_access: false` means the course is locked (a level, a
   tier, or not a member yet). Tell the user; there is no way around it.

## Size it before you read

`get_course_tree` returns the whole course in one answer, every page text
included. Check `num_modules` first. For a large course (around 30 pages or
more) tell the user and ask: the whole course, or one folder or topic first.

## Read lesson by lesson

Go through the tree in its order (the order members see).

- A page's `content` is Skool's `[v2]` format: JSON paragraphs with the
  words in the `text` fields. Read the words, ignore the markup.
- After each page, keep a short note: its title and 2 to 4 key points. Work
  from these notes afterwards instead of the full texts.
- **Videos.** A page with `video_link` (YouTube, Loom, Vimeo) or an uploaded
  Skool video has no transcript through catknows. `get_video_transcript`
  reads videos in community posts (`post_name` from `list_posts`), so use it
  when a lesson points to such a post. Mark video-only pages as "not read".
- Skip pages with `is_draft: true`; members do not see them.

## Teach it back

Offer what fits the request, one at a time.

- **Summary:** per folder, then the three ideas that carry the course.
- **Questions:** answer from the notes and name the lesson it comes from.
  If the course does not cover it, say so before adding your own knowledge.
- **Quiz:** one question at a time, wait for the answer, then explain.
- **Study plan:** spread the pages over the time the user has, with what to
  do after each.

Always say what you read and what you could not: video-only pages, locked
or draft pages. Never fill an unread lesson with a guess.

## The creator's work

The course belongs to its creator, often paid content. Summarise and teach
it to this user. Copying whole lessons into a post, a message or a file to
hand on is for the creator to allow.

ᓚᘏᗢ
