---
title: "Your Skool Discovery rank, even beyond the top 1000"
description: "get_discovery_rank tells you as the owner where your community stands on Skool Discovery: overall rank, category rank, visibility and boost status."
h1: get_discovery_rank, where your community stands on Discovery
related: get_discovery, get_growth, get_admin_metrics
---

## params
- community_slug: Your own community, from skool.com/your-community.

## why
`get_discovery_rank` tells you where your own community sits on Skool's Discovery: the overall rank, the rank in your category, whether it's shown at all, which category and language it's listed under, and whether a growth boost is on.

The public Discovery board stops at 1000. If you're at place 4,812, the board just doesn't have you, and you're left guessing whether last week's push did anything. This tool asks Skool for your real number, wherever it is (I've seen ranks in the tens of thousands come back fine).

So it's the scoreboard for your growth work. Ask your AI every Monday "what's my Discovery rank and how did it move?" and you have a simple number to track next to sign-ups. Or ask "am I even visible on Discovery?" when something feels off, because `is_showing` answers that directly.

## ask
- "What's my community's Discovery rank right now?"
- "Where do I rank in my category?"
- "Is my community even shown on Discovery?"
- "Compare my rank with last week's. I noted 6,200."

## example
For an invented community:

| Field | Example value |
|---|---|
| shown on Discovery | yes |
| overall rank | 4,812 |
| category | education |
| category rank | 377 |
| language | en |
| growth boost | off |

Your AI turns that into one line: "You're at 4,812 overall and 377 in education, shown and without boost."

## limits
- Owner only. For communities you don't own Skool answers 401, and the top 1000 board (`get_discovery`) is all there is.
- It's a snapshot of now. There's no history in the answer, so if you want a trend, note the number or let catknows' snapshot job keep it.
- Skool updates the rank on its own schedule. The answer includes when it was last updated.

## faq
Q: Can I see the rank of a competitor's community?
A: Only if they're in the top 1000, through `get_discovery`. The exact rank beyond that is owner only.
Q: Why does the public board not show my community?
A: It only lists the top 1000. Below that, this tool is the way to see your number.
