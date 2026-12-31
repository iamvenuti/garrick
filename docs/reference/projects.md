# Zones, projects and threads: how to make and change them

Ask your assistant: "new project Acme, first thread pricing". It asks one thing, "One job or separate jobs?", runs the tool and commits. In the Garrick app, *New project* needs only a name.

## One job, or separate jobs?

| | One job (the default) | Separate jobs |
|---|---|---|
| Resume point | in the hub, the project's own note | one in each thread |
| `Sources/` and `Deliverables/` | the project's; every thread uses them | one pair in each thread |
| "Open Acme" | opens the hub and lists its threads | asks which thread |
| Hub says | nothing | `layout: thread-first` |

A thread's own papers are storage, not a wall: the other threads can read them. A party tag from the Parties table in `System/context.md` is optional: it is an index, not a wall.

## Which commands make them?

From the workspace's top folder:

```sh
python3 System/tools/scaffold.py project --zone Work --name "Acme" --party acme --thread "Pricing"
python3 System/tools/scaffold.py project --zone Work --name "Marketing" --separate
python3 System/tools/scaffold.py thread --zone Work --project "Acme" --name "Supplier Audit"
python3 System/tools/scaffold.py party --name "Cobalt Freight" --zone Work --what "Supplier"
python3 System/tools/scaffold.py label --zone Work --project Acme --add birch --yes
```

- **Nothing is committed for you.** Commit a project in its zone (`git -C Zones/Work add Acme`). A party's row is in `System/context.md`, in the workspace's own repository: commit it first, or the project is refused. An assistant or the app does both.
- **A name is checked first**: letters, digits, spaces, hyphens, apostrophes, `&`, and a full stop inside an acronym. It must be a name a folder can hold, that can be said aloud, and that does not sound like one beside it. A name that does not say how it is said, such as "Q4 Planning", is made and then asked about; `--spoken "fourth quarter planning"` gives the answer at once.
- `party --check` writes nothing and says whether the party is new, is there already, or is one of two with the same name.

## When you ask for work with somebody new

When you ask for work with an organisation your workspace doesn't know ("Help me prepare my next supplier call"), your assistant asks one question:

> Acme Corp isn't in your workspace yet. Shall I add it as a party in Work, which means its confidences are yours to keep, and start a Supplier call thread for it?

When that zone already holds another client of yours, the question says so, and offers Acme a walled zone of its own:

> Acme Corp isn't in your workspace yet, and Work already holds Birch. Shall I give Acme Corp a walled zone of its own, so that nothing from one turns up in work for the other, and start a Supplier call thread for it there? Say "together" to put it in Work, where what one tells you can be used for the other.

Only "together" puts the two in one zone. One yes covers its row, its tag, the zone where one is offered, the project and the first thread. You are never asked to invent a tag or a thread name. Two things it never decides for you:

- **Two of your parties share a name**: "Two of your parties are called Acme Corp: the supplier in Work, and the research client in Consulting. Which one is this call with?"
- **The same organisation in a second capacity.** It asks whether to keep the two apart. A yes puts each in a walled zone of its own, because only a zone holds material apart.

## Can I change one job into separate jobs?

Yes, and back. In the app, press *One job* or *Separate jobs* on the project's card, then *Split into separate jobs…* or *Join into one job…*. You see what moves before you press *Move them*, and *Undo* takes it back. In the Ask box, say "split Acme into separate jobs": it opens the same dialog and never makes the change itself.

```sh
python3 System/tools/scaffold.py layout --zone Work --project "Acme" --split --check
python3 System/tools/scaffold.py layout --zone Work --project "Acme" --join --resume-from "Pricing"
```

`--check` says the plan and writes nothing. A real run is one commit through the wall check; when that is refused, every file is where it was.

| | Split | Join |
|---|---|---|
| Moves | each file that exactly one thread note names, to that thread | each thread's `Sources/` and `Deliverables/` into the project's |
| Leaves for you to place | a file that no thread names, or that two notes name | a file whose name is taken; nothing is renamed or overwritten |
| Resume point | each thread keeps its own | the hub's Next action is to open the thread you name, else the one touched last; each thread keeps its own next step |

A Join moves papers only: a working file such as `Notes/x.md` stays with its thread. Links and ledger rows follow what moved, and a file on a share keeps its destination. Nothing leaves the project. An update never changes a layout. When a project is one job but a thread keeps papers of its own, the check reports it and a Join mends it.

## How do I add a zone?

Say "add a zone called Garden, for the house and the garden", or:

```sh
python3 System/tools/scaffold.py zone "Garden" --holds "The house and the garden"
```

You get `Zones/Garden/` with its own git history, an inbox, the skills and the wall check before every commit. Its row in `System/context.md` is yours to commit.

A new zone is walled. To change that later, press *Change…* in Settings, *Walls*, or:

```sh
python3 System/tools/scaffold.py zone --name Garden --walled     # checks the workspace and lists what now crosses
python3 System/tools/scaffold.py zone --name Garden --open       # says how many files it releases; writes only with --yes
```

Opening a zone releases what is in it, its history too. Read the number before you say yes.
