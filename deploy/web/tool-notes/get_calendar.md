---
title: "Skool calendar events, read by your AI: get_calendar"
description: "get_calendar lists the events in a Skool community's calendar for one month: title, start, end, time zone, place and cover. Ask what's on this week."
h1: get_calendar, what's coming up in a Skool community
related: create_calendar_event, create_post, get_classroom
---

## params
- community_slug: The community whose calendar you want, from skool.com/....
- cal_date: A unix timestamp somewhere inside the month you want. 0 means the current month.
- raw: Skool's whole calendar page instead of the short event list. Very large.

## why
`get_calendar` reads the Calendar tab of a Skool community, one month at a time. Each event comes with its title, start and end, time zone, a short description, where it happens (Zoom, Meet, an address, a link, a Skool call) and the cover picture.

If you're in several communities, the calendar is the tab you forget until the call already started. "What calls do I have this week across my communities?" is a question your AI can now answer by reading each calendar for you. As an owner it's a sanity check: are the next four weekly calls in there, with the right time zone? Did the January workshop get a description, or is it a lonely title?

The event ids it returns are what the calendar write tools need. So "move next Tuesday's call to 7 pm" starts here: your AI finds the event, then drafts the change.

## ask
- "What's on the calendar in my community this week?"
- "List all events in January in skool.com/example-community."
- "Which upcoming events have no description yet?"
- "When is the next live call, in my time zone?"

## example
For an invented community, December could look like this:

| Event | Starts | Time zone | Where |
|---|---|---|---|
| Weekly Q&A (example) | Tue 18:00 | Europe/Berlin | Skool call |
| Pitch practice (example) | Thu 17:00 | America/New_York | Zoom link |
| Year-end party (example) | Dec 30, 20:00 | Europe/Berlin | Skool webinar |

Each row also carries the `event_id`, and events of a series an `occurrence_id`.

## limits
- One month per call. For next month your AI passes a timestamp in that month.
- Descriptions are cut at 300 characters in the short list.
- Times come as Skool stores them, with the event's own time zone. Converting to yours is your AI's job, and worth double checking around daylight saving changes.
- You see the calendar of communities you're a member of, with what your account may see there.
- `raw` returns the full page, which can be too big to read in one answer.

## faq
Q: Can it show events from all my communities at once?
A: One community per call. Ask your AI to check each of your communities and it combines them into one list.
Q: Can it add an event too?
A: Yes, with `create_calendar_event`, once writing is switched on. It drafts the event first and waits for your yes.
