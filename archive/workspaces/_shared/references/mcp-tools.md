# catknows MCP tools — cheatsheet

The only way workspaces touch Skool. Never import the Python client directly.
`community_slug` is the part after `skool.com/` in the URL.

## Read tools (always available)

| Tool | Args | Returns |
|---|---|---|
| `login_to_skool` | – | call once if other tools report auth errors |
| `list_my_communities` | – | every community YOUR account is in: slug, display name, your role (owner/admin/moderator/member), member count. **Start here when the job has no slug yet** — every other tool needs one |
| `list_members` | slug, limit=25, offset=0, filters="", levels="", inactive_days=0 | `inactive_days=365` keeps only members not active for a year (walks the whole list). name, handle, role, points, level, last-active (most recently active first). `levels="1,2"` keeps only members on those levels. For an admin each row also has `member_id` and, where Skool sends billing marks, `tier`, `pays`, `payment_failed`, `cancelling`, `paid_until`, `lifetime_value`: "whose payment failed?" is `payment_failed` true |
| `list_posts` | slug, limit=25, sort=activity\|new\|top_day\|top_week\|top_month\|top_year\|top_all, unread_only=false, category="", author="", offset=0, unanswered=false | title, author, likes, comment count, content, **post id**, `category`, `has_new_comments`. **Filter here instead of reading everything:** `unread_only` = only posts you haven't opened, `category` by name ("feedback"), `author` = every post one member created (@handle or full name) — use this, not `search_community`, for "all posts by X". `unanswered=true` keeps the posts read that have no comment yet ("answer the unanswered posts" in one call). Rows are lean: no group/root ids, empty poll, files or video ids are left out, `has_new_comments` only when true, `attachments` is a count; a body over 1,000 characters is cut and says `truncated` (`get_post` has it whole) |
| `search_community` | slug, query, kind=posts\|members, page=1 | Skool's own search in one community: posts (10 per page, `pages`) or members (same fields as list_members + `member_id`; matches name or bio). `search_members` is the quick name lookup |
| `search_members` | slug, query, limit=7 | find people by name with Skool's `@mention` search: the same fields as `list_members` (id, handle, name, points, level, bio), **no email or other contact data**. `query` is required (a person search, not a member list). catknows asks Skool for 7 hits and there is no paging (it sends only the request Skool's own page sends); `limit` (1 to 7) only shortens the answer, a larger value is lowered to 7 and a `limit_capped` entry says so, so **narrow the query** to find someone further down. `has_more` comes back only if Skool sends it. For a member's id on a membership (approve, role) use `search_community kind=members`; `role` and `group_id` here are passed on as delivered, and an empty one means "not delivered", not "no role". Names and bios are personal data: use them for the task, do not collect them. Not run live yet (docs/API.md §5.13) |
| `get_file_download_url` | file_id, expire=0 | a download link for ONE uploaded file (document, image) by its file id, as `download_url`. **It is an access link:** fetch what you need, never paste it into a post, DM or note, never keep it; catknows writes it nowhere (no audit line, no error text). Try `get_post`'s `files[].url` first. Only one `https://` text without white space counts as a link; anything else (HTML, `in-progress`, `http://`) is an error that does not show the answer. `expire` 0 = not sent; Skool's name for it is `expireSecs` but the unit and the range are **not verified**. Files only, no video (admin right in Skool, not offered). Not run live yet (docs/API.md §5.13) |
| `get_post` | slug, post_name | ONE post incl. file attachments (name, type, download URL) + video ids. The post LIST carries only attachment ids — the downloadable URL exists **only here** |
| `get_post_comments` | slug, post_id | full nested comment thread (post_id from `list_posts`) |
| `get_post_likes` | slug, post_id, limit=10, cursor="", tab="upvotes" | ONE page of the users who liked the post: `likes` (handle, first/last name), `has_more`, `cursor`, `total_upvotes`, `total_downvotes`. **Everyone, not just 10:** call again with `cursor` = the `cursor` of the last answer until `has_more` is false. The website asks for 10; the highest `limit` Skool accepts is not measured |
| `get_video_transcript` | slug, post_name | spoken transcript of a post's Skool-hosted video(s): full text + timestamped cues. Silent videos return has_transcript=false; embedded YouTube/Loom/Vimeo is NOT covered (see skool-quirks.md) |
| `get_member_profile` | user_name, slug | bio, socials, stats (user_name = Skool handle) |
| `get_member_course_progress` | slug, member_id | admin only: per course the lessons, how many this member completed, percent, and whether they have access (`member_id` from `list_members`) |
| `get_member_invoices` | slug, member_id, invoice_id="", limit=10, offset=0, product_type="" | admin only: this member's invoices in your community: amount, currency, status, charge attempts, dates, refunded/disputed; `invoice_id` adds fees and the decline code. Never card data or e-mail addresses |
| `get_follows` | user_name, direction=followers\|following, limit=1000, offset=0 | who follows that user / whom they follow: name, handle, bio, location, `you_follow`. Works on any profile, no slug needed. `total` = Skool's count |
| `get_community_about` | slug (or up to 5, comma-separated) | public profile incl. `about_text` (the About page text), pricing model + `tiers` (per product: `tier`, `benefits`, `active`; free and freemium communities end with a `tier: "free"` entry), `images` (icon, favicon, cover, cover_small addresses) and `media` (the About strip: attachment_id, kind, url) — works WITHOUT membership (see skool-quirks.md). Several slugs answer `{communities: [...]}`, one About or one `error` per community (a 429 stops the rest: `not_requested`) |
| `get_community_rules` | slug | the community's rules as Skool sends them: **raw** (through the secret scrub, nothing renamed or filled in). The page reads a `rules` list with a `title` and a `content` per rule, but the answer's shape was **not run live**. It is what every member sees. Archived communities stay readable. Writing rules is not available. Not run live yet (docs/API.md §1.11) |
| `get_community_levels` | slug | what the community calls its levels, as Skool sends it: **raw**, through the scrub, not reshaped (the Leaderboards page shows `[{number, title, …}]` to every member; that this call answers the same is **not verified**). `get_leaderboard` carries level names with each level's share of members and unlocks too. Renaming a level is not available. Not run live yet (docs/API.md §1.11) |
| `get_join_questions` | slug | the questions the community asks people who request to join: `enabled` (switched on or not), `updated_at` and `questions` (`index`, `question`, `type` = `text`, `options` (multiple choice) or `email`, `options`). Works WITHOUT membership. Never the answers people gave (a pending request's answers are in `list_join_requests`) (docs/API.md §6.5d) |
| `get_discovery` | page=1, query="" | one page (~30) of Skool's top-1000 board; pages 1–34; filter locally. `query` searches like the discovery page's search box |
| `get_revenue_leaderboard` | category="", limit=100 | Skool's top-earning communities (the Skoolers "games" board): top 100 overall or top 50 of a category (name like "hobbies"). Global + category rank, community, owner with revenue badge, `mrr_usd`, `mrr_growth_usd`, traffic. Nothing beyond those. `me` = your own global and category rank and MRR. Not a member of Skoolers: `status: "not available"` with the reason, no error |
| `get_leaderboard` | slug, period="all"\|"30d"\|"7d" | a community's points leaderboard as on its Leaderboards page: top 10 (all Skool shows) with rank, handle, name, points in the period, level; `me` = your rank, level, points to the next level (rank null for owners/admins); `levels` = level names, share of members, unlocks. Private communities: members only |
| `get_discovery_rank` | slug | YOUR community's true overall + category rank (owner only, works beyond top 1000) |
| `get_classroom` | slug | compact course list: title, description, module count, access (no module detail — see skool-quirks.md) |
| `get_course_tree` | course_id, community_slug="", pages="" | one course's full structure: folders + pages with ids, titles, order, draft state. `course_id` from `get_classroom`, or the course's **title** together with `community_slug` (resolved in the same call; a partial title says which course it read as `matched_course`; an unclear title is refused with the list of courses). Page bodies live here (`[v2]` TipTap, the form `update_course_item` takes back), not in the course list; child order = display order. **To read a course, pass `pages`** (`"all"`, `"1-10"` or a folder id): pages in order as plain text, uploaded lesson videos with their transcript (needs `community_slug`), about 60,000 characters per answer, `next` names the pages that follow. **Pass `community_slug` for a community you have not joined** — Skool's API refuses those, and only the classroom page shows what the community publishes (see skool-quirks.md) |
| `get_calendar` | slug, cal_date=0 | events with `event_id`, `occurrence_id` (series only) and `cover_image`; cal_date = unix ts for a future month |
| `get_community_report` | slug, charts="" | **"how is my community doing" in one call**: `about` (members, online, posts, courses, price), `growth` (visitors, signups, `conversion_rate`, new MRR, members per month), `activity` (members and active members now / 30 days ago), `members` (5 newest with `joined_at`, the cancelling ones with `paid_until`), `rank`, `leaderboard` (30-day top 5 + `me`), `posts` (last 30: this week, comments, likes, `unanswered` + 5 of them, top 3). Owner/admin sections say `not_available` for other accounts: the member list's first page carries Skool's own `isAdmin`, so a member's report calls no admin endpoint; a section that fails carries `error` and the rest still comes; on 429 and the like the report stops (`stopped`, later sections `not_requested`). `charts` adds dashboard charts: signups_by_source, signups_by_day, retention_members, retention_cohorts, mrr, mrr_cashflow, mrr_unit |
| `list_join_requests` | slug, query="", page=1, reveal_email=false | pending join requests (owner/moderator): name, bio, when, location, source, Skool's `risk_flag`, every answered join question, `member_id`. Email addresses (`email_answer`, email-type answers, any address in an answer) come out **masked** (`a***@example.com`); `reveal_email=true` prints them in full — only when the owner asked for the addresses. `query` searches names and answers as printed, so a masked call finds no address |
| `list_chat_channels` | offset, limit=30, unread_only=false | your DM channels (limit above 30 is refused), compact: `id`, `with` (user_id, handle, name), `last_message` (first 200 characters, `at`), `unread_for_me`, `read_receipt` (`last_message_from` me/them, `read_by_recipient` true/false when your message is the last one, null when they wrote last, `read_at_latest` = the read moment or later). `unread_only=true` = only channels with unread messages; none unread gives an empty `channels` list. Whole messages: `read_dms` |
| `read_dms` | channel_id, count=30 | full message history of one channel, oldest→newest: who wrote what, when, plus attachment file names + urls. Pages back through the whole conversation — Skool caps a single read at 50, this walks past it |
| `get_notifications` | limit=30, category="", community_slug="", cursor="" | your bell, newest first: kind, who, when, community slug, text preview, `target` (post_id, comment_id, post_name, url). **"What just happened?" starts here**, then read each target with `get_post` / `get_post_comments`. Does not mark anything read. limit max 30, older via `cursor`; category = mentions\|comments\|following\|requests\|new_posts\|recordings |
| `pull_to_vault` | slug, vault_dir, include_comments | full community → Obsidian Markdown vault. Stops with an error (in the comments loop: how far it got) on HTTP 401/403/429, a repeated 202 or Skool's security question and requests nothing more: tell the user, don't restart it |
| `get_notification_settings` | — | the account's own notification switches as `settings` (key → `on`/`off`): `chat-emails`, `new-follower`, `global-likes`. Change one with `set_notification_setting` |
| `get_sidebar_links` | slug | the community's sidebar links in order: `position` (1-based, what `edit_sidebar_link` takes), `label`, `url` |
| `update_catknows` | confirm=false | update the local install from GitHub — draft-first: without confirm it only reports what's new; after an update the human must reconnect their AI client |

On the **hosted** server (mcp.catknows.app) two more tools appear, neither
exists in a local install:
`forget_skool_session` deletes YOUR stored Skool session, tools stop working
until a new one is stored. `show_upgrade` (no arguments) shows the catknows
upgrade card in apps that support MCP Apps and answers with the free requests
left this month and the plans link; it reads nothing from Skool and costs no
request. Hosted accounts without Premium get 25 free tool calls a month per
Skool account; from the 20th on, results carry one line "x of 25 free requests
left", and after the 25th every Skool tool answers with the plans link
(https://www.skool.com/cat-knows-1423/plans). Pass that link on as text.

## Write tools (exist only when the server runs with CATKNOWS_ALLOW_WRITE=1)

`create_post`, `create_comment`, `send_dm`, `review_join_request` (approve/decline one `member_id` from `list_join_requests`) — all draft-first: the first call
returns a preview, nothing is sent until called again with `confirm=true` after
the human approved the exact text. A confirmed write answers short: the
status, the result's id, name and title (a post also its `url`), not Skool's
whole object. The server enforces the order: a
`confirm=true` with arguments no draft showed in the last 30 minutes returns
that draft and writes nothing, and a confirm that went through cannot be
repeated without a new draft. Never set `notify_members` (it emails
everyone) unless the human explicitly asked for that.

`set_member_tier(slug, member_id, tier)` puts ONE member on `standard`,
`premium` or `vip` for free (admin only; `member_id` = the `skool_id` from
`list_members`). Draft-first; a member who pays is refused; `standard` takes a
gifted tier back. One member per call, and never a whole list in one go.

`remove_members(slug, member_ids)` removes members from the community (admin
only; `member_ids` = comma-separated `skool_id`s from `list_members`, at most 10
per call). They can ask to join again, it is not a ban. Draft-first: show the
list of names and last-active dates to the human; owner, admins, moderators,
payers and yourself are refused. Never remove anyone the human did not approve
by name or by an explicit rule ("inactive for a year").

`set_tier_benefits(slug, tier, benefits)` REPLACES the lines one tier shows on
the pricing cards (`free`, `standard`, `premium`, `vip`; admin with billing
rights). `benefits` is the whole new list: at most 6 lines, each at most 88
characters (an emoji counts 2), no line breaks or other control characters inside. Lines come back and go
out as Skool stores them, ending in `\n`; one ending in `\n\n` has an empty line
after it on the card, so keep that ending when you copy it. Only the tier's ACTIVE product
is changed; never a price, never a new product. Draft-first: the draft shows
`benefits_now` and `benefits_new`. After `confirm=true` it reads the tier back:
`benefits set`, or `SENT, NOT CONFIRMED` with `benefits_read_back`. Paid tiers
are verified live (2026-12-20); the free tier is not yet, and goes through
Skool's general group update: the tool compares the community before and after,
and `SENT, CHECK GROUP` with `group_changes` means other settings changed: tell
the human at once (docs/API.md §6.5c).

`set_join_questions(slug, questions=None, enabled=None, draft_id="")` REPLACES the questions
people answer when they request to join (admin), and/or switches them on or off.
`questions` is the whole new list in order, at most 3 of `{question, type,
options}`: `text`, `options` (multiple choice, 2 to 4 different options) or
`email` (one per community); only `options` takes options. A question at most
150 characters, an option at most 100 (an emoji counts 2), one line each.
Omit `questions` to keep them, omit `enabled` to keep the switch. The output
of `get_join_questions` can be passed back as it is. To remove every question
while they are on, pass `enabled=false` too. Draft-first: the draft shows
`questions_now`, `questions_new`, the planned `calls` (update by index, add at
the end, delete from the back, move to a neighbour, enable, disable),
`takes_about_seconds` and a `draft_id`. Confirm with the same arguments,
`confirm=true` and that `draft_id`; if Skool's list changed since the draft,
nothing is sent and a new draft comes back. The calls go out one by one, 15 s
apart (up to about a minute: never call again while it runs; applicants may
see in-between states while the questions stay on), and the questions are
read back: `join questions set`, `SENT, NOT CONFIRMED` with
`read_back`, or `STOPPED after k of n calls` when one failed: nothing after it
was sent and `read_back` shows where the list stands now. Tell the human at
once and never resend blindly. Not run live yet (docs/API.md §6.5d).

`create_comment(slug, post_id, content, parent_comment_id="")` covers both
cases: leave `parent_comment_id` empty to comment under the post, set it to a
comment id (from `get_post_comments`) to reply beneath that comment. `post_id`
stays the post either way.

`create_post`, `create_comment` and `send_dm` take `attachments`: a
comma-separated list of **local file paths** (images, PDFs, …). Nothing is
uploaded while drafting — the preview just lists each file's name, type and
size, and a path that doesn't exist fails there rather than halfway through a
confirmed post.

### Changing and removing what exists

Same draft-first rule throughout: `confirm=false` changes nothing and returns
the current text next to the proposed one.

| Tool | Args | Does |
|---|---|---|
| `edit_post` | slug, post_id, title, content | edit title and/or body. Empty string = **unchanged**, not "blank it"; category and attachments survive |
| `edit_comment` | slug, comment_id, content | edit one comment/reply (`comment_id` from `get_post_comments`) |
| `delete_post` | slug, post_id, confirm | PERMANENT. The preview shows title + text so the human sees what disappears. Deleting someone else's post needs moderator rights and is untested |
| `delete_comment` | slug, comment_id, confirm | PERMANENT, same preview rule |

### Classroom

Ids come from `get_classroom` (courses) and `get_course_tree` (folders, pages).

| Tool | Args | Does |
|---|---|---|
| `create_course` | slug, title, description, privacy=0, min_access_level, min_tier, draft=true | new top-level course tile. privacy: 0 all members, 1 unlocks at level `min_access_level`, 2 private/tier-gated. `draft=true` keeps it INVISIBLE until `publish_course` |
| `create_course_item` | course_id, title, parent_id, folder=false, content, video_link | folder (`folder=true`) or page. `parent_id` empty = course root. `content` takes plain text; `video_link` embeds YouTube/Loom/Vimeo |
| `update_course_item` | item_id, title, content, privacy, … | rename/rewrite. Only what you pass changes: on confirm a page is read fresh from its course and keeps its title, text, video, typed transcript and attachments (the draft says so as `kept_on_confirm`). A page or folder needs its course read with `get_course_tree` first (a page made by `create_course_item` in the same session is known already); otherwise nothing is sent |
| `publish_course` | course_id, published=true | publish (**visible to all members**) or pull back to hidden draft |
| `move_course_item` | item_id, position | reorder among siblings (0-based). Does not change the parent: to move a page into a folder or out of it use `move_course_to_folder` (below; read from Skool's page code, **not run live yet**). Until that is tried, recreating the page in the target folder is the proven way |
| `delete_course_item` | item_id, client_id, confirm | PERMANENT. Deleting a COURSE needs `client_id` (32-hex, email-code check, docs/API.md §7.6). Deleting a FOLDER does not delete its pages — they move to the course root |

### Course settings, share key and import

Same draft-first rule: `confirm=false` changes nothing **and does not contact
Skool**, and every draft carries a fixed `not_verified` text: **show it to the human
with the draft.** Read from Skool's page code, **not yet run live** — try a throwaway
course in a private community first. Ids must be real text, not only dots.

| Tool | Args | Does |
|---|---|---|
| `set_course_drip` | course_id, enabled, days=0, confirm | drip (timed release) on or off for ONE page: with drip on, a member sees the page `days` days after joining. Skool's web client offers it in a **page's** menu, so `course_id` is a page id (from `get_course_tree`). `enabled=true` needs `days` 1 to 999, `enabled=false` needs none (Skool demands a number there too, catknows sends 1). No default direction. The draft shows the id, not the current setting |
| `move_course_to_folder` | course_id, parent_id, confirm | move a page into a folder, or back to the course root. `parent_id` = the folder's id (type `set` in `get_course_tree`), or the id of the course itself for "no folder". Sets the parent only: **where the page lands among its new siblings is not known**, `move_course_item` reorders afterwards. The web client moves pages only, never a folder into a folder; the two ids must differ |
| `create_course_share_key` | course_id, confirm | Skool's "Share course key" (owner only in the web client): returns the key as `code`. **The key is a credential**: whoever holds it can duplicate the whole course into any community. Give it only to the person the human names; never post, store or paste it. catknows keeps it out of its audit log and error texts; the answer of this tool is the one place it appears. Whether a second call gives the same key is not known |
| `import_course` | course_id, slug, clone_code, confirm | import a course INTO the community with a key its owner gave to the human. `clone_code` = the 64-character key; `course_id` = the **source** course = the first 32 characters of the key, and it must match (Skool's own form derives it that way). The draft shows the key's length, never the key. Skool copies on its side (1 import at a time); **whether the copy arrives as a draft or already visible to members is not known**: check `get_classroom` afterwards and unpublish it with `publish_course` if needed. Archived communities are refused |

Open: whether a
course or folder id works for the drip as well as a page id, where a moved page lands,
and whether importing needs a paid plan. Details: docs/API.md §7.8.

### Calendar

Same draft-first rule: `confirm=false` changes nothing **and does not contact
Skool**; the draft shows what would be sent and carries a fixed `not_verified`
text: **show it to the human with the draft.** Create, update and delete were
run live on 2026-12-10. The web
client offers these to community admins only. `event_id` must be real text, not
only dots; `from_occurrence_id`, when given, non-blank text.

| Tool | Args | Does |
|---|---|---|
| `create_calendar_event` | slug, title, start_time, end_time, description, timezone, reminder_disabled=-1, location_type=0, location_info, privacy, recurrence, cover_image, confirm | new event. Skool requires title, start_time, end_time and timezone. title ≤ 30 characters, description ≤ 300. Empty / 0 / -1 = not sent. `reminder_disabled`: 0 = reminder email 1 day before, 1 = none. `location_type`: 1 Zoom, 2 Meet, 3 Address, 4 Link (`location_info` = link or address), 5 Skool call, 6 Skool webinar (**5 and 6 take no `location_info`**). `privacy` and `recurrence` are JSON text (keys in the tool's description). `start_time`, `end_time`, `timezone` go to Skool exactly as passed, nothing is converted; run live: `2027-01-30T18:00:00+01:00` and `Europe/Berlin`. `cover_image` = path of one local picture (≤ 20 MB, best 1460 x 752 px, it is not cropped), uploaded only on confirm; the draft shows the file as `cover_image_file`. The draft's `event` is the request body, with `group_id` as a placeholder (looked up from the slug only on confirm) |
| `update_calendar_event` | slug, event_id, the same fields, from_occurrence_id, confirm | change an event. **Pass only what should change**: on confirm catknows reads the event and sends it back whole with the new values on top, so everything else stays (Skool itself resets what an update leaves out). A field cannot be emptied this way. `from_occurrence_id` empty = the whole event, set = that occurrence and all later ones of the series (Skool splits the series: they become a new event with a new id, and a `count` counts again). The draft contacts nobody and shows the ids and, as `event`, the new values only |
| `delete_calendar_event` | slug, event_id, from_occurrence_id, confirm | PERMANENT. `from_occurrence_id` empty = the whole event, every occurrence; set = that occurrence and all later ones. The draft shows the id and the scope, not the title — make sure the human knows which event it is. One occurrence alone cannot be changed or deleted (not built) |

`event_id` and `from_occurrence_id` come from `get_calendar` (`event_id`,
`occurrence_id`). Open: a delete with `from_occurrence_id`. Details: docs/API.md §5.11.

### Post actions, categories and the About text

Same draft-first rule: `confirm=false` changes nothing **and does not contact
Skool**; the draft shows what would be sent. For every action with a side effect
nobody has checked, the draft also carries a fixed `not_verified` text: **show it
to the human with the draft.** Read from Skool's page code, **not yet run live**
(the vote, pin, category and About calls also run in the author's own autopilot).
Every id must be real text, not only dots. The drafts show ids and the new text,
not the post's title or the current name, so make sure the human knows which post
or category it is.

| Tool | Args | Does |
|---|---|---|
| `vote_post` | slug, post_id, old="", new="up", confirm | like a post (`old=""`, `new="up"`) or take the like back (`old="up"`, `new=""`). Those are the only two values; no downvote; `old` and `new` must differ |
| `pin_post` | slug, post_id, pinned=true, confirm | pin a post to the top of the feed, `pinned=false` unpins it. Group admins in the web client. Pinning to a course page is not built |
| `edit_category` | slug, action=create\|rename\|move\|delete, category_id, display_name, default_sort, post_write_role, position, migrate_to, confirm | one tool for feed categories. `category_id` = the `category_id` of a `list_posts` row. **create**: `display_name` (≤ 30 characters, public; 10 categories is the form's limit, the server's is not known), `default_sort` `newest-cm` (Default), `newest`, `best-1w`, `best-1m`, `post_write_role` 4 members and admins may post, 3 admins only: **no defaults, pick them with the human**; the answer carries the new id. **rename**: only the name is sent, **whether Skool keeps the sort and write role is not verified**. **move**: `position` from 1, the draft shows the place it has now; Skool moves one place per request (about 15 s each). **delete** is PERMANENT: `migrate_to` = another category that gets its posts; empty only for a category without posts. The drafts show ids, not the name: make sure the human knows which category it is |
| `update_about_description` | slug, description, confirm | **REPLACES** the public About text with exactly `description` (a blank text is refused). The format Skool wants (plain text or `[v2]` TipTap) is not documented; Skool's editor stops at 1000 plain characters. The draft shows the new text only, so **read the current About text first and show both to the human**: `about_text` of `get_community_about` |
| `set_post_comments` | slug, post_id, enabled, confirm | comments off (`enabled=false`) or on for one post. No default. At least admins and moderators in the web client (the post's author: not known) |
| `pin_comment` | slug, post_id, comment_id, pinned=true, confirm | pin a comment under its post (`comment_id` from `get_post_comments`), `pinned=false` unpins. The web client allows one pinned comment per post; **what a second pin does is not verified** |
| `follow_post` | slug, post_id, follow=true, confirm | follow a post (the bell), `follow=false` stops |

Open: why the autopilot's `pinPost` got HTTP 400 once in 8 days (catknows sends
`{}` like the autopilot, Skool's own client sends no body), what Skool does with a
vote whose `old` is wrong, who the server really lets pin or switch comments,
and what each call answers. Details: docs/API.md §5.12.

### Read marks: chats and notifications

`mark_read` is one tool for every read mark. Same draft-first rule:
`confirm=false` changes nothing **and does not contact Skool**, and where the draft
carries a fixed `not_verified` text, **show it to the human with the draft.** Marks
change what looks *unread*: anything that polls unread chats (`list_chat_channels`
with `unread_only`) stops seeing them, so do not use them inside a flow that waits
for unread chats. Ids must be real text, not only dots.

| Tool | Args | Does |
|---|---|---|
| `mark_read` | kind=chat\|notification, id="", unread=false, slug="", category="", confirm | **with `id`**: ONE chat (`channel_id` from `list_chat_channels`) or ONE bell entry (`id` from `get_notifications`, looked up among the newest 150) as read, or with `unread=true` as unread. **Without `id`**: EVERY chat of the account (all communities, nothing can narrow it), or EVERY notification (all communities, or one `slug`; optional `category` as in `get_notifications`). **The "all" marks cannot be undone** (the notification one was never run live): say so in plain words before confirming. `slug`/`category` only narrow all notifications; `unread` needs an `id` |

Open: whether the other person sees a read mark, and what each call answers.
Details: docs/API.md §5.13, §5.14.

### Added 2026-12-19: first contact, notifications, pictures, profile, order

Same draft-first rule: `confirm=false` changes nothing, and where a draft carries a
`not_verified` text, **show it to the human with the draft.** What was run live and what
was not stands in docs/API.md §5.14.

| Tool | Args | Does |
|---|---|---|
| `start_dm` | slug, user_id, content, confirm | open the chat with ONE member you have no chat with yet, then send `content`. `slug` = a community you both are in. **A first message to a stranger is the riskiest thing an account can do on Skool: a few per day, never in a loop.** HTTP 429 = Skool's limit for new conversations: nothing was sent, stop for the day, do not retry. Returns `channel_id` and `new_conversation` (false = the chat existed, the message went into it). First contact itself is **not run live** |
| `set_notification_setting` | key, enabled, confirm | one account-wide switch: `chat-emails`, `new-follower`, `global-likes` |
| `set_community_images` | slug, icon="", cover="", favicon="", cover_small="", confirm | set the community's icon and/or cover. Each is a local file path (uploaded) or an `https://` address Skool already serves. The draft and the result carry the addresses in place before (`current` / `previous`): **keep them, that is the only way back.** `favicon`/`cover_small` only together with `icon`/`cover`, to put back exact old addresses |
| `edit_about_media` | slug, action=add\|move\|remove, image="", attachment_id="", move=-1, confirm | the About page's media strip. **add**: ONE picture (`image` = local file), at the end; videos are not built. **move**: one item one place, `move=-1` towards the front, `1` towards the back. **remove**: one item (the file stays on Skool's servers, the strip loses it). `attachment_id` from `get_community_about` → `media` |
| `update_my_profile` | bio, location, website, instagram, facebook, linkedin, twitter, youtube, tiktok, myers_briggs, confirm | change the OWN profile: only the fields you pass. Bio at most 150 characters, links must be `https://`. An empty value changes nothing (clearing a field is not built). Result carries `previous`. Name, e-mail, password and payment are out of reach on purpose |
| `duplicate_course_item` | item_id, confirm | duplicate one page or one folder (with its pages) next to the original; the copy is a **draft** named "(Copy) …". Not for whole courses |
| `edit_sidebar_link` | slug, action=add\|update\|delete, position=0, url="", label="", confirm | the community's sidebar links. **add**: `url` + `label` at the end. **update**: the link at `position` (from `get_sidebar_links`, 1-based); url and label are both sent, the draft shows the link now as `current`. **delete**: the link at `position` (the draft shows its label and address); the ones behind it move up by one, so read `get_sidebar_links` again before the next change |

## Rules of thumb

- `post_name` is NOT `post_id`. `get_post` and `get_video_transcript` want the
  URL slug (the `name` field from `list_posts`); every other post tool wants the
  Skool id. Both come from `list_posts` — pick the right column.
- No tool offers Skool's raw payload over MCP (the `raw` switch is Python
  only): the compact answers carry what a job needs.
- Big result got saved to a file instead? Query it with a script, don't read
  it whole.
- Keep limits small first; raise only when the job needs more.
- Reads are cached ~10 min in the server: calling the same tool twice is
  free — don't hoard results "to save requests". Chat channels are always
  live, and any write clears the cache. Guaranteed-fresh data →
  `CATKNOWS_CACHE_TTL=0` in the server env.
