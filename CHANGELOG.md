# Changelog

All notable user-facing changes. To update your install: `/catknows-update`
(Claude Code), `pip install -U skool-mcp-server` (pip install) or
`git pull && pip install -e ".[mcp]"` (git checkout), then restart your
MCP client — a long-running MCP server keeps old code until reconnected.

> **Posting an entry to the community?** This file may name functions and
> parameters; the changelog comment in the community may not. It is written for
> people who never open this repo — see `BRAND.md` §"The changelog comment is
> written for users, not for developers".

## 2027-01-01

### Fixed
- **A login that Skool has ended says so.** Skool then answers every call with
  `HTTP 410: invalidated token`. The error now names the cause and the way
  back: a new Skool login. Adding catknows to the AI app again does not help.
- **catknows.app: "Log in to Skool again" no longer takes over a dead login.**
  catknows asks Skool once whether the kept login still works. If Skool has
  ended it, the login page opens instead.

## 2026-12-31

### Added
- **A member's whole history in your community.** `get_member_profile` with
  `history_page=1` returns every thread the member wrote in, with all of their
  comments and your replies to them, newest first, 10 threads per page.
  Skool's own profile page shows at most two of their comments per thread and none
  of your replies. A thread that was not read whole says so. Threads where you only
  tagged the member are not listed. Private messages are not part of it.
- `get_member_profile` no longer returns an email address.

### Fixed
- **A classroom with more than 30 courses is read whole.** Skool serves 30
  courses per page and catknows read only the first: `get_classroom` said
  `num_courses: 30`, and a course further down could not be opened by its title
  (nor by its id in a community you have not joined). Now all of them are
  listed and found, with a pause between pages. One call
  still counts as one request of the free plan.
- **`get_classroom` says when its answer is not the whole list.** At most 100
  courses per answer, `next_offset` leads to the rest (new argument `offset`).
  `incomplete` means that there may be more courses: catknows reads 300 at
  most, or Skool stopped serving pages.
- **`get_post` in ChatGPT.** ChatGPT showed an empty `{}` instead of the post,
  although catknows had sent it. The likely reason is a field called `content`
  at the top of the answer, which ChatGPT seems to take for something else. No
  answer has such a field on top any more, and `get_post` sends its data in the
  structured form as well.

### Changed
- **The text of a post is called `text`** (was `content`) in `get_post`,
  `list_posts` and `search_community`, as it already was for comments. Python
  callers still get `content`.
- **`get_classroom` says in words who can open a course**: `access`, for example
  "open to all members", "from level 3" or "Premium and up", with `min_level`
  and `min_tier` where Skool names them. `has_access` is only about the
  connected account.
- The description of `get_post` says that it returns the whole text of a post.

## 2026-12-30 (0.3.1)

### Added
- **`search_skool`**: search posts and lessons across all public Skool
  communities at once, and Skool's help center. It asks Skool's own public
  catalog (catalog.skool.com) without your login or cookies. Private
  communities never show up there. 36 tools without the write switch, 76 with it.
- **"What needs me on Skool today?"** Your AI now has a fixed round for this
  question: posts, replies and messages without an answer, join requests,
  members who cancel or whose monthly payment failed. At most five lines, then
  it asks which one first. It only reads, marks nothing as read, takes at most
  7 tool calls for one community, and says what it could not read, also when
  older posts were not looked at. If you run no community, it looks at your
  messages and replies. It is part of the `moderate-community` skill, and a
  ready-made prompt (`today`) in clients that show MCP prompts. No new tool.
- **When a member joined.** `list_members` and the member search return
  `joined_at`. Where Skool sends no date, the field is missing.
- `list_chat_channels` names the community of a chat (`group_id`), and
  `list_posts(unanswered=true)` marks your own posts (`mine`) and says when
  older posts were not read (`posts_read`), so an empty list no longer looks
  like "nothing open".

### Changed
- **A saved prompt that still sends `raw` gets a note.** The switch is gone
  since 0.3.0 and was ignored without a word. Now the answer says so
  (`ignored_argument`).
- **Pulling a large community into a vault pauses between posts** (0.8 s, for
  the tool and for `python -m catknows pull`). Without the pause Skool blocked
  a pull after about 165 posts with comments.
- **`pull_to_vault` says when you only got the first page of members**, as a
  regular member does (`members_capped_by_role`).
- The `moderate-community` skill changed, so your client asks you to approve
  it once more.
- **When Skool blocks a burst of reads, the error says so** and tells your AI
  to wait. It used to suggest a new login, which does not help there.

### Hosted (catknows.app)
- **After a block from Skool (403) catknows no longer asks again by itself.**
  It used to wait 30 seconds and ask up to two more times. Now it stops at once,
  as the version on your own computer does.
- **Security hardening of sign-in and the login window.** You use them as before.
- **Calendar covers can't come from a file on the hosted server.** Add them in
  Skool.
- **A slow page in one login window no longer holds up anybody else's.** And a
  finished login always says so, also when the window takes long to close.
- **A sign-in link you already used takes you home** when you are signed in,
  instead of asking you to sign in once more.

### Fixed
- **Reading a course stops at a block too.** With `community_slug`,
  `get_course_tree` asked up to two more pages after Skool had blocked it or
  the login had gone stale. Now only "action not permitted" leads to the
  classroom page, so open courses of communities you have not joined still work.
- **A block on the very first page is called a block.** The error used to ask
  whether the community slug is correct.
- **"What needs me today?" stops when Skool blocks or the login is stale**, and
  says so. Owners could be told that they do not run their community.
- **The advice in a block or login error arrives whole.** Its end, what to do
  now, was cut off.

## 2026-12-25 (on PyPI with 0.3.1)

### Fixed
- **Course `privacy` 1 and 2 were described the wrong way round.** Skool
  means 1 = private (with `min_tier`: from that tier up) and 2 = unlocks at
  a level (`min_access_level`). The `create_course` and `update_course_item`
  descriptions, the `build-a-course` skill and docs/API.md said the opposite,
  so an AI asked for "unlocks at level 3" built a private course. catknows
  always sent the number unchanged; only the texts were wrong.
  `test_course_privacy.py` now guards every text that explains the values.
  The skill file changed, so your client asks you to approve it once more.

## 2026-12-22 (0.3.0)

Your AI needs fewer calls and reads less: the tool list is a quarter
smaller (65,379 to 49,621 characters, loaded on every request), common jobs
take one call, and answers are shorter. 35 tools without the write switch,
75 with it.

