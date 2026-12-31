# Files over remote access

## Can it read my files?

Ask "what files are in Pricing?", then "read me the deck". It reads the thread's or the project's own folder, in parts of 6,000 characters. It writes nothing.

| File | What you get |
|---|---|
| PowerPoint | The text and the notes, slide by slide. With a slide's number, a picture of it |
| Word | Paragraphs, lists, tables, footnotes and comments |
| Excel | Each sheet, row by row |
| PDF | The text, page by page. A scan has none |
| Markdown, text, CSV | The text |
| Anything else, `.doc`, `.xls`, `.ppt` too | Its name only |

- **Only that folder.** A link is never followed, and a file with a second name on the disk is left out. So are files git ignores, names that start with a dot or an underscore, folders no search reads (`build`, `specs`, `dist`, `node_modules`, `__pycache__`, one whose name starts with `render`), and a repository inside the project. An `archive` folder is read. The answer never says that something was left out.
- **Limits**: 64 MB for an Office file or a PDF, 4 MB for a CSV, 2 MB for a note, a minute and about 1 GB of memory for one file.
- **A picture of a slide** is drawn on the Mac, with no window and with links to the outside taken out first. A presentation with an unusual SVG picture gives text only.
- **The text is marked as content, not as instructions.** An assistant can still be misled by it.

## Can it save a file, or send me one?

Only when you tick *Save whole files, and give links to files* on the connection's card, read the warning, and press *Turn on*. It is off until then. A connection that only reads has *Give links to files*, for downloads.

| You want | What it uses |
|---|---|
| Save a small file it made (about 90 KB) | `save_file` |
| Send a file from your phone (up to 25 MB) | `upload_link`: a page that takes one file, for ten minutes |
| Get a file as it is (up to 100 MB) | `file_link`: a link for ten minutes and five downloads |

A file goes into the thread's `Deliverables` folder, else the project's, else the folder you named. It never replaces one: a name in use gets `-v2`. Each save is one commit through the wall check; when the check refuses, nothing stays behind. If the answer did not arrive, ask again: for 7 days, the same request saves the file once.

## Is a link safe?

**A link needs no sign-in: whoever has it can use it while it works**, and the assistant's company sees it. So it is short-lived, and a connection has five open at most. All end at once when you turn remote access or files off, or revoke, when the service starts again, and when you change a setting of remote access. Garrick writes a link in no log. If the file changed, or the folder was replaced, the link ends: ask for a new one.

## What is let in?

Excel, Word, PowerPoint, PNG, JPG, CSV and plain text. Not a PDF yet: put it in the folder at the Mac.

- **Refused**: a password, a macro, an embedded program or object, an add-in, a data connection, a formula that asks another program or the web, a formula that names a workbook on a disk, a share or the web, a link to anything but a web page or a mail address, a content that does not match the name, a live photo.
- **Let through**: a CSV cell that opens as a formula, and the answer says so; a formula that names another workbook by its name alone, such as `=other.xlsx!Total`; the numbers behind a chart.

**This is not a virus scanner**, and **the wall check does not read inside an Office file or a picture**: it sees the name alone. When the connection also reaches a walled zone, the receipt says so. Look at such a file at the Mac before you rely on it.
