---
title: "Create Skool calendar events from your AI chat"
description: "create_calendar_event drafts a Skool event with time zone, place, reminder, access and repeats. You approve the draft, then it lands in your calendar."
h1: create_calendar_event, planning a Skool event by talking
related: get_calendar, create_post, get_classroom
---

## params
- community_slug: The community whose calendar gets the event, from skool.com/....
- title: The event's name, at most 30 characters. Required by Skool.
- start_time: Start, sent exactly as written, for example 2027-01-30T18:00:00+01:00. Required.
- end_time: End, same format. Required.
- description: Up to 300 characters about the event.
- timezone: The event's time zone, for example Europe/Berlin. Required.
- reminder_disabled: 0 sends the reminder e-mail a day before, 1 sends none, -1 leaves it out.
- location_type: 1 Zoom, 2 Meet, 3 an address, 4 a link, 5 a Skool call, 6 a Skool webinar.
- location_info: The link or address for types 1 to 4. Types 5 and 6 take none.
- privacy: Who may join, as JSON text: all members, from a level, members of a course, or from a tier.
- recurrence: Repeats, as JSON text: daily, weekly, monthly or yearly, with interval, days, until or count.
- cover_image: Path of one picture on the computer catknows runs on, up to 20 MB, best 1460 x 752 px.
- confirm: false returns the event as a draft and creates nothing. true creates it, once you said yes.

## why
`create_calendar_event` puts an event into your community's Skool calendar. You describe it the way you'd tell a friend, "weekly Q&A, Tuesdays 6 pm Berlin time, Skool call, only for premium", and your AI turns that into the fields Skool wants and shows you the draft.

Skool's event form is fine for one event. It gets tedious when you set up a whole season: weekly calls, a monthly workshop, a bootcamp kickoff with a cover image and a reminder. With your AI you go through them in one chat, check each draft, and fix things in words ("make it 90 minutes", "no reminder for this one").

Repeats and access are where it helps most. The settings for "every second Thursday until March, only from level 3" are fiddly to click and easy to say.

## ask
- "Create a weekly Q&A on Tuesdays at 18:00 Berlin time as a Skool call, until the end of March."
- "Add a workshop on January 30 from 18:00 to 19:30, Zoom link is this one, with a reminder e-mail."
- "Make an event only for members on level 3 and up: monthly hot seat, first Monday."
- "Use the picture on my desktop as the cover for the bootcamp kickoff."

## example
The draft for an invented weekly call:

| Field | Draft |
|---|---|
| title | Weekly Q&A (example) |
| start / end | 2027-01-12T18:00:00+01:00 to 19:00 |
| timezone | Europe/Berlin |
| location | Skool call |
| recurrence | weekly, Tuesday, until 2027-03-30 |
| reminder | e-mail one day before |
| status | draft, nothing created |

The table is simplified for reading: the real draft hands back the request catknows would send to Skool as `event`, with more fields. After your yes, the same call runs with `confirm=true` and the event is in the calendar.

## limits
- Needs the write switch (`CATKNOWS_ALLOW_WRITE=1`). Skool's web app offers events to community admins.
- Draft first. The first call creates nothing, and the draft carries a short "not verified" note your AI should show you.
- Title at most 30 characters, description at most 300. Short titles read better in the calendar anyway.
- Times and time zone go to Skool exactly as passed. Nothing is converted, so check the offset in the draft.
- Skool calls (5) and webinars (6) take no link or address.
- The cover picture is a file on the machine catknows runs on, uploaded when the event is created, not with the draft. It isn't cropped, so use the recommended size.

## faq
Q: Can I create repeating events?
A: Yes. Say how often and until when, and your AI fills in the repeat rule. Check the draft before you confirm.
Q: Does it send a reminder to members?
A: Only if you want one: the reminder e-mail goes out a day before. You can switch it off per event.
Q: Can it change or delete an event later?
A: Yes, there are separate tools for that, also draft first. The event id comes from `get_calendar`.
