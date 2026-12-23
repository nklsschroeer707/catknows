---
title: "Write a Skool post from Claude or ChatGPT: create_post"
description: "create_post drafts a real Skool post with your AI: text, category, polls, images, video links. You approve the draft first, then it goes out now or later."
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

Scheduling works too. Write Monday's post with your AI on Sunday, approve it, and let a scheduled task in Claude (or a small script of your own) publish it at 8. Give the scheduled task your approved text word for word; it drafts and confirms it in the same run. I'd still keep it to a few real posts a week. Skool's rules are against bots, and your members spot a content machine long before Skool does.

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
- A scheduled post is fine when you wrote and approved it yourself. Give the scheduled task your approved text word for word; it drafts and confirms it in the same run. What I'd never do is let it run in a loop that posts or comments on its own. Few real posts, human pace.
- Attachments are files on the machine catknows runs on. On the hosted server your AI can't attach a file from your laptop, add media in Skool's editor instead.

## faq
Q: Can I schedule posts with this?
A: Yes. Draft and approve the post with your AI, then a scheduled task in Claude or your own script publishes it at the time you picked. Give it your approved text word for word; it drafts and confirms it in the same run. Keep it to a few real posts, Skool doesn't like bots.
Q: Will it e-mail all my members?
A: Only if `notify_members` is set, which your AI should only do when you explicitly asked to e-mail everyone. The draft shows it.
Q: Is posting on the hosted server still paused?
A: No. I paused it after Skool removed a few comments written through catknows. The cause was replies to replies on a third level, which Skool's own editor never makes. Since 0.2.1 catknows hangs them under the top-level comment, and posting is back on.
