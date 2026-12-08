---
name: build-a-course
description: Builds, edits, imports and publishes classroom courses in a Skool community through the catknows tools, with the user approving the outline and every text before it is written. Use when the user wants to create a course, add or change lessons, set a timed release, copy a course with a share key, or publish a course.
---

# Build a course on Skool

A course is a tile in the classroom. Inside it are folders and pages. Members
see a published course right away, so you build it as a draft, show the user
what is there, and publish last.

## The order that works

1. **Look first.** `get_classroom` lists the courses. `get_course_tree` shows
   one course with its folders, pages, ids, order and page texts.
2. **Agree on the outline.** Write the plan as a list: course title, folders,
   pages under each folder, one line on what each page says. Build nothing
   before the user said yes to this outline.
3. **Create the course.** `create_course` with `draft=true` (the default). A
   draft is invisible to members. `privacy`: 0 open to all members, 1 unlocks
   at a level (`min_access_level`), 2 private or tied to a tier (`min_tier`).
4. **Add folders, then pages.** `create_course_item` with `folder=true` for a
   folder. For a page, pass the folder's id as `parent_id` (empty puts it
   straight into the course). `content` is plain text. `video_link` embeds a
   YouTube, Loom or Vimeo video on the page.
5. **Check the result.** Read `get_course_tree` again. The order in the tree
   is the order members see.
6. **Publish.** `publish_course` only after the user said, for this course,
   that members may see it now.

## Every write is a draft first

Each write tool takes `confirm`. With `confirm=false` nothing is created and
you get back what would be sent. Show that, wait for a yes, then call again
with `confirm=true`. For page texts the user reads the full text, not a
summary.

catknows waits at least 15 seconds between two writes of the same account.
A course with 20 pages takes more than five minutes. Say that at the start,
send one call after another, never in parallel.

## Changing what is there

- **Edit:** `update_course_item`. For a page, pass title AND content, both.
  Skool drops the one you leave out. Read the current values from
  `get_course_tree` first.
- **Reorder:** `move_course_item`, `position` counts from 0. It does not
  change the folder.
- **Into or out of a folder:** `move_course_to_folder`. Pages only. Then fix
  the order with `move_course_item`.
- **Timed release:** `set_course_drip` works per page, not per course.
  `enabled=true` needs `days` from 1 to 999: the page opens that many days
  after a member joined.
- **Delete:** `delete_course_item` cannot be undone. Deleting a folder keeps
  its pages, they move up into the course. Deleting a whole course needs an
  extra email-code check from Skool, so let the user delete courses in Skool
  themselves.

## Copy a course with a share key

- `create_course_share_key` gives the key of a course the user owns. The key
  is a password: whoever has it can copy the course into any community. Give
  it only to the person the user names. Never put it in a post, a message, a
  note or a file.
- `import_course` copies a course into the user's community. `clone_code` is
  the 64-character key, `course_id` is its first 32 characters. Use a key
  only if its owner gave it to the user for this.
- The copy runs on Skool's side and can take a while. Only one import at a
  time. Check `get_classroom` afterwards and tell the user whether the copy
  is a draft or already visible.

## Stop signs

Stop and tell the user. Do not retry, do not work around it.

- An error naming `AUTH-SEC`: Skool wants to see the human.
- HTTP 403 or 429: Skool is pushing back. Pause all writing for this session.
- 401 "action not permitted": this account may not edit the classroom here.
  Logging in again will not help.
- No write tools at all: writing is switched off on this server. Hand the
  user the finished outline and texts instead.

ᓚᘏᗢ
