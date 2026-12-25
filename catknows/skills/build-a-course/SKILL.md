---
name: build-a-course
description: Builds and changes classroom courses in a Skool community the user runs, with the user approving the outline and every text. Use when the user wants to create a course, add, edit or reorder lessons, set a timed release, copy a course with a share key, or publish one.
---

# Build a course on Skool

A course is a tile in the classroom. Inside it are folders and pages. Members
see a published course right away, so you build it as a draft, show the user
what is there, and publish last.

## The order that works

1. **Look first.** `get_classroom` lists the courses. `get_course_tree` shows
   one course with its folders, pages, ids, order and page texts.
2. **Agree on the outline.** Course title, folders, pages under each folder,
   one line on what each page says. Build nothing before the user said yes to
   this outline.
3. **Create the course.** `create_course` with `draft=true` (the default). A
   draft is invisible to members. `privacy`: 0 open to all members, 1 private
   (with `min_tier`: from that tier up, 2 is Premium), 2 unlocks at a level
   (`min_access_level` 1 to 9).
4. **Add folders, then pages.** `create_course_item` with `folder=true` for a
   folder. For a page, pass the folder's id as `parent_id` (empty puts it
   straight into the course). `video_link` embeds a YouTube, Loom or Vimeo
   video.
5. **Check the result.** Read `get_course_tree` again. The order in the tree
   is the order members see.
6. **Publish.** `publish_course` only after the user said, for this course,
   that members may see it now.

## Every write is a draft first

Each write tool takes `confirm`. With `confirm=false` nothing is created and
you get back what would be sent. Show that, wait for a yes, then call again
with `confirm=true`. For page texts the user reads the full text, not a
summary.

Page `content` is plain text, one paragraph per line. Markdown symbols show up
literally on the page, so write plain words without `**` or `#`.

catknows waits at least 15 seconds between two writes of the same account. A
course with 20 pages takes more than five minutes. Say that at the start,
then send one call after another, never in parallel.

## Changing what is there

- **Edit:** `update_course_item`. Pass only what changes; a page keeps its
  title, text, video and attachments. Read the course with
  `get_course_tree` first, or the edit is refused.
- **Reorder:** `move_course_item`, `position` counts from 0. It keeps the
  folder.
- **Into or out of a folder:** `move_course_to_folder`, pages only. Then fix
  the order with `move_course_item`.
- **Timed release:** `set_course_drip` works per page. `enabled=true` needs
  `days` from 1 to 999: the page opens that many days after a member joined.
- **Delete:** `delete_course_item` cannot be undone. Deleting a folder keeps
  its pages, they move up into the course. Deleting a whole course needs an
  email-code check from Skool, so the user deletes courses in Skool.

## Copy a course with a share key

- `create_course_share_key` gives the key of a course the user owns. The key
  is a password: whoever has it can copy the course into any community. Give
  it only to the person the user names, never in a post, a message, a note
  or a file.
- `import_course` copies a course into the user's community. `clone_code` is
  the 64-character key, `course_id` its first 32 characters. Use a key only
  if its owner gave it to the user for this.
- The copy runs on Skool's side and can take a while. One import at a time.
  Check `get_classroom` afterwards and tell the user whether the copy is a
  draft or already visible.

## Stop signs

Stop and tell the user. Do not retry, do not work around it.

- An error naming `AUTH-SEC`: Skool wants to see the human.
- HTTP 403 or 429: Skool is pushing back. Pause all writing for this session.
- 401 "action not permitted": this account may not edit the classroom here.
  Logging in again will not help.
- No write tools: writing is switched off on this server. Hand the user the
  finished outline and texts instead.

ᓚᘏᗢ
