# Tools

Generated from the served MCP catalog by `python test_mcp_tools_doc.py --write`;
do not edit by hand. The full description of each tool is what
`list_tools()` returns; this is the map.

36 tools by default, 76 with `CATKNOWS_ALLOW_WRITE=1`:
33 read, 3 local, 40 write.

- **read**: always on, only reads Skool (`_READ_ONLY`).
- **local**: always on, acts on this machine (login, vault, update).
- **write**: only with `CATKNOWS_ALLOW_WRITE=1`, acts as the user, draft
  first (`_DESTRUCTIVE`).

Arguments: `?` = optional.

| Tool | Kind | Arguments | What it does |
|---|---|---|---|
| `get_calendar` | read | community_slug, cal_date? | Get the community calendar: a compact list of events (title, start/end, description, location, cover). |
| `get_classroom` | read | community_slug, offset? | Get the community classroom: the course list with titles, descriptions, module counts and access flags. |
| `get_community_about` | read | community_slug | Get a community's public About info (description, About text, pricing, size, owner, media) — works without joining it. |
| `get_community_levels` | read | community_slug | Get a community's level names (what each of its 9 levels is called), as Skool sends them. |
| `get_community_report` | read | community_slug, charts? | How a community is doing, in one call: size, growth, activity, money, members coming and going, top members, recent posts, rank. |
| `get_community_rules` | read | community_slug | Get a community's rules (the list its members pick from when they report a post), as Skool sends them. |
| `get_course_tree` | read | course_id, community_slug?, pages? | Read one course's full structure: folders and pages with ids, titles, order and draft state. |
| `get_discovery` | read | page?, query? | Get one page (~30) of Skool's discovery board, or search it like the discovery page does. |
| `get_discovery_rank` | read | community_slug | Get YOUR community's discovery standing (owner only): overall rank + category rank. |
| `get_file_download_url` | read | file_id, expire? | Get a download link for one uploaded FILE (document, image, other attachment) by its file id. |
| `get_follows` | read | user_name, direction?, limit?, offset? | Who follows a Skool user (direction="followers") or whom they follow ("following"). |
| `get_join_questions` | read | community_slug | Get the questions a community asks people who request to join, and whether they are switched on. |
| `get_leaderboard` | read | community_slug, period? | A community's leaderboard: who has the most points. |
| `get_member_course_progress` | read | community_slug, member_id | How far ONE member is in each course of your community (admin only). |
| `get_member_invoices` | read | community_slug, member_id, invoice_id?, limit?, offset?, product_type? | One member's invoices and payment attempts in your community (admin only). |
| `get_member_profile` | read | user_name, community_slug, history_page | Get one member's profile, and with history_page all they wrote here plus your replies. user_name is their Skool handle. history_page=1: the newest 10 threads, go on with `next_page`. |
| `get_notification_settings` | read |  | Get the logged-in account's notification switches (chat-emails, new-follower, global-likes), each "on" or "off". |
| `get_notifications` | read | limit?, category?, community_slug?, cursor? | Your Skool notifications (the bell), newest first. |
| `get_post` | read | community_slug, post_name | Get ONE post in full: its whole text (`text`), files with download URL, video ids. |
| `get_post_comments` | read | community_slug, post_id | Get the full nested comment thread of a post. post_id is the post's Skool id (from list_posts). |
| `get_post_likes` | read | community_slug, post_id, limit?, cursor?, tab? | List who liked a post, ONE page at a time (id, handle, first/last name). |
| `get_revenue_leaderboard` | read | category?, limit? | Skool's top-earning communities — the "games" leaderboard in the Skoolers community. |
| `get_sidebar_links` | read | community_slug | Get a community's sidebar links (the "Links" box next to the feed) in order. |
| `get_video_transcript` | read | community_slug, post_name | Get the spoken transcript of a post's Skool-hosted video(s). |
| `list_chat_channels` | read | offset?, limit?, unread_only? | List your Skool DM/chat channels (ids, participants, last message). Channel ids are what send_dm needs. |
| `list_join_requests` | read | community_slug, query?, page?, reveal_email? | Pending join requests of a community you own or moderate. |
| `list_members` | read | community_slug, limit?, lifecycle?, sort?, filters?, tiers?, course_ids?, offset?, levels?, inactive_days? | List members of a Skool community: name, role, points, level, last-active, and more. |
| `list_my_communities` | read |  | List every Skool community YOUR account is in, with your role (owner/admin/moderator/member). |
| `list_posts` | read | community_slug, limit?, sort?, unread_only?, category?, author?, offset?, unanswered? | List posts of a Skool community (title, author, likes, comment count, content, category). |
| `read_dms` | read | channel_id, count? | Read the messages of one DM channel (ids via list_chat_channels), newest last. |
| `search_community` | read | community_slug, query, kind?, page? | Search one community with Skool's own search: posts or members. |
| `search_members` | read | community_slug, query, limit? | Find members of one community by name with Skool's @mention search: id, handle, name, points, level. |
| `search_skool` | read | query, kind?, language?, limit? | Search all public Skool communities at once, or Skool's help center. |
| `login_to_skool` | local |  | Log in to Skool (opens a browser window on first use). Call this if other tools report auth errors; afterwards the session is persisted and reused silently. |
| `pull_to_vault` | local | community_slug, vault_dir?, include_comments? | Pull the whole community (members, posts, comments) into an Obsidian vault of Markdown notes with YAML frontmatter. Returns counts and the vault path. |
| `update_catknows` | local | confirm? | Update the local catknows install (git checkout: pull + reinstall; pip install: upgrade from PyPI). |
| `create_calendar_event` | write | community_slug, title?, start_time?, end_time?, description?, timezone?, reminder_disabled?, location_type?, location_info?, privacy?, recurrence?, cover_image?, confirm? | Create a calendar event in the community. |
| `create_comment` | write | community_slug, post_id, content, parent_comment_id?, attachments?, confirm? | Write a REAL comment under a post, or a reply under a comment. |
| `create_course` | write | community_slug, title, description?, privacy?, min_access_level?, min_tier?, draft?, confirm? | Create a classroom course (a top-level tile) in the community. |
| `create_course_item` | write | course_id, title, parent_id?, folder?, content?, video_link?, draft?, confirm? | Add a folder (folder=true) or a page to a course (ids via get_course_tree). |
| `create_course_share_key` | write | course_id, confirm? | Get the SHARE KEY of one of your courses: an access code that lets whoever holds it duplicate the course into any community. |
| `create_post` | write | community_slug, title, content, labels?, video_links?, attachments?, poll_options?, notify_members?, confirm? | Create a REAL post in the community, visible to all members. |
| `delete_calendar_event` | write | community_slug, event_id, from_occurrence_id?, confirm? | PERMANENTLY delete a calendar event. This cannot be undone. |
| `delete_comment` | write | community_slug, comment_id, confirm? | PERMANENTLY delete a comment or reply. This cannot be undone. |
| `delete_course_item` | write | item_id, client_id?, confirm? | DELETE a course, folder or page. Cannot be undone. |
| `delete_post` | write | community_slug, post_id, confirm? | PERMANENTLY delete a post. This cannot be undone. |
| `duplicate_course_item` | write | item_id, confirm? | Duplicate a classroom page or folder (ids via get_course_tree). The copy is a draft named "(Copy) ...". |
| `edit_about_media` | write | community_slug, action, image?, attachment_id?, move?, confirm? | Add, move or remove a picture or video on the community's public About page. Admins only. |
| `edit_category` | write | community_slug, action, category_id?, display_name?, default_sort?, post_write_role?, position?, migrate_to?, confirm? | Create, rename, move or delete a feed category (Skool calls it a label). Admins only. |
| `edit_comment` | write | community_slug, comment_id, content?, confirm? | Edit the text of an EXISTING comment or reply (comment_id from get_post_comments). |
| `edit_post` | write | community_slug, post_id, title?, content?, confirm? | Edit the title and/or body of an EXISTING post. |
| `edit_sidebar_link` | write | community_slug, action, position?, url?, label?, confirm? | Add, replace or delete a link in the community's sidebar (the "Links" box). Admins only. |
| `follow_post` | write | community_slug, post_id, follow?, confirm? | Follow a post (follow=true, the bell on the post) or stop following it (follow=false). |
| `import_course` | write | course_id, community_slug, clone_code, confirm? | Import (duplicate) a course INTO this community with a share key its owner gave you. |
| `mark_read` | write | kind, id?, unread?, community_slug?, category?, confirm? | Mark chats or notifications as read, or one of them unread again. |
| `move_course_item` | write | item_id, position, confirm? | Reorder a course/folder/page among its siblings (position = 0-based target index). |
| `move_course_to_folder` | write | course_id, parent_id, confirm? | Move a page into a folder, or back out to the course root (ids via get_course_tree). |
| `pin_comment` | write | community_slug, post_id, comment_id, pinned?, confirm? | Pin one comment to the top of its post (pinned=true), or unpin it (pinned=false). |
| `pin_post` | write | community_slug, post_id, pinned?, confirm? | Pin a post to the top of the community feed (pinned=true), or unpin it (pinned=false). |
| `publish_course` | write | course_id, published?, confirm? | Publish a course (visible to all members!) or pull it back to an invisible draft. |
| `remove_members` | write | community_slug, member_ids, confirm? | Remove members (admin; not a ban). member_ids: comma-separated skool_ids from list_members, max 10. Never: staff, payers, you. |
| `review_join_request` | write | community_slug, member_id, decision, confirm? | Approve or decline ONE pending join request (member_id from list_join_requests). |
| `send_dm` | write | channel_id, content, attachments?, confirm? | Send a REAL direct message into an existing chat channel (ids via list_chat_channels). |
| `set_community_images` | write | community_slug, icon?, cover?, favicon?, cover_small?, confirm? | Replace a community's icon (the small square logo) and/or its cover picture. Admins only. |
| `set_course_drip` | write | course_id, enabled, days?, confirm? | Switch drip (timed release) on or off for ONE page, and set after how many days it opens. |
| `set_join_questions` | write | community_slug, questions?, enabled?, confirm?, draft_id? | REPLACE the questions people answer when they request to join (admin), and/or switch them on or off. |
| `set_member_tier` | write | community_slug, member_id, tier, confirm? | Put ONE member on a tier for free (admin): standard, premium or vip. |
| `set_notification_setting` | write | key, enabled, confirm? | Switch one notification setting of the account on or off: chat-emails, new-follower or global-likes. |
| `set_post_comments` | write | community_slug, post_id, enabled, confirm? | Turn comments OFF (enabled=false) or back ON (enabled=true) for one post. |
| `set_tier_benefits` | write | community_slug, tier, benefits, confirm? | REPLACE the benefit lines one tier shows on the community's pricing cards (admin): free, standard, premium or vip. |
| `start_dm` | write | community_slug, user_id, content, confirm? | Send a REAL direct message to a member you may have NO chat with yet (opens the chat first). |
| `update_about_description` | write | community_slug, description, confirm? | REPLACE the description on the community's public About page (admins). |
| `update_calendar_event` | write | community_slug, event_id, title?, start_time?, end_time?, description?, timezone?, reminder_disabled?, location_type?, location_info?, privacy?, recurrence?, cover_image?, from_occurrence_id?, confirm? | Change an EXISTING calendar event. |
| `update_course_item` | write | item_id, title?, content?, privacy?, min_access_level?, min_tier?, confirm? | Rename or rewrite a course, folder or page (ids via get_course_tree). |
| `update_my_profile` | write | bio?, location?, website?, instagram?, facebook?, linkedin?, twitter?, youtube?, tiktok?, myers_briggs?, confirm? | Change the logged-in user's OWN public profile: bio, location, links. Never anyone else's. |
| `vote_post` | write | community_slug, post_id, old?, new?, confirm? | Like a post, or take your like back. |
