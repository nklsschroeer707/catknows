---
title: "Write a Skool post from Claude or ChatGPT: create_post"
description: "create_post drafts a real Skool post with your AI: text, category, polls, images, video links. You approve the draft first. Never on a schedule."
h1: create_post, a Skool post drafted in your AI chat
related: list_posts, get_post_comments, send_dm, create_calendar_event
---

## params
- community_slug: Where the post goes, the community name from skool.com/....
- title: The post's title.
- content: The post's text. Plain text, line breaks are kept.
- labels: The id of the feed category the post goes into. Your AI finds it in list_posts.
- video_links: A YouTube, Loom or Vimeo address to embed in the post.
- attachments: Paths of files on the computer catknows runs on (images, PDFs, GIFs), separated by commas.
- poll_options: 2 to 10 answers separated by commas, which turns the post into a Skool poll. A comma inside an answer is written as \,.
- notify_members: E-mails every member about the post. Only when you really asked for that.
- confirm: false gives you the draft and posts nothing. true posts it, after you approved.

## why
`create_post` writes a real post into your Skool community, as you, visible to every member. Your AI drafts it, shows you exactly what would go out (title, text, category, poll options, files), and only posts after you say yes.

Where this shines: you had a great call, you have messy notes, and you want a recap post in your own words before the energy is gone. Or a weekly win thread, a poll about the next workshop date, an announcement with a PDF. You talk it through with your AI, tweak the draft until it sounds like you, and it goes out without copy and paste gymnastics.

One thing I'm strict about: this is for posts you asked for, one at a time. Not a content machine. Skool sometimes removes posts and comments written through the API, and the one case we measured followed a repeating task. So no "post every morning at 8", please.

## ask
- "Draft a recap post of today's call from these notes, casual tone, put it in 'announcements'."
- "Make a poll: which day works for the next workshop? Tuesday, Wednesday, Thursday."
- "Post this PDF with a short intro text in the resources category."
- "Rewrite the draft shorter and with fewer emojis, then show it again."

## example
The first answer is a draft, nothing is posted yet. For an invented post:

| Field | Draft |
|---|---|
| title | Workshop day? Vote here (example) |
| content | Hey everyone, quick one: which day works for the next workshop? |
| labels | the id of the "announcements" category |
| poll | Tuesday / Wednesday / Thursday |
| e-mail to all members | no |

You check it, especially the poll options. After your yes, the same call runs with `confirm=true` and the post is live.

## limits
- Needs the write switch (`CATKNOWS_ALLOW_WRITE=1`).
- Draft first, always. The first call posts nothing.
- `notify_members` e-mails everyone in the community. Your AI should only set it when you said so in plain words.
- Never on a schedule or in a loop. Skool removes API-written posts now and then, and a repeating pattern is what got flagged in the one measured case. That goes for a self-hosted install too. Every post starts with you: you ask for it, your AI drafts it, you read it and say yes.
- On the hosted server, posting is paused right now: you get the finished text to paste into Skool's editor yourself. A poll, file or video can't be pasted, so those you create in Skool directly.
- Attachments are files on the machine catknows runs on. On the hosted server your AI can't attach a file from your laptop, add media in Skool's editor instead.

## faq
Q: Can I schedule posts with this?
A: No, and please don't build it. Skool has removed API-written posts after a repeating task. Write one post when you want it, with your AI's help.
Q: Will it e-mail all my members?
A: Only if `notify_members` is set, which your AI should only do when you explicitly asked to e-mail everyone. The draft shows it.
Q: Why do I get text to paste instead of a post on the hosted version?
A: Posting and commenting through the hosted server are paused while I figure out why Skool removes some API-written posts. DMs, edits and course tools work there as normal.