### Breaking
- **Tool names changed.** Fifteen rarely used tools are now four. Each keeps
  its draft, its checks and its warnings.

  | Old | New |
  |---|---|
  | `mark_chat_read`, `mark_all_chats_read`, `mark_chat_unread`, `mark_notification_read`, `mark_all_notifications_read` | `mark_read` (`kind` chat or notification; an `id` for one, none for all; `unread` for one) |
  | `create_sidebar_link`, `update_sidebar_link`, `delete_sidebar_link` | `edit_sidebar_link` (`action` add, update, delete) |
  | `add_about_media`, `move_about_media`, `remove_about_media` | `edit_about_media` (`action` add, move, remove) |
  | `create_category`, `rename_category`, `move_category`, `delete_category` | `edit_category` (`action` create, rename, move, delete) |
  | `get_growth`, `get_admin_metrics` | `get_community_report` (extra charts in `charts`) |

  The unverified `last` option of the old chat mark is gone.
- **No raw Skool payloads over MCP.** The `raw` switch is gone from the 12
  tools that had it (Python scripts keep it). `get_community_about` now
  carries the About text as `about_text`.
- **`confirm=true` only after a shown draft.** The server writes only if
  the same tool showed the draft for the same arguments in the last 30
  minutes; otherwise you get the draft back. A confirmed write cannot be
  repeated by accident, and two identical confirms at once write once.
  Python scripts that import catknows are not affected.
- **New skills.** Five skills, one per role, replace the old ones, so a
  client that asked you to approve a skill asks once more.

### Added
- **"How is my community doing?" in one call.** `get_community_report`:
  About numbers, growth, activity, newest and cancelling members, rank, the
  30-day top 5 and the last 30 posts with the unanswered ones. Owner
  numbers say "not available" for other accounts without asking Skool, and
  a part that fails leaves the rest standing.
- **Fewer calls for common jobs.** `list_posts(unanswered=true)` lists posts
  nobody has commented on yet. `get_course_tree` takes a course title as
  well as its id. `get_community_about` takes up to 5 communities at once.
- **Read a whole course cheaply.** `get_course_tree(pages="all")` returns
  the pages in order as plain text (a sample lesson: 1,700 characters down
  to 391), with the transcript of each video uploaded to Skool. One answer
  holds about 60,000 characters; `next` names the pages that follow.
  `pages` also takes a range (`"1-10"`) or a folder id.
- **Five skills, one per role.** For owners: `moderate-community`,
  `community-checkup`, `build-a-course`. For every member:
  `understand-a-course` and `community-scout`. Your AI picks the right one.
- **The server introduces itself** to clients that read server
  instructions: your own account, drafts first, one write at a time, how to
  read a course, which skill fits.
- **A hint for "@Anna Danke"**: the draft says a capitalised second word is
  read as a surname and suggests "@Anna, ...".

### Changed
- **Shorter answers.** Post lists leave out Skool's internal fields and cut
  bodies over 1,000 characters (`truncated`; `get_post` has the full text).
  The chat list shows who, the start of the last message, unread and read
  status instead of Skool's whole chat object. A confirmed write answers
  with status, id, title and (for a post) its address.
- **Posts, comments and DMs follow Skool's rules by themselves.** Bare web
  addresses become links in the draft. A plain "@Name" becomes a real tag
  on confirm when exactly one member fits, names of up to four words
  ("@The Skool Cat") included. A reply tags the author of the
  comment it answers. A post needs a category, by name or id. No comment
  under a deleted post, no second reply where you already answered or with
  the same text you already posted there, the
  email to all members at most once every 72 hours. The lookups run on
  confirm; a draft costs no extra call.
- **Editing a lesson keeps its video,** its typed transcript and its
  attachments. The page's course must have been read in the same session
  (or the page made there); otherwise nothing is sent and the answer says
  so.
- **Errors say why.** A failed call now tells your AI the reason, e.g.
  "Skool refused (HTTP 400): invalid request body" or catknows' own
  "Nothing was changed: ...", instead of only "Error executing tool".
  Unexpected errors name their kind only; nothing secret is shown.
- **Shorter writing hint** on drafts that carry text.

### Hosted (catknows.app)
- **Free requests count only what you get.** A call that fails (Skool
  error, refusal, a wrong argument) gives its free request back, and so does
  a confirm that wrote nothing. A draft that needs nothing from Skool costs
  nothing; a draft that reads from Skool (the comment you reply to, the
  member list for a removal) counts once, and its confirm is then free. So
  one post, reply or change costs at most one free request. Trying the same
  confirm again after it wrote nothing counts.
- **Two tools less on the hosted server.** `login_to_skool` promised a
  browser window the server does not have (you connect Skool on
  catknows.app), and `update_catknows` updated the shared server install;
  catknows.app is updated by me. Both stay in your own install. The hosted
  server has 34 tools, 74 with writing.

## 2026-12-22 (0.2.5)

### Added
- **See and change your join questions.** `get_join_questions` shows the
  questions a community asks people who request to join, and whether they are
  switched on. It works for any community, without joining, and never shows
  anyone's answers. `set_join_questions` replaces your own community's list
  (admins): at most 3 questions, text, multiple choice with 2 to 4 options, or
  one email question, as in Skool's own form. It can switch the questions on
  or off too. Draft-first: shows the questions now, the new ones and every
  call it would make, and how long that takes. It sends only if Skool's list
  still looks like the approved draft, then one call per change, 15 seconds
  apart, stops at the first error and reads the list back. Run live on our
  own community on 2026-12-21.
  36 tools without the write switch, 87 with it.

### Hosted (catknows.app)
- **Hosted starts free.** Every Skool account gets 25 free requests a month on
  catknows.app, no community membership needed. One request is one tool call,
  and they come back on the 1st of each month. Premium in the catknows community ($7 a month
  or $77 a year) makes it unlimited, as before. From the 20th free request on
  your AI also tells you how many are left. When they are used up, your AI
  gives you the link to the plans in the community, and apps that support it show a
  card with a button. Nothing is ever deleted. Your catknows page shows how
  many you have used this month.

