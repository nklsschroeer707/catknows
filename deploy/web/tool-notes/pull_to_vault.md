---
title: "Back up a Skool community to Obsidian with pull_to_vault"
description: "pull_to_vault copies members, posts and comments of a Skool community into Markdown notes with YAML front matter. Runs on your own computer only."
h1: pull_to_vault, your Skool community as a folder of Markdown notes
related: list_members, list_posts, get_post_comments
---

## params
- community_slug: The community to copy, as in skool.com/your-community.
- vault_dir: The folder on your computer the notes go into. Default is ./vault.
- include_comments: Also fetch every comment thread. Slower, but that's where the good stuff lives.

## why
`pull_to_vault` copies a whole Skool community into a folder on your computer: one Markdown note per member and one per post, comments included, each with YAML front matter. Open the folder in Obsidian and you have your community as a searchable knowledge base. Or point Claude Code at it and let it dig through two years of posts without asking Skool again.

I like this one for three reasons. It's a backup of the conversations you built, sitting on your own disk. It makes big questions cheap, because your AI reads files instead of calling Skool hundreds of times. And it drops a small `CLAUDE.md` into the vault that tells any AI how the folder is organised, so it knows where members and posts live.

You run it, you get back counts and the folder path. That's it. Run it again later and the notes get updated.

## ask
- "Pull my community into a vault on my desktop."
- "Copy skool.com/my-community into ./vault, with comments."
- "Make a vault of my community without comments, I only need the posts."
- "After the pull: which posts in the vault got the most comments this year?"

## example
The answer is short, the interesting part is the folder. Something like this, with example numbers:

| Field | Example value |
|---|---|
| members | 412 |
| posts | 238 |
| comments_failed | 0 |
| vault | /home/you/vault |

Inside: `my-community/members/` and `my-community/posts/`, one note each, plus `CLAUDE.md` at the top.

## limits
- Only on your own computer. On the hosted server this tool doesn't exist on purpose: it would write other people's member data onto my server's disk, and the hosted version promises that member data is never stored.
- If one post's comments fail to load, the pull counts it in `comments_failed` and goes on.
- If Skool answers 401, 403 or 429, asks its security question, or repeats a 202, the pull stops at once and asks nothing more. The notes already written stay. Don't restart it right away, give it time.
- As a regular member you only get the members Skool shows you, which is the first page. The answer then says `members_capped_by_role`, so nobody mistakes the vault for the full roster.
- What you pull is personal data of real people. Keep the folder private.
- A big community means many calls to Skool: one for every post with comments. catknows waits 0.8 seconds between comment threads, because faster pulls got blocked, so a few hundred posts take minutes. Take it slowly, pull now and then, not every hour. Skool's terms may forbid automated access, and using catknows could put your account at risk. Read [LEGAL.md](https://github.com/nklsschroeer707/catknows/blob/main/LEGAL.md) before a big pull.

## faq
Q: Can I use this on the hosted version of catknows?
A: No. It only exists when catknows runs on your own computer, because it writes member data to disk.
Q: Does a second pull duplicate everything?
A: No, it writes the same notes again with fresh data. Don't edit those notes by hand, the next pull overwrites them.
Q: Why did my pull stop halfway?
A: Skool turned the account away (401, 403, 429 or its security question), so catknows stopped asking. Wait before you try again.
