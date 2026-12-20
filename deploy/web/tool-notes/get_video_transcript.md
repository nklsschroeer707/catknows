---
title: "Skool video transcript for your AI: get_video_transcript"
description: "get_video_transcript reads the captions Skool makes for videos it hosts in a post: full text plus timestamps. Turn a 40 minute replay into notes."
h1: get_video_transcript, what was said in a Skool video
related: list_posts, get_course_tree, create_post
---

## params
- community_slug: The community the post is in, from its skool.com address.
- post_name: The post's URL name (the name field from list_posts), not its id.

## why
`get_video_transcript` reads what is said in the videos of a Skool post. Skool makes captions for videos it hosts itself, the ones you can switch on with the CC button in the player. catknows reads exactly those and gives your AI the full text plus timestamped lines.

That turns a 40 minute call replay into something you can work with in a minute. "Summarise the replay, list the three questions people asked, and give me timestamps" is the kind of thing I'd ask. Or: draft a recap post from it, pull out a quote for the newsletter, find the moment someone mentioned a tool you want to look up.

It's also kind to members who missed the live call and don't have 40 minutes. Your AI can turn the transcript into short notes you post under the replay.

## ask
- "Get the transcript of the replay post from Thursday and summarise it."
- "At what minute did we talk about pricing in that video?"
- "Turn this video into a short recap post with the three main points."
- "Pull out every question someone asked in the call, with timestamps."

## example
For an invented replay post, one record per video comes back. Trimmed, it looks like:

| Field | Example |
|---|---|
| has_transcript | true |
| transcript | "Hey everyone, welcome to the Thursday call. Today we look at..." |
| cues | 00:00:04 "Hey everyone, welcome..." / 00:12:30 "So, pricing..." |

Your AI uses `cues` for the timestamps and `transcript` for the summary.

## limits
- Only videos Skool hosts itself. Videos embedded from YouTube, Loom or Vimeo are not covered. Owners pick those players on purpose, so catknows leaves them alone.
- A video without an audio track has no captions and comes back with `has_transcript: false`.
- The captions are Skool's automatic ones, so names and jargon can come out wrong. Check quotes before you post them.
- It works on posts, by the post's URL name. A lesson video inside a course page is a different place.
- The video file itself is never downloaded. Captions yes, file no: downloading video is an admin right in Skool.

## faq
Q: Can it transcribe YouTube or Loom videos in a post?
A: No. Embedded players are left alone on purpose. Only videos Skool hosts are covered.
Q: Can a normal member use this, or only admins?
A: Any member who can watch the video. Every viewer can switch the captions on in Skool's player, and that's what catknows reads.
Q: Does it download the video?
A: No, never. It only reads the caption track the player already offers.