### Changed
- **One name: catknows.** The Skool community is called catknows too, so the
  README, the docs and the brand rules now say catknows everywhere a user
  reads it. The community address stays
  [skool.com/cat-knows-1423](https://www.skool.com/cat-knows-1423/about).

## 2026-12-21 (0.2.4)

### Added
- **Remove members, and find the inactive ones first.** `remove_members`
  removes up to 10 members per call, the way Skool's "Remove from group" does.
  It is not a ban: Skool's page treats a removed member like a non-member, so
  they can ask to join again (not tried live yet). Draft-first: you see
  names and last-active dates before anything happens. The owner, admins,
  moderators, anyone who pays and you yourself are always refused. After the
  write catknows reads the member list back and says "removed" or "SENT, NOT
  CONFIRMED". `list_members(inactive_days=365)` lists who has not been active
  for a year. Run live on one member on 2026-12-21. Whether Skool emails a
  removed member is not known yet.
  Thanks to the member who asked for it.

## 2026-12-21 (0.2.3)

### Changed
- **Links to the guide and the tool list.** The README (and so the PyPI page)
  and the package data now point to the
  [step-by-step guide](https://catknows.app/skool-mcp) and the
  [full tool list](https://catknows.app/tools). No code change.

## 2026-12-20 (0.2.2)

### Added
- **Change the lines on your pricing cards.** `set_tier_benefits` replaces
  the benefit lines of one tier (free, standard, premium or vip): at most 6
  lines of at most 88 characters, as in Skool's own form. Draft-first, shows
  the lines now next to the new ones, never touches a price, and reads the
  tier back after the write. Admins with billing rights only. Premium and VIP
  were set live on 2026-12-20. The free tier is not tested live yet: it goes
  through Skool's general community update, so catknows compares the
  community before and after and tells you if anything else changed.
  35 tools without the write switch, 84 with it.
- **`get_community_about` shows the free tier.** Free and freemium communities
  get a last `tiers` entry `tier: "free"` with its lines, and every paid entry
  says whether it is still on sale (`active`).

## 2026-12-20 (0.2.1)

### Added
- **Install with pip.** catknows is on PyPI: `pip install skool-mcp-server`
  (or `pip install "catknows[mcp]"`, same thing) replaces the git clone for
  everyone who just wants to run it. The new `skool-mcp-server` command starts
  the MCP server. Installed fresh from PyPI on 2026-12-20: 35 tools without
  `CATKNOWS_ALLOW_WRITE`, 83 with it.
- **Updates work for pip installs.** `update_catknows`, `/catknows-update` and
  `python -m catknows.update` used to answer "Not a git checkout" there. Now
  they ask PyPI for the newest version and upgrade with pip.

## 2026-12-19

### Added
- **See whether your DM was read.** `list_chat_channels` now adds
  `read_receipt` to every chat: `read_by_recipient` (yes/no when your message
  is the last one) and `read_at_latest` (the read moment or later; Skool has
  no exact read time). Checked live on 2026-12-19 with two own accounts.
- **See how far a member is in your courses.** `get_member_course_progress`
  lists, for one member, every course with access, lessons and lessons done.
  Admins only. Run live on 2026-12-19.
- **See a member's invoices and payment attempts.** `get_member_invoices`
  lists one member's invoices (status, amount, attempts, dates), and one
  invoice in full with its attempts, decline code and fees. Card data and
  e-mails are never returned. Admins only. Run live on 2026-12-19.
- **`list_members` shows who pays and filters by level.** `levels="1,2"` is
  Skool's level filter. For admins each member row now says `tier`, `pays`,
  `payment_failed`, `cancelling`, `free_trial`, `paid_until` and
  `lifetime_value`, and every row carries the `member_id` the two tools above
  take.
- **`get_discovery` can search.** `query="chess"` is the search box of
  skool.com/discovery. The filter menu next to it is not built: Skool refused
  our requests for it.
- **`get_revenue_leaderboard` shows your own standing** as `me` (global rank,
  category rank, monthly revenue), and says "not available" with the reason
  instead of failing when Skool does not let the account in.
- **Write a first message to a member.** `start_dm` opens the chat with one
  member and sends the message. A first message to a stranger is the riskiest
  thing an account can do on Skool, so keep it to a few per day. When Skool's
  limit for new conversations is reached the tool says so and sends nothing.
  **Honest note: we ran it only against a chat that already existed. A real
  first contact and the limit are untested.**
- **Notifications:** `mark_notification_read` marks one as read or unread,
  `get_notification_settings` and `set_notification_setting` read and flip the
  three account-wide switches. `mark_all_notifications_read` marks everything
  read; it **cannot be undone and was never run by us**, the draft says so.
- **`mark_chat_unread`** marks one chat as unread.
- **Community pictures:** `set_community_images` sets the icon and the cover
  from a local file. The draft and the result carry the old addresses, the
  only way back. `get_community_about` now returns them as `images`.
- **About page media:** `add_about_media` (one picture), `move_about_media`,
  `remove_about_media`; `get_community_about` lists the strip as `media`.
  Videos are not built.
- **Your own profile:** `update_my_profile` changes bio, location and links.
  Only `bio` was run live. Name, e-mail, password and payment stay out of
  reach.
- **Classroom:** `duplicate_course_item` copies a page or a folder with its
  pages (the copy is a draft named "(Copy) …"). `move_course_to_folder` is now
  confirmed live.
- **Categories and sidebar links:** `move_category` puts a category at another
  place, `get_sidebar_links`, `create_sidebar_link`, `update_sidebar_link` and
  `delete_sidebar_link` manage the sidebar's links.

### Fixed
- **`list_members` with `raw=true` no longer returns billing e-mails.** For
  admins Skool puts a member's billing e-mail and Stripe subscription id into
  the member list. Both are now removed from every output, like the other
  secrets, and a test keeps the group's API keys out as well.

## 2026-12-12

### Added
- **`set_member_tier`: give one member a tier for free.** As an admin you can
  put a member on `standard`, `premium` or `vip` without a payment, the same
  thing the "(change)" menu in Skool's member window does. Draft-first like
  every other write, one member per call. It refuses a member who pays and
  reads the tier back afterwards. `standard` takes a gifted tier back. Built
  from Skool's page code and run live on 2026-12-12 in our own community: Skool
  sets the tier with amount 0 and no billing product. Whether Skool tells the
  member is not measured, and the draft says so.

## 2026-12-10

### Added
- **Calendar events can have a cover picture.** `create_calendar_event` and
  `update_calendar_event` take `cover_image`, the path of a local picture (at
  most 20 MB, best 1460 x 752 px). The draft shows the file; the picture is
  uploaded only on `confirm=true`. `get_calendar` lists each event's
  `cover_image`. Reported by a member.
- **`get_calendar` shows the ids the other calendar tools need:** `event_id`
  and, for a series, `occurrence_id`.

### Fixed
- **Changing one thing on a calendar event no longer wipes the rest.** Skool
  resets every field an update leaves out, and refuses an update without title,
  times and timezone. `update_calendar_event` now reads the event first and
  sends it back whole with your change on top, so you pass only what should
  change. Found while testing the cover picture against Skool.

### Changed
- **The calendar tools are no longer "read from the page code only".** Create,
  read, update and delete were run against Skool on this day; `docs/API.md`
  §5.11 lists what was measured (required fields, time format, how a series
  is split).

## 2026-12-08

### Added
- **catknows brings its first skill along.** MCP clients that support skills
  from servers (Claude Code 2.1.331 and later, among others) now find
  `post-safely` next to the tools: how to post, comment and reply on Skool with
  the user approving the exact text first, one write at a time, and when to
  stop. Nothing to install. In Claude Code it shows up under `/` as
  `<server name>:post-safely`. Clients without skill support see no change.
- **Five more skills.** `know-your-members` (who is in the community, who is
  active, who the fans are), `build-a-course` (build, edit, import and publish
  classroom courses), `review-join-requests` (go through applicants one person
  at a time), `message-safely` (read the inbox, reply with the user approving
  the text and the recipient) and `community-checkup` (a plain-language health
  report for owners). Same as above: nothing to install, they appear under `/`.

### Changed
- **The tool catalog is a quarter smaller.** An MCP client that loads every
  tool up front sends the whole catalog with each request. It went from 63,153
  to 46,593 characters. Counted on 2026-12-08 with all 63 tools loaded: 25.2k
  → 19.7k tokens in Claude Code (`/context`), 16,229 → 12,060 with the
  `o200k_base` tokenizer. Two things went that said nothing (the source
  indentation of every description, and the `title` generated for every
  argument), and 38 descriptions say the same in fewer words. No tool, no
  argument and no default changed. Clients that load tools on demand, as
  Claude Code does by default, gain little; clients that always load
  everything gain the full amount.

## 2026-11-23

### Fixed
- **`update_course_item` works on pages and folders again.** Since 2026-11-13
  every update of a page or folder failed with a bare error, while creating and
  deleting worked. Skool answers the read before the update with an empty 400
  for anything that is not a course; that answer was mistaken for a network
  failure, and after a network failure nothing is sent. An empty 4xx now keeps
  its status. Run against Skool on 2026-11-23: a draft page was created,
  updated, read back and deleted. Reported by a member.

## 2026-11-13

Version 0.2.0. The server now has 31 tools, 63 with `CATKNOWS_ALLOW_WRITE=1`.

### Added
- **22 new tools.** They are built from Skool's own page code. **21 of them were
  run against Skool on 2026-11-13** and did what they say; what can be undone
  was undone, and the result read afterwards. The one exception is `pin_post`: Skool
  answered it properly (a community holds at most 3 pinned posts, and ours had
  3), but a pin that takes effect has not been seen yet. Still open on the
  tested ones: `mark_chat_read` and `mark_all_chats_read` were run with nothing
  unread, `delete_category` was run on an empty category only (moving posts
  first is not run), and `get_community_levels` and the admin tools answer 401 where you
  are a plain member. Every new write is draft-first like the rest, and every
  draft except `follow_post`'s carries a `not_verified` text to show you.
  - Calendar (writes): `create_calendar_event`, `update_calendar_event`,
    `delete_calendar_event`.
  - Post actions (writes): `vote_post`, `pin_post`, `create_category`,
    `rename_category`, `delete_category`, `update_about_description`,
    `set_post_comments`,
    `pin_comment`, `follow_post`. `update_about_description` overwrites a
    public text and its draft shows only the new one: read the current About
    text first.
  - Course settings (writes): `set_course_drip`, `move_course_to_folder`,
    `create_course_share_key` (the key is a credential, treat it like a
    password) and `import_course` (the copy arrives as a draft).
  - Chat read marks (writes): `mark_chat_read`, and `mark_all_chats_read`,
    which marks every chat of the account.
  - Reads: `search_members` (find a person by name, at most 7 hits, no email),
    `get_file_download_url` (an access link for one uploaded file),
    `get_community_rules` and `get_community_levels`.
- **`list_chat_channels` takes `unread_only`:** only channels with unread
  messages.
- **Library:** `SkoolHTTP.build_id_provider` lets an outside source supply the
  Next.js buildId, and `SkoolSecurityChallenge` is exported (see below).
- **Library:** `SkoolClient.create_comment` takes `parent_is_top_level=True`: a
  caller that knows the comment it answers is a top-level one skips the lookup
  request. The MCP tool is unchanged and still looks it up.

### Changed
- **Breaking: `get_post_likes` returns an object with one page, not a list.**
  It holds `likes` (10 by default), `has_more`, `cursor`, `total_upvotes` and
  `total_downvotes`. For everyone, call again with `cursor` set to the last
  answer's `cursor` until `has_more` is false. The two workspaces that read
  likes (`who-liked-it`, `find-your-fans`) do this now.
- **A security question from Skool stops the batch jobs.** Skool can answer
  with HTTP 200 and a code such as `AUTH-SEC-501` instead of the data. catknows
  does not answer it and does not retry: a write counts as not sent, and
  `pull_to_vault` raises with how far it got instead of returning a partial
  result (`python -m catknows pull` exits with 1, `python -m catknows.snapshot`
  with 3). Notes and rows already written stay. Skool uses it today only on
  login paths that catknows does not call (as read from Skool's page code).
- **Six calls were aligned with what Skool's own site sends:** likes, DM
  channels, DM messages, one course, deleting a post, and the category list
  on request. `docs/API.md` has the details.
- **The write log names two more ids:** `calendar_event_id` and `category_id`.
  Still ids only, never content.
- **Breaking (library): `group_id_for` now raises instead of carrying on.**
  When Skool answers `GET /groups/{slug}` with 401, 403 or 429, the error is
  raised and nothing else is requested. On the write paths
  (`for_write=True`) every error is raised: a community that could not be
  checked for "archived" is not written to. Only a read that failed some
  other way still falls back to the feed page. Code that relied on the quiet
  fallback has to catch `SkoolHTTPError` now.
- **After 401, 403 or 429 no write follows.** Editing a course item no
  longer reads such an answer (or a network error) as "not a course" and
  sends the change anyway, and `send_dm` with attachments no longer reports
  it as an unknown channel; both stop with Skool's error.
- **The security-question message says stop.** It no longer suggests trying
  again later: do not retry automatically, stop and tell the user.
- **`likes()` keeps each voter once,** and says in its docstring that it ends
  quietly (no error, no flag) at `max_pages`, on a standing cursor or an
  empty page.
- The category list with `via_api=True` and `course_tree` with a slug still
  fall back to the page after 401/403 and never after 429; their docstrings
  now say a caller that must stop on 401/403 cannot use that fallback.

### Fixed
- **A course share key and a verified client id stay out of the audit log and
  the error texts.** `clone_code` (import) and `client_id` (deleting a whole
  course) are blanked there, and an error about the key request shows nothing
  of Skool's answer. The tool's own answer and a bare key that Skool echoes
  in an import error body are not covered.
- **An id from the caller cannot point a request elsewhere.** Every id that
  goes into a path or query is checked and encoded the same way (blank text
  or only dots is refused before anything is sent), the two reading POSTs
  accept only their own two paths, and a file download link must be https
  with a host.
- **Error texts carry no address, no token and no bare share key.** The
  piece of Skool's answer shown in an error is cut first and has every
  e-mail address masked; a URL that carries a one-shot token is named
  without its query; a share key that Skool repeats in an import error is
  blanked; upload errors show only the storage's code and message. Network
  errors of the video host and the buildId page are now `SkoolHTTPError`.
  The address pattern runs in linear time and knows quoted local parts.
- **A calendar draft shows the body that is sent.** `create_calendar_event`
  and `update_calendar_event` build draft and request from the same place;
  only `group_id` is a named placeholder, because a draft never contacts
  Skool.
- **Batch jobs stop when Skool turns them away.** `pull_to_vault`, the CLI
  `pull` and `snapshot` end at the first 401, 403 or 429 (also a 429 with an
  empty body) and at a 202 that is still there after the retries. What was
  written stays, the message says how far the job got.
- **Slug, handle, post name and the member filters cannot steer a page
  request.** They are encoded like the ids; real values go out byte for
  byte as before, blank text or only dots is refused before anything is sent.
- **Wording says only what was observed.** The two-level comment rule is
  catknows' own rule from one write test, the form limits are named as
  Skool's form limits, and the docs say the `Authorization` header is
  catknows' own and not something Skool's browser client sends.
- Names of other people and communities are gone from code, tests and docs.

## 2026-11-12

### Changed
- **Join requests hide email addresses unless you ask.** `list_join_requests`
  shows an applicant's email as `a***@example.com`, in the email answer and in
  any answer that holds an address, and so does the draft of
  `review_join_request`. Names, locations, sources and answers are unchanged.
  To see the addresses (to write to an applicant, say), call
  `list_join_requests` with `reveal_email=true`. The search matches what is
  shown, so a masked call finds nobody by address.
- **Member records and vault notes no longer have an `email` field.** Skool
  sends it empty today; if it ever fills it, it stays out of tool results and
  out of the notes `pull_to_vault` writes. Notes written earlier keep what
  they have.

### Fixed
- **`raw=True` no longer hands out what only admins see about a member.**
  The join answers, the email they answered, where they came from and where
  they were, who approved them, how often they applied and an on-PC flag are
  removed from every raw result, next to the credential fields that were
  already removed.

## 2026-10-11

### Added
- **`get_leaderboard`: a community's leaderboard.** The same view as the
  Leaderboards page: the top 10 for all time, the last 30 days or the last
  7 days (`period`), with rank, name, points and level. Also your own rank,
  your level and how many points you still need for the next one, plus the
  community's level names, the share of members on each level and what a
  level unlocks. Skool shows only the top 10, so that is all there is.
  Owners and admins have no rank on the board. Asked for by a member.

### Fixed
- **"No access" is reported again for private communities.** Skool
  changed the page it sends when you're not a member, and catknows had
  stopped recognising it: members, posts and other members-only reads
  of a private community you haven't joined came back empty instead of
  saying you have no access. They say so again.
- **200 is a batch, not the end of the list.** `list_members`, `list_posts`
  (also with `author`) and `get_follows` still return at most 200 records per
  call, but they now take `offset`, and when more are there the
  `limit_capped` entry says `next_offset`. Call again with that offset for the
  next 200, until no marker comes back. A member with 300 posts or 210
  followers is now readable in full. `get_follows` reads everyone by default
  (it stopped at 200 before, without saying so). The marker only appears when
  something was actually held back. Reported by a member.

## 2026-09-22

### Added
- **All posts by one member.** `list_posts` takes `author`: a Skool handle
  or a full name ("Niklas Schröer"), and returns every post that person
  created in the community, and only those. Searching for the name finds
  more, because it also matches other people's posts where the person is
  @mentioned or commented. If a name fits several members, you get their
  handles to pick from. Asked for by a member.
- **Drafts in your own voice.** Point `CATKNOWS_VOICE_FILE` at a short
  Markdown file describing how you write (language, length, emojis, words
  you'd never use). Every post, comment, DM and edit draft then carries it,
  and your AI is told to run its humanizer pass with it before showing you
  the text. If the file goes missing, the draft says so instead of quietly
  writing in a generic voice. Leave it unset and nothing changes.
- **`get_revenue_leaderboard`: who earns the most on Skool.** The leaderboard
  in the Skoolers community, top 100 overall or the top 50 of a category you
  name ("hobbies", "tech"). Each row has the community, its owner with their
  revenue badge, monthly revenue and its growth in dollars, and traffic.
- **Join requests: read, search, approve or decline.** `list_join_requests`
  shows who is waiting, with their answers to your join questions, where they
  found you and Skool's own spam flag, and can search names and answers.
  `review_join_request` approves or declines one person, draft-first like
  every other write. It refuses anyone who is not in the queue right now,
  because the same Skool call can change an existing member's role.
- **`get_growth`: your community's dashboard numbers.** Visitors, signups and
  conversion rate for the last 30 days, where signups come from (Skool
  network, affiliates, direct), signups per day and members per month since
  you started, the same figures as the Dashboard tab in your community
  settings. Retention and MRR charts on request. Owner/admin only. The
  snapshot job can write them down daily (`--growth SLUG`), because Skool
  itself only ever shows the last 30 days.
- **Let Skool do the filtering: sorted, unread and per-category posts.**
  `list_posts` now takes `sort` (latest activity, newest, or top of the
  day/week/month/year/all time), `unread_only` (just the posts you haven't
  opened) and `category` by its name, like "feedback". Each post also says
  its category and whether it has new comments. Asking for "what's unread"
  now fetches those two posts instead of the whole feed.
- **`search_community`: Skool's own search, for posts and members.** Find
  posts about a topic or a member by name without listing everything first.
- **`get_notifications`: your Skool bell, readable.** Ask "what just
  happened?" and the AI gets the same list the bell shows: who did what, when,
  in which community, with a short preview. Every entry says what it points
  at, so the AI can open the post or the comment thread right away. Reading
  it does not mark anything as read. Filters: one community, or one of
  Skool's tabs (mentions, comments, following, requests, new posts,
  recordings). Measured against Skool's own website on 22.09.

### Changed
- **Writes are now at least 15 seconds apart.** Two posts, comments, DMs or
  edits from the same Skool account wait for each other, across every tool in
  the same running server; different accounts don't slow each other down. It is a fixed pause, not a random one: the point is a calm
  pace, not hiding that a tool is posting. Reading is never slowed down.
  Override with `CATKNOWS_WRITE_GAP_S` (seconds). Replaces the old "no
  throttle" rule; decision Niklas, 22.09.

## 2026-08-19

### Fixed
- **Courses in communities you have not joined are readable again.**
  `get_course_tree` only ever asked Skool's api2, which requires membership and
  refuses `401 action not permitted` for **every** course of a non-member, open
  ones included — while `get_classroom` (a different route) happily listed those
  same courses with `hasAccess: 1`. "The list works but the tree 401s" therefore
  looked like a broken endpoint and was a locked door. The tool now takes a
  `community_slug` and falls back to the classroom page, which is the route the
  Skool website itself uses and shows whatever the community publishes.
  `docs/API.md` §7.1 called api2 "the ONLY module read" — that was measured on
  own communities only, and is now corrected. Verified against `wealthpack` and
  `skooligans` (neither joined) and against member communities on both routes.
  (Reported by a member)
- **A 401 no longer always blames your session.** `_auth_rejected` sent everyone
  to "reconnect your Skool login", including the case where the login is fine
  and the account simply isn't in the community — which no re-login can fix.
  It now forks on Skool's `action not permitted` body and says which of the two
  it is. (A member re-connected twice on that wrong advice.)

### Added
- **Drafts that carry prose ask the calling model to humanize them first.**
  `create_post`, `create_comment`, `edit_post`, `edit_comment`, `send_dm`,
  `create_course`, `create_course_item` and `update_course_item` return a
  `before_you_show_this` instruction: strip em dashes, bold label lists, stock
  AI words and forced triples, keep every fact, then show the user. The server
  has no model of its own, so this is the only point where the pass can happen.
  Settings-only drafts (a privacy flag, a move, a delete) skip it. Patterns from
  Wikipedia's "Signs of AI writing" via
  [humanizer](https://github.com/blader/humanizer) (MIT). New helper `_draft()`
  keeps all draft returns in one shape.

## 2026-08-17

### Added
- **catknows can read the transcript of a Skool-hosted video.** New
  `get_video_transcript`: it reads the captions Skool's own player uses, so
  nothing is downloaded and no transcription runs on your machine. You get the
  full text plus timestamped cues, which is enough to ask an AI what was said
  in a lesson, or to search a video without watching it. Two honest limits, both
  measured rather than assumed: a video with **no audio track** has no captions
  at all and comes back `has_transcript: false`, and videos merely **embedded**
  from YouTube, Loom or Vimeo are not Skool-hosted, so they are not covered —
  each of those platforms has its own transcript route. Verified across four
  communities. (Requested by a member)
- **Post attachments now come with a filename and a working download link.**
  New `get_post` returns one post with its `files[]` — name, content type and a
  URL your AI can fetch directly. Until now a post carried only an opaque
  attachment id, so a PDF someone attached to a post was visible but unreadable;
  the same information had been available for DM attachments all along. Verified
  on a live 60 KB PDF. (Reported by a member)
- **Posts and comments can now be edited and deleted: `edit_post`,
  `edit_comment`, `delete_post`, `delete_comment`.** Deleting was already
  measured; editing had never been seen in Skool's traffic, so it was captured
  from the browser first: `POST /posts/{id}/update` with a flat body (no
  `metadata` wrapper and no `group_id`, unlike creating), and `DELETE
  /posts/{id}` for both posts and comments, because a comment is a post.
  Skool's editor sends every field on every save, so a field left out is
  cleared rather than kept, which would make "change the text" silently drop a
  post's category and attachments. catknows reads the current post back and
  only replaces what you actually passed. Edits are draft-first and show old
  versus new; deletes need an explicit confirm and first show the title and
  text that would disappear. Verified end to end on throwaway objects in a test
  community: edit kept the category, delete answered 404 afterwards. Deleting
  somebody else's post needs moderator rights and is untested. (Requested by
  a member)
- **`list_my_communities` now tells you which communities are archived, and
  writes into one refuse up front.** Skool states the state twice (`archived:
  true` alongside `metadata.archived: 1`) and the compact record passed on
  neither, so an archived community was indistinguishable from a live one until
  a post failed. An archived community stays fully readable and only writing is
  off, so reads are untouched: `create_post`, `create_comment`, `create_poll`
  and `create_course` now stop with "this community is archived" instead of
  letting Skool reject the write with an error that looked like a catknows bug.
  The check reads the group payload the write path already fetches, so it costs
  no extra request. Verified live on 53 communities, 2 archived. (Requested by
  a member)

### Fixed
- **A trend snapshot taken with an expired login no longer looks like a
  measurement.** `python -m catknows.snapshot` appends one line per community
  per run. When the stored session had gone stale, Skool still answered `200`
  with an empty payload, so the run wrote a row with `null` in every field —
  members, posts, plan, all of it — and exited `0`. Scheduled daily, that fills
  the series with placeholders that are indistinguishable from a community
  whose numbers really were unavailable, and the scheduler shows a green tick
  the whole time. The snapshot now refuses to write such a row and says the
  session likely expired; if nothing at all could be collected it exits non-zero
  so a scheduled run is visibly red. **If you already have `null` rows in
  `<vault>/trends/*.jsonl`, they are gaps, not data — drop them before charting
  anything.** Snapshots are not backfillable: a day without one is gone.
- **Asking for more members or posts than one call can return now says it was
  capped.** `list_members` and `list_posts` return at most 200 records per call
  (30 with `raw=true`) so the response fits the tool-result size limit. That cap
  is deliberate and it stays, but it was silent: asking a 592-member community
  for 650 returned exactly 200 rows and nothing marked them as a partial list,
  which reads as "that is everyone". Both tools now append a final
  `{"limit_capped": true, "requested": 650, "returned": 200, ...}` entry with a
  pointer to narrowing the query instead of raising `limit`. The existing
  `incomplete` marker never covered this: it reports Skool cutting the page walk
  short, not catknows lowering the limit, which is exactly the gap this landed
  in. Verified live on `hoomans`: `limit=250` returns 200 unique members plus the
  marker. (Reported by a member)
- **The streamed Skool login now works from a touchscreen keyboard.** Typing
  was wired to the streamed `<img>` itself, and a phone only raises its
  on-screen keyboard for an editable element — an image is not one, so on
  mobile the keyboard mostly never appeared at all. A hidden input field now
  takes the focus and forwards typing (autocorrect and IME composition
  included) as CDP `Input.insertText`; special keys stay on the key-event
  path. Covered by tests that drive the real page script in Chromium, locally
  and on the box; the one thing no automated browser can prove is a phone's
  own keyboard appearing, so a real-device confirmation is still open.
  (Reported by a member)
- **A missing membership row no longer poses as a founding-date join.**
  `metadata.member` carries both your role and your real join date. When it was
  absent, `joined_at` silently fell back to the community's founding date and
  `role` defaulted to `member`. Both read like facts and neither was measured,
  which is how a community you joined last year could report a 2019 join.
  `joined_at` is now `None` in that case and the record carries an `incomplete`
  note saying why. A gap is honest; a plausible wrong date hid this for two
  weeks. Owners keep a trustworthy role, it comes from `metadata.owner`.
  Measured over 26 live communities first: `metadata.member` is present and
  parseable in all 26, so this changes no real output. It closes the blind
  case, it does not fix a live miss. (Reported by a member)

### Note
- **Roles are per account, so two people can measure the same tool and both be
  right.** `list_my_communities` reporting `member` for a community where
  someone else sees `group-admin` is not a bug when the two accounts hold
  different roles there. Verified live: `list_members` with the `admins` filter
  lists 8 admins/moderators of `hoomans`, and the account behind a
  contradicting measurement was simply not one of them. When a role looks
  wrong, compare against `list_members --filters admins` for the same account
  before assuming the parser is at fault.

## 2026-08-16

### Documentation
- **Attaching a file works differently on the hosted service, and now says so.**
  `create_post` reads attachment paths on the *server*, so a path on your own
  machine is invisible to the hosted deployment — the attachment silently never
  appears. Hosted users attach media in Skool's own editor instead; self-hosted
  users pass local paths as before. A `.gif` uploads and animates fine either
  way (verified live).
- **`DELETE /posts/{id}` is verified, not guessed.** docs/API.md §5.9 listed
  deleting a post under "not documented, confirm it yourself". It is measured
  now: empty 200, same header set as every other write, post and attachment
  gone from the feed immediately. Editing a post and casting a like remain
  unverified.
- **The `privacy` field on `about.json` does not tell you if a group is
  private.** It was documented as `1 = private, 2 = public`. Measured live, a
  public community and a paid private one both return `1` — and the same public
  community returned `1` and then `0` a few hours later. `get_community_about`
  still passes the field through, but nothing should read it as a privacy flag.

## 2026-08-15

### Fixed
- **A truncated member list now says so instead of looking complete.** Per
  community/role/session, Skool re-serves page 1 of the members list for
  every later page (measured live: the same fresh session walked a 592-member
  community fully but got page 1 repeated on a 5.5k community). The 14.08.
  dedupe stopped the duplicate rows, but the walk then ended silently at ~30
  members — a result that looked complete and wasn't, which is worse.
  `list_members` now appends a final `{"incomplete": true, ...}` entry (with
  pages served vs. total) whenever the walk ends early, and `pull_to_vault`
  reports `members_incomplete`. Regression test: `test_members_truncation.py`.
  (Reported by a member)
- **`list_members` no longer walks every page of huge communities.** A
  `limit=25` call on a 160k-member community tried to fetch all 5000+ pages
  before slicing; the walk now stops as soon as `limit` unique members are
  collected.
- **The `t=active` story is resolved: Skool changed it server-side.** On
  2026-08-12 the parameter measured 404 for everyone, owners included; on
  2026-08-15 it measures 200 for everyone and returns exactly the default
  view. Both datasets were honest — Skool moved between them, which a
  member's browser captures were the first to show. catknows keeps not
  sending it (it buys nothing and has flipped once already). The
  lifecycle/status/sort filter grammar works for regular members too;
  documented in docs/API.md §1.1 for a future filter interface.
- **401/403 errors now explain the real fix for both deployments.** The old
  message said "delete the profile dir", which hosted users can't do. It now
  points hosted users at reconnecting their Skool login and explains that the
  WAF token can go stale while the login itself is still valid.
- **Hosted sessions now refresh their WAF token by themselves.** The token
  inside a stored session expires within hours while the Skool login stays
  valid for a year — and a stale token is what turns member-list requests
  into 403s and silent failures. Sessions older than four hours now get a
  silent server-side browser revisit (the same browser profile the streamed
  login left behind) before they're used, so hosted sessions stop aging into
  that state. Users who stored a cookie manually are unaffected — there is
  no browser profile to refresh from, and everything keeps working as before.

### Added
- **`list_members` can filter and sort now** — the full Skool members query
  model, mapped and verified by a member's report (2026-08-14) and measured
  live: `lifecycle` (active/cancelling/churned/banned), `sort`
  (newest/last_active/most_points), `filters` (comma-separated flags:
  admins, online, trials, monthly, annual, one_time, free — AND-combined),
  `tiers` (comma-separated, OR-combined) and `course_ids` (comma-separated,
  AND-combined; ids from `get_classroom`). Works for regular members, not
  just admins. Unknown values fail with a clear error instead of Skool's
  misleading 404. Note the Skool-native asymmetry: "annual OR free" needs
  two calls, merged by the caller. (Spec: a member's PDF — thanks!)
- **Native polls** — `create_post` takes `poll_options` (2–10 comma-separated
  answers) and creates a real Skool poll widget on the post, no more "vote via
  comment" workarounds. Draft-first like every write: the poll is only created
  on Skool with `confirm=true`. Poll posts read back with their results too:
  normalized posts now carry `poll: [{option, votes}]`. Endpoint reference in
  [docs/API.md §5.5](docs/API.md); runnable proof: `test_poll_live.py`
  (verified live 2026-08-15).
- **Classroom management** — catknows can now build and maintain courses, not
  just read the tile list. New MCP tools: `get_course_tree` (the first way to
  read pages/modules at all — Skool's classroom payload only carries the
  tiles), and behind `CATKNOWS_ALLOW_WRITE=1`: `create_course`,
  `create_course_item` (folders and pages, plain text becomes Skool rich text
  automatically), `update_course_item`, `publish_course`, `move_course_item`
  and `delete_course_item`. All writes are draft-first (`confirm=true` to
  execute); new courses start as invisible drafts by default.
  The full endpoint reference — including the traps: Skool silently resets a
  course's `privacy` on partial updates (guarded here), deleting a folder
  *lifts* its pages instead of deleting them, and deleting a whole course
  needs an email-verified `client_id` — is documented in
  [docs/API.md §7](docs/API.md); the runnable proof is
  `test_classroom_live.py`.
- `get_classroom` now includes each course's `id` (needed by the tools above)
  and `is_draft` flag.

### Fixed
- **A comma inside a poll option silently split it in two.** `poll_options`,
  `attachments`, `labels` and `video_links` are comma-separated strings (MCP
  arguments are flat text), and the split had no escape: the option
  "Yes, the cat has served me" was posted as two separate options. Nothing
  complained, because three options are still inside the valid 2–10 range.
  A comma can now be escaped as `\,` in any of these arguments — plain
  `"a,b"` splits exactly as before, so no existing call changes. The
  option-count error now also prints the parsed list and names the escape,
  and the tool description says to check the draft's option list before
  confirming.
- `send_dm` with attachments died with `HTTP 400: invalid limit: 100` before
  sending anything: the internal channel lookup listed `/self/chat-channels`
  with `limit=100`, but Skool refuses anything above 30 (measured live: 30 ok,
  31 already fails) — and a one-shot listing could never find channels beyond
  its window anyway (accounts can hold hundreds). The group_id now comes off
  the channel itself via the messages endpoint: one call, works for any number
  of channels. Regression test: `test_send_dm_attachment_lookup.py`.
  (Reported by a member)

## 2026-08-14

### Added
- **catknows as a hosted service**: [catknows.app](https://catknows.app) — sign
  up, confirm your address, connect Skool in a browser that runs on the server,
  and add `https://mcp.catknows.app/mcp` to your AI client. No install, no
  Python, no terminal. Sign-up is self-service; the local GitHub version stays
  free and needs no account at all.
- `read_dms`: read a whole DM conversation, not just the last line per channel.
  Skool's endpoint caps a single request at 50 messages and only goes further
  via a per-message cursor — catknows walks it for you. Verified on a real
  channel spanning ~21 months: 51 messages before, 248 after.
- **Attachments on writes**: `create_post`, `create_comment` and `send_dm` take
  an `attachments` list of local file paths. With `confirm=false` nothing is
  uploaded — the preview only states name, type and size, so a wrong path fails
  there instead of halfway through a confirmed post.

### Fixed
- `list_my_communities` reported `member` for every community, including the
  ones you run. Skool's payload has no `role` field at that level at all; the
  real membership row sits in `metadata.member` as a JSON string. Admin,
  moderator and owner now come through correctly.
- `list_my_communities` showed the community's **founding** date as your
  `joined_at`. Now it's your actual join date — a community founded in 2021 that
  you joined in 2024 says 2024.
- `list_members` returned duplicates instead of paginating: past member 30,
  Skool re-serves page 1 to non-admins, so a walk of 65 came back as 65 rows of
  which only ~30 were distinct. Members are now deduped by id, like posts.
  Fewer rows, all of them real.
- Role names differed per tool — `list_my_communities` said `admin` while
  `list_members` and `get_member_profile` said `group-admin`. All paths share
  one mapping now, so filtering for admins gives the same answer everywhere.

## 2026-08-10

### Added
- `get_discovery_rank` is back: your own community's true discovery
  standing — overall rank (works beyond the top-1000 board), category +
  category rank, visibility, language and growth-boost status. The old
  per-community endpoint was thought WAF-blocked; that block died with the
  TLS-fingerprint fix in August.
- `get_community_about` now decodes all five Skool pricing models —
  `free` / `paid` / `freemium` / `tiers` / `one_time` — instead of a bare
  number, and exposes a new `tiers` field (tier names + benefits) for
  freemium and tiered communities. Verified against all 1000 discovery-board
  communities; older groups without a model set safely return `null`.

### Fixed
- `get_discovery` returned `rank: 0` for every community — Skool stopped
  populating the rank field, so catknows now derives the ordinal from the
  page order (page 1 → 1–30, page 34 → 991–1000). Verified across pages
  1, 2 and 34. (Reported by a member's clean-room diagnostic — thanks!)
- Freemium communities showed `membership_model: 3` with `price: null`,
  which looked broken. Cause: Skool's About payload never carries tier
  amounts for freemium — joining is free and the tiers ARE the pricing.
  The model is now labeled, tiers are listed, and for `tiers` communities
  the entry price comes through correctly.

## 2026-08-09

### Added
- **Updates from ANY AI client**: new `update_catknows` MCP tool — ask
  ChatGPT (or any connected AI) to update catknows; without `confirm` it
  only shows what's new, nothing changes. Same engine as the new
  `python -m catknows.update` one-liner. Both refuse to touch local
  changes and remind you to reconnect afterwards.
- **Agent workspace catalog** (`workspaces/`): 21 ready-to-use agents for
  Skool jobs — members, posts, classroom, research, calendar, reports
  (`read/`, look-only) and acting agents (`write/`: feedback triage → GitHub
  issues, publish a post, send a DM, report a bug). Every write agent
  enforces the WRITE RULE: nothing is sent, posted, or created until you
  approved the exact content. Start at `workspaces/START-HERE.md`; personal
  setup lives in gitignored `workspaces/_config/me.md`.
- **Vault librarian scaffold**: every new vault gets a `CLAUDE.md` with
  knowledge-base rules (source of truth, distill don't dump, append-only).
- **Trend snapshots**: `python -m catknows.snapshot --vault ./vault <slugs>
  [--discovery]` appends dated member/activity numbers to
  `<vault>/trends/*.jsonl` — headless, scheduler-friendly, your growth
  curves build themselves.
- **Speed**: in-process read cache (repeat calls ~instant; writes invalidate
  it; tune via `CATKNOWS_CACHE_TTL`), compact `get_classroom` (−98% payload),
  `CATKNOWS_PAGE_DELAY` knob for paginated pulls.

### Fixed
- `get_post_comments` returned blank `text` and `created_at: null` — the
  comment body lives in `metadata.content`, timestamps are ISO strings.
  (Reported by a member — thanks!)
- `list_posts` dropped post title and body (only the URL slug survived);
  vault notes now carry real titles and full post text.

## 2026-08-08

### Fixed
- **403/WAF rejection on comments and likes**: AWS WAF fingerprints the TLS
  handshake itself, so headers alone can never pass. catknows now sends a
  real Chrome TLS handshake via `curl_cffi`. (Reported by a member.)
- **Posts capped at 32 with duplicates**: the feed hides its page count;
  catknows now walks every page and dedupes by post id — verified complete
  on communities with 700+ and 1,300+ posts. (Reported by a member.)

## 2026-08-07

### Added
- **MCP server**: catknows becomes the bridge between Skool and any
  MCP-capable AI (Claude, ChatGPT, Cursor, …). 13 read tools; write tools
  (post, DM) exist only with `CATKNOWS_ALLOW_WRITE=1` and draft first.
- `/catknows-update` skill: pull, reinstall, health-check in one command.

### Fixed
- Member points were always 0 (wrong field) — rankings work now.
- Oversized responses errored instead of returning data — results are
  capped and compact.
- Discovery leaderboard 403 — rerouted to the working top-1000 endpoint.
- First-login hang; clearer "not a member" error instead of a bare 404.
