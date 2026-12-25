# Find something

Ask for it in your own words, in the App or in a session with your assistant.

## In the App

Type the question in the Ask box: "where does Pricing stand?", "what did Dana say about the pallet quote?". It answers from your records and lists the ones it used, and you can open each. See [Answers from your records](../app/ask.md#answers-from-your-records). To look around instead of asking, use [Explore](../app/explore.md).

## With your assistant

Some questions have a fixed place to look, and naming the thing is enough:

- "Where did we land with X?" or "what did Dana say?" reads your meetings and mail.
- "What do I owe them?" reads your actions.
- "Where am I on X?" reads that thread's resume point.
- "What does the research say about Y?" reads what you have saved to read.

For anything else, say "what did we decide about the retry flag", "find where we talked about renewals" or "search my notes for X". The assistant searches your notes, meetings and saved reading, and comes back with up to ten files, each with its date and a short extract. It opens a file before it states a fact from it. When the newest thing it found is old, it should say so.

To include what was said in earlier sessions, say "search past sessions for X". Only sessions that have been saved for searching can be found. The [Scheduled jobs](../extras/scheduled-jobs.md#the-nightly-job) add-on saves new ones each night.

## What happens to your information

The search changes none of your notes. It keeps an index on your computer, and for 90 days a list of the words searched for from a zone. Neither goes into your history.

What it can see depends on where the session was opened. From a project or a thread it reads that zone's notes and meetings, those of every open zone, and your saved reading. Another walled zone's material is not in the index it searches. From the workspace folder it reads every zone.

## When it does not work

- **Nothing comes back.** Try other words, or a name. Older pages can join when newer ones are not enough. Archived pages are searched only if you ask: "search the archive".
- **It says it can search nothing.** The session was opened somewhere with no zone of its own, such as a zone's top folder. Open it in a project, or in the workspace folder.
- **Something you know is there does not appear.** It may belong to another walled zone, or the index may be wrong. Ask your assistant to rebuild the search index. Nothing is lost: the index is made again from your files.

The command reference has [every detail of the search](../commands.md#recall).
