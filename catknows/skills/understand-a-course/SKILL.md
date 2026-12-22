---
name: understand-a-course
description: Reads a Skool course the user has access to and turns it into a summary, answers, a quiz or a study plan. Use when the user wants to learn from, summarise, study or ask about a course in a community they belong to.
---

# Understand a course

The user is a member and wants to get the most out of a course. You read it
for them and teach it back. Nothing here changes anything on Skool. Every
tool call can count against the user's monthly allowance, so read a course
in as few calls as possible.

## Read it

1. The user names the course: `get_course_tree` with its title as
   `course_id`, the `community_slug` and `pages="all"`, in one call. You get
   the pages in order as plain text, numbered, with their folder, and the
   transcript of each video uploaded to Skool. An unclear title is refused
   with the list of courses.
2. Only when the user does not know which course: `get_classroom` lists them
   with `has_access` and `num_modules`. `has_access: false` means locked (a
   level, a tier, or not a member yet). Tell the user; there is no way
   around it.
3. If the answer has `next` (for example `"13-30"`), call again with
   `pages=next` until it is gone. For a course of more than about 60 pages,
   ask the user first: the whole course, or one folder (pass its id as
   `pages`) or a range.

A typical course takes one or two calls, a course with many videos a few
more. Read each answer once and keep short notes per page (title and 2 to 4
key points); work from those notes afterwards.

## What a page tells you

- `text`: the page body. `transcript`: what is said in its Skool video.
- `video` holding an address (YouTube, Loom, Vimeo): an outside video that
  catknows cannot read. Mark the page "video not read".
- `transcript_missing`: the video has no captions or could not be read. Say
  so for that page.
- `locked`: the page is closed to this account. `draft`: members do not see
  it; leave it out unless the user owns the course.

## Teach it back

Offer what fits the request, one at a time.

- **Summary:** per folder, then the three ideas that carry the course.
- **Questions:** answer from the notes and name the page it comes from. If
  the course does not cover it, say so before adding your own knowledge.
- **Quiz:** one question at a time, wait for the answer, then explain.
- **Study plan:** spread the pages over the time the user has, with what to
  do after each.

Always say what you read and what you could not: outside videos, missing
transcripts, locked pages. Never fill an unread page with a guess.

## The creator's work

The course belongs to its creator, often paid content. Summarise and teach
it to this user. Copying whole lessons into a post, a message or a file to
hand on is for the creator to allow.

ᓚᘏᗢ
