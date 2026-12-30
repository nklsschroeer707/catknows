# Frequently Asked Questions

This page answers what people actually asked in the first weeks of the hosted
service: the questions worth trying, the limits, the price, and where your
password goes. If yours is missing, write me: my email is in the
[imprint](https://catknows.app/impressum).

- [Where does my password go?](#where-does-my-password-go)
- [Can the AI act without me?](#can-the-ai-act-without-me)
- [What does it cost?](#what-does-it-cost)
- [What if I cancel?](#what-if-i-cancel)
- [Do I need my own community?](#do-i-need-my-own-community)

## What can I ask?

Not just single numbers. catknows is not a fixed report: your AI reads the raw
data behind your account, members, posts, comments, DMs, the Discovery charts,
and reasons across all of it at once. That is what sets it apart from every
dashboard: you can ask questions no Skool tool has a column for.

Ask in any language your AI speaks.

### Where do I start?

First check the connection: ask **“Which Skool communities am I in?”** A list
with your roles and member counts means it works. Then ask something a
dashboard cannot answer.

### Questions worth stealing

- Who joined this month but never posted?
- Who was active in June but has gone quiet since?
- Read the last 50 posts. What do my members actually struggle with?
- Which questions in my community were asked twice but never answered?
- Summarize my unread DMs and draft replies to the urgent ones.
- Which communities rank above mine on Discovery, and what do they charge?
- Write my monthly report: growth, top posts, who needs a check-in.

Each of these crosses at least two kinds of data. That is the trick: the AI
joins what Skool keeps on separate pages.

### Do I need my own community?

No. catknows also reads the communities you joined. Who pays, join requests and
other admin numbers need the right role there, like on Skool itself.

### Can it write, too?

Yes, when you ask it to. It can draft posts, comments and DMs, and build
Classroom courses. Every write is draft first: your AI shows you the exact
text first. The asking is done by your AI app, so keep its approval prompt on.

## What it can’t do

### It only sees what you see

catknows works through your own Skool login. Communities you never joined show
only what Skool shows everyone: the About page and the Discovery listing. There
is no back door, which is the point.

### Video transcripts

Transcripts work for videos hosted on Skool itself. Videos embedded from
YouTube, Loom or Vimeo have no transcript to fetch.

### Freshness

Answers are cached for up to ten minutes, so a number you changed on Skool a
moment ago can lag briefly. Any write clears the cache.

### Very large lists

One call returns at most a few hundred rows. When a list was cut short, the
result says so instead of pretending it saw everything.

### Phones

The streamed Skool login is happiest in a desktop browser, and you add catknows
to your AI there too. After that it is also in the Claude phone app.

## What does it cost?

### Running it yourself

Nothing. The open-source tool on your own machine is free and stays free,
whatever happens to the rest.

### Hosted

Free to start: every Skool account gets 25 free requests a month. One request
is one thing your AI does with catknows, like reading your members or sending a
DM. They come back on the 1st of each month (UTC). You don't need to join
my community for that, just a catknows account and your Skool connected.

Unlimited is $7 a month or $77 a year. You pay inside
[catknows](https://www.skool.com/cat-knows-1423/about), my community on Skool: Premium
(or VIP) unlocks hosted without a limit. Skool takes the payment, so there is no
checkout on https://catknows.app and I never see your card.

Use the same Skool account there that you connected to catknows. That is how
the server knows it is you: when you join or upgrade in the community it usually checks within
minutes, and within six hours at the latest.

### What happens after 25 requests?

Your AI tells you the free requests for this month are used and gives you the
link to the [plans in the catknows community](https://www.skool.com/cat-knows-1423/plans). Nothing
gets deleted. Next month you have 25 again, or you upgrade and it works again,
usually within minutes. Your catknows page shows how many you have used.

### I signed up early

If you made your catknows account before 18 November 2026, 9am Berlin time,
hosted stays free and unlimited for you. No upgrade needed.

### What if I cancel?

Hosted keeps working until your paid period ends. After that you are on the
free plan with 25 requests a month, and you get one email. Your account, your
login and your connected Skool session stay, nothing gets deleted. Upgrade again
and it is unlimited again, usually within minutes.

### What is VIP then?

$67 a month, and it gets you nothing extra on purpose. Hosted is included,
same as Premium. You would be paying so that everyone else does not have to.

### Will the free version quietly get worse?

No. That would defeat the point of having built this.

## Is it safe?

### Where does my password go?

Into Skool’s own login page. Connecting opens a real browser on my server,
streamed to your screen, and you type it in there over an encrypted connection.
It passes through my server and is never stored. What I keep is the login: an
encrypted cookie, and the browser profile that stays logged in to Skool so your
connection holds.

### What is stored on the server?

Not your Skool data. It is fetched when you ask, used for the answer, and gone.
What a tool returns lands in your AI chat, so Anthropic, OpenAI or whoever makes
your AI gets it. Their privacy terms apply there, not mine.

The server keeps your account email, your Skool login (an encrypted cookie and
the logged-in browser profile), and 30 days of technical usage records. The [privacy policy](PRIVACY.md) lists all of it.

### Can the AI act without me?

It reads when you ask. Writes are draft first: the server refuses to send
before a draft exists. Your AI app is what asks you, so keep its approval prompt
on. If you set up a scheduled post, it goes out at its time without another
click.

### Where does it run?

On a server in Nürnberg, Germany, under GDPR, with a signed processing
agreement with the hoster. Details are in the [privacy policy](PRIVACY.md) and
the [DPA](DPA.md).

### Can I disconnect?

Any time. Disconnecting deletes both from the server: the cookie and the browser
profile. Logging out of all devices on Skool kills every session copy anywhere,
including mine.

### Is the code really public?

Yes: [github.com/nklsschroeer707/catknows](https://github.com/nklsschroeer707/catknows).
The hosted service runs the code you can read.
