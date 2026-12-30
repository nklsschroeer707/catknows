# Scheduled Skool posts (free, no AI)

Plan your Skool posts in a table. A small script posts the due ones through your
local catknows. Your computer starts it every 15 minutes.

The step-by-step lesson is in the course "Keep your money 😼" in the
[catknows classroom](https://www.skool.com/cat-knows-1423/classroom/b293fbcc), open for Premium members.

## Files

| File | What it does |
|---|---|
| `post_due.py` | posts the due rows of `posts.csv` through your local catknows |
| `posts.csv` | your content calendar, one row per post |

## posts.csv columns

| Column | What goes in |
|---|---|
| `when` | date and time in your computer's time zone, for example `2027-01-05 09:00` |
| `community` | the community slug from the address bar (`skool.com/<slug>`) |
| `category` | the category name, exactly as in Skool |
| `title` | the post title |
| `body` | the post text. `@Full Name` becomes a real tag if the name is unique |
| `status` | leave empty. The script writes `posted` (or `error`) |
| `link` | the script fills in the post link |

## Setup

1. Install catknows locally (main README, "Quick start") and log in once.
2. In the same venv: `pip install mcp`
3. Open `post_due.py` and set `CATKNOWS` to your catknows command
   (the same absolute path as in your Claude Desktop config).
   You can also set the environment variable `CATKNOWS_COMMAND` instead.
4. Test it by hand: `/absolute/path/to/.venv/bin/python post_due.py`

## Run it every 15 minutes

**Linux / Mac** (`crontab -e`, then add this one line):

```
*/15 * * * * cd /path/to/scheduled-posts && /absolute/path/to/.venv/bin/python post_due.py >> post_due.log 2>&1
```

**Windows** (Task Scheduler):

1. Create Basic Task > Daily > Action "Start a program"
   - Program: `C:\path\to\.venv\Scripts\python.exe`
   - Arguments: `post_due.py`
   - Start in: `C:\path\to\scheduled-posts`
2. Open the task's properties > Triggers > Edit >
   "Repeat task every 15 minutes" for "Indefinitely".

## Good to know

- The computer has to be on. A row whose time has passed is posted on the next run.
- `posted` in the status column keeps a row from going out twice.
- A row with `error`: fix the row, clear the status, and it runs again.
- The script waits one minute between two posts.
- Pictures: add them in Skool after the post is out.
- Skool's platform policy (rule 5) forbids bots and automation for posting.
  Post only your own posts, a few a week, and keep it human.
