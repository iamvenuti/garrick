import { atom, read, update } from 'claude-code'
import type { Register } from 'claude-code'

import type { Note, Slot, Thread } from '../types'

// Garrick blue, from docs/assets/garrick-mark.svg.
const BLUE = 0x3d73e0
const DEFAULT = 0x01000000
const PANE = 'garrick-resume'

const note = atom({ plugin: 'garrick-band', key: 'note' } as const, null)
const isHidden = atom({ plugin: 'garrick-band', key: 'isHidden' } as const, false)
const used = atom({ plugin: 'garrick-band', key: 'used' } as const, null)
// What the one slot offers: see bandSlot. 'unknown' until the first look, when the band
// draws what it always drew, so a /clear or a fresh render never shows less.
const slotAtom = atom({ plugin: 'garrick-band', key: 'slot' } as const, 'unknown' as Slot | 'unknown')

// The mark, the cabinet, as a 4×2 cell tile, as tall as the band's two lines:
// a 4×4 grid of half-block pixels, two to a cell, each pixel about square. The
// spine and the closed compartment are drawn in the terminal's own text colour,
// so they read on light and dark; the open one is blue. A gap of one pixel is
// the wall.
const CABINET = ['I BB', 'I   ', 'I II', 'I II']
export const MARK = { columns: CABINET[0]!.length, rows: CABINET.length / 2 }

export function markCells(): string {
  const colour = (p: string) => (p === 'B' ? BLUE : DEFAULT)
  const words: number[] = []
  for (let row = 0; row < CABINET.length; row += 2) {
    for (let col = 0; col < MARK.columns; col++) {
      const up = CABINET[row]![col]!
      const down = CABINET[row + 1]![col]!
      if (up === ' ' && down === ' ') words.push(0x20, DEFAULT, DEFAULT)
      else if (up === down) words.push(0x2588, colour(up), DEFAULT)                 // █
      else if (down === ' ') words.push(0x2580, colour(up), DEFAULT)                // ▀
      else if (up === ' ') words.push(0x2584, colour(down), DEFAULT)                // ▄
      else words.push(0x2580, colour(up), colour(down))                             // ▀ over the other colour
    }
  }

  // Uint8Array.prototype.toBase64 is in the engine's runtime but not yet in ES2023's types.
  const bytes = new Uint8Array(Uint32Array.from(words).buffer) as Uint8Array & { toBase64(): string }

  return bytes.toBase64()
}

const basename = (path: string) => path.slice(path.lastIndexOf('/') + 1)
const parent = (path: string) => path.slice(0, path.lastIndexOf('/')) || '/'

// "Zones/Work/Acme/Threads/Acme Renewal" -> "Work › Acme › Acme Renewal"
export function label(relative: string): string {
  return relative
    .split('/')
    .filter(part => part !== 'Zones' && part !== 'Threads' && part !== '')
    .join(' › ')
}

// The frontmatter status, the Resume here block and its heading.
export function parseNote(text: string): Pick<Note, 'status' | 'heading' | 'resume'> {
  const status = /^---\n[\s\S]*?^status:\s*(\S+)[\s\S]*?^---$/m.exec(text)?.[1] ?? null
  const match = /^### (Resume here|Outcome)\s*$/m.exec(text)
  if (match === null) return { status, heading: null, resume: null }
  const start = match.index

  const body = text.slice(start).replace(/^### .*\n/, '')
  const end = body.search(/^#{2,3} /m)
  const resume = (end < 0 ? body : body.slice(0, end)).trim()

  return { status, heading: match[1]!, resume }
}

// How full the context window is, as a whole percentage: the status line's own
// figure, from $.session.usage()'s plain call, which counts no tokens. Null
// before the live window's first response, in a new session or one just
// compacted, when the API has none.
export function percentOf(context: { percent?: number } | null | undefined): number | null {
  const p = context?.percent

  return typeof p === 'number' && Number.isFinite(p) ? Math.round(p) : null
}

// Above this the figure is red: the point where it is time to wrap and clear.
export const FULL = 60

// What the band's buttons say to the assistant, in the person's own words, so
// the rules' "Open X" and "wrap X" phrases apply.
export function resumePrompt(n: Note): string {
  return `Open ${n.title}: read the ${n.heading ?? 'Resume here'} block in \`${n.rel}\` and tell me in two sentences where it stands and the next action.`
}

// At a project whose resume points are in its threads: where each one stands.
export function projectResumePrompt(n: Note): string {
  const notes = n.threads.map(t => `\`${t.rel}\``).join(', ')

  return `Open ${n.title}: read the Resume here block of each of its live threads (${notes}) and tell me in a sentence or two for each where it stands and the next action.`
}

// At a project kept in threads: thread-wrap works out from the session which
// thread the work was for, and says so when it was none.
export function projectWrapPrompt(n: Note, foreground = false): string {
  return `Wrap ${n.title}: wrap the thread this session worked on, and the hub \`${n.rel}\` too if its status changed. If the session touched no thread, say so and stop.${foreground ? CLOSING : ''}`
}

export function wrapPrompt(n: Note, foreground = false, lock: 'taken' | 'take' | null = null): string {
  const note = `\`${n.rel}\``
  const locking = lock === 'taken'
    ? ' The band has taken the wrap lock: pass `"lock": "held"` to the wrap tool, `System/tools/wrap.py`. The tool releases the lock, with a finish record only once the commit has succeeded. Never run `wrap_lock.py` yourself.'
    : lock === 'take' ? ' The wrap tool, `System/tools/wrap.py`, takes the wrap lock and releases it, with a finish record only once the commit has succeeded. Never run `wrap_lock.py` yourself.' : ''
  return `Wrap ${n.title}: rewrite the Resume here block in ${note} so it describes now, and add today's dated entry below it.${foreground ? CLOSING : locking}`
}

// Close ends the session when the wrap ends, so the wrap runs here, in the
// foreground, with no question: the note must be written before the turn is.
const CLOSING = ' This wrap closes the session: run it in the foreground and do not ask the question.'

// --- One slot that follows the record (#367) -----------------------------------
// Wrap, Resume or nothing, decided with no model call from three facts: the time
// the last wrap of the thread finished (wrap_lock.py end writes it), the time the session's last turn began, and
// a lock the wrap holds in System/generated/ while it runs (System/tools/wrap_lock.py).

// A lock older than this counts as gone: a wrap that died must not block the thread for good.
export const WRAP_LOCK_MS = 10 * 60 * 1000

// The lock's file name for a note given by its path from the workspace root: wrap_lock.py's.
export const lockFile = (rel: string) => 'wrap-' + rel.replace(/^\/+|\/+$/g, '').split('/').join('__') + '.lock'

// The record a finished wrap leaves beside the lock: wrap_lock.py's name for it.
export const doneFile = (rel: string) => lockFile(rel).replace(/\.lock$/, '.done')

// When the wrap finished, from the JSON the record holds; null when it does not read.
export function doneFinished(text: string | null | undefined): number | null {
  try {
    const t = Date.parse(JSON.parse(String(text)).finished)

    return Number.isFinite(t) ? t : null
  } catch {
    return null
  }
}

// When the lock was taken, from the JSON it holds; null when it does not read.
export function lockStart(text: string | null | undefined): number | null {
  try {
    const t = Date.parse(JSON.parse(String(text)).started)

    return Number.isFinite(t) ? t : null
  } catch {
    return null
  }
}

// A lock that is there and less than ten minutes old. One dated further ahead than that counts as gone.
export const lockRunning = (startedMs: number | null, nowMs: number): boolean =>
  startedMs !== null && Math.abs(nowMs - startedMs) < WRAP_LOCK_MS

// A turn begun since the last wrap finished: Wrap. A wrap that finished after
// the last turn began, or a session with no turn yet: Resume. A thread not live:
// nothing. A wrap that is running shows as such, and offers no second start.
// A write to the note by any other route is no wrap and changes nothing. No
// record of a wrap is taken as none ran: Wrap is safe to offer twice, the lock stops a second run.
export function bandSlot(s: { live: boolean; wrapping: boolean; doneMs: number | null; turnMs: number | null }): Slot {
  if (!s.live) return null
  if (s.wrapping) return 'wrapping'
  if (s.turnMs === null) return 'resume'
  if (s.doneMs === null) return 'wrap'

  return s.doneMs >= s.turnMs ? 'resume' : 'wrap'
}

// A thread the slot is about: it has a block, and is neither finished nor set aside.
export const liveNote = (n: Note | null): n is Note => n !== null && (n.resume !== null || n.threads.length > 0) && n.status !== 'done' && n.status !== 'parked'

// The Resume block for the pane: wikilinks become links to the file they name,
// or their label where none matches, so the renderer draws them as text a
// click opens rather than as brackets. An escaped pipe in a table is a link's.
export function paneMarkdown(markdown: string, resolve: (target: string) => string | null): string {
  return markdown.replace(/\[\[([^\]|\\]+)(?:\\?\|([^\]]+))?\]\]/g, (_, target: string, shown?: string) => {
    const words = shown ?? basename(target)
    const abs = resolve(target.trim())

    return abs ? `[${words}](${fileHref(abs)})` : words
  })
}

// Walk up from the session's folder to the workspace root (the folder holding
// System/rules.md); the first folder whose own <Folder>.md exists is the thread.
// The folder is the one the session started in ($.session.root()), not the
// shell's: a `cd` in a tool call moves $.session.cwd(), and the band would lose
// its thread after that turn.
async function findNote($: any): Promise<Note | null> {
  let dir: string = await $.session.root()
  const chain: string[] = []
  while (dir !== '/') {
    chain.push(dir)
    if (await $.fs.exists(`${dir}/System/rules.md`)) break
    dir = parent(dir)
  }
  const root = chain[chain.length - 1]
  if (root === undefined || !(await $.fs.exists(`${root}/System/rules.md`))) return null

  for (const folder of chain.slice(0, -1)) {
    const path = `${folder}/${basename(folder)}.md`
    if (!(await $.fs.exists(path))) continue
    const text: string = await $.fs.read(path)
    const where = label(folder.slice(root.length + 1))
    const rel = path.slice(root.length + 1)

    const parsed = parseNote(text)
    const threads = parsed.resume === null ? await liveThreads($, folder, root) : []

    return { path, rel, where, title: basename(folder), ...parsed, threads, ...(await openers($, (await launchers($, root)).on)) }
  }
  // No thread note above the folder (System/, the root, a wiki): nothing to
  // resume or wrap, but Finder still shows the folder and, in a wiki, the note
  // opens its index.
  const here = chain[0]!
  const where = label(here.slice(root.length + 1))
  const index = `${here}/wiki/index.md`
  const target = (await $.fs.exists(index)) ? index : here
  const open = await openers($, (await launchers($, root)).on)

  return {
    path: target, rel: target.slice(root.length + 1), where: where || 'Home', title: where || 'Home',
    status: null, heading: null, resume: null,
    finder: open.finder, note: open.note && target === index, threads: [],
  }
}

// A project's live threads: Threads/<Thread>/<Thread>.md with a Resume here
// block, not done or parked, by name.
async function liveThreads($: any, folder: string, root: string): Promise<Thread[]> {
  const entries = await $.fs.list(`${folder}/Threads`).catch(() => [])
  const out: Thread[] = []
  for (const e of [...entries].sort((a: any, b: any) => a.name.localeCompare(b.name))) {
    if (e.kind !== 'dir' || e.name.startsWith('.') || e.name.startsWith('_')) continue
    const path = `${folder}/Threads/${e.name}/${e.name}.md`
    if (!(await $.fs.exists(path))) continue
    const parsed = parseNote(await $.fs.read(path))
    if (parsed.resume === null || parsed.status === 'done' || parsed.status === 'parked') continue
    out.push({ title: e.name, rel: path.slice(root.length + 1), heading: parsed.heading, resume: parsed.resume.slice(0, 20000) })
  }

  return out
}

// Settings › Opening work, as System/garrick-settings.json keeps it and
// status.py's shared_launchers() reads it: "launchers" is {name: true or
// false}, a name left out being on, or a list of the names switched on;
// "default" is what clicking a thread does, "note" when it names no launcher.
// The band can run three of them: the note, Finder, and cmux
// through the desk. Nothing saved, or nothing that reads, leaves every one on
// and no default, so a hand-edited file never empties the band.
export const LAUNCH_KEYS = ['note', 'finder', 'cmux', 'codex', 'claude'] as const
export type Launchers = { on: Record<string, boolean>; default: string | null }

export function launcherSettings(text: string | null): Launchers {
  let data: any = null
  try {
    data = text === null ? null : JSON.parse(text)
  } catch {
    data = null
  }
  const saved = data !== null && typeof data === 'object' ? data.launchers : undefined
  const on: Record<string, boolean> = {}
  if (saved !== null && typeof saved === 'object' && !Array.isArray(saved)) {
    for (const k of LAUNCH_KEYS) on[k] = !(k in saved) || saved[k] === true
  } else if (Array.isArray(saved)) {
    for (const k of LAUNCH_KEYS) on[k] = saved.includes(k)
  } else {
    for (const k of LAUNCH_KEYS) on[k] = true

    return { on, default: null }
  }

  return { on, default: (LAUNCH_KEYS as readonly string[]).includes(data.default) ? data.default : 'note' }
}

const launchers = async ($: any, root: string) =>
  launcherSettings((await $.fs.read(`${root}/System/garrick-settings.json`).catch(() => null)) as string | null)

const ALL_ON: Record<string, boolean> = Object.fromEntries(LAUNCH_KEYS.map(k => [k, true]))

// Finder and the note wherever macOS's `open` is there, each only when
// Settings › Opening work has it switched on. The note opens in the app macOS
// uses for a `.md` file, so nothing here asks which app that is.
async function openers($: any, switched: Record<string, boolean> = ALL_ON): Promise<Pick<Note, 'finder' | 'note'>> {
  const open: boolean = await $.fs.exists('/usr/bin/open')
  if (!open) return { finder: false, note: false }

  return { finder: switched.finder !== false, note: switched.note !== false }
}

export const switchedOff = (what: 'Finder' | 'Note') =>
  what === 'Finder' ? 'Finder is switched off in Settings › Opening work.' : 'Opening the note is switched off in Settings › Opening work.'

// The band's actions, shared by its buttons and /garrick.
const openNote = ($: any, n: Note) => $.ui.open({ id: PANE, title: n.title, focus: true, closeOnEscape: true })
const resume = ($: any, n: Note) => $.prompt.submit({ text: n.resume ? resumePrompt(n) : projectResumePrompt(n), asUser: true })
const resumable = (n: Note | null): n is Note => n !== null && (n.resume !== null || n.threads.length > 0)
const wrap = ($: any, n: Note, foreground = false) =>
  $.prompt.submit({ text: n.resume ? wrapPrompt(n, foreground) : projectWrapPrompt(n, foreground), asUser: true })
// The cleared conversation's figure is not the new one's: none until its first reply.
const clear = async ($: any) => {
  await $.command.run({ command: 'clear' })
  await update($, used, () => null)
}
async function opener($: any, args: string[], failed: string) {
  const { exitCode } = await $.process.run(['/usr/bin/open', ...args])
  if (exitCode !== 0) $.ui.toast(failed)
}
const finder = ($: any, n: Note) => opener($, ['-R', n.path], 'Finder did not open the note.')
// Only a regular file is handed to `open`: a symbolic link, a folder or a program could send it somewhere else.
// `stat -f %HT` names the kind of the path itself and does not follow a link.
const openFile = async ($: any, n: Note) => {
  const kind = await $.process.run(['/usr/bin/stat', '-f', '%HT', n.path]).catch(() => null)
  if (!kind || kind.exitCode !== 0 || String(kind.stdout ?? '').trim() !== 'Regular File') return void $.ui.toast('The note did not open: it is not a plain file.')

  return opener($, [n.path], 'The note did not open.')
}

async function measure($: any) {
  // A Claude Code older than the usage call shows no figure rather than failing the turn.
  let usage = null
  try {
    usage = await $.session.usage()
  } catch {
    usage = null
  }
  await update($, used, () => percentOf(usage?.context))
}

// Which Garrick this band is, against the one the workspace runs. The band's
// own VERSION (the Garrick it came in, two folders above the plugin's) and the
// workspace's System/garrick-version.json each name a commit and its date. A
// clone's VERSION still holds git's placeholder and names none, and a file that
// does not read or a field that is missing says nothing: the band shows a line
// only when it knows both. Commits are compared as prefixes, since git's short
// hash is as long as the repository needs.
export type Release = { commit: string; date: string | null }

const commitOf = (v: unknown) => (typeof v === 'string' && /^[0-9a-f]{4,40}$/i.test(v.trim()) ? v.trim().toLowerCase() : null)
const dateOf = (v: unknown) => (typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v.trim()) ? v.trim() : null)

export function bandRelease(text: string | null | undefined): Release | null {
  const fields: Record<string, string> = {}
  for (const line of (text ?? '').split('\n')) {
    const at = line.indexOf(':')
    if (at > 0 && !line.startsWith('#')) fields[line.slice(0, at).trim()] = line.slice(at + 1).trim()
  }
  const commit = commitOf(fields.commit)

  return commit === null ? null : { commit, date: dateOf(fields.date) }
}

export function workspaceRelease(text: string | null | undefined): Release | null {
  let data: any = null
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    data = null
  }
  const commit = data !== null && typeof data === 'object' ? commitOf(data.commit) : null

  return commit === null ? null : { commit, date: dateOf(data.date) }
}

// What an old band says: the one way the app gives, then the way with no app (a server, or a computer without it).
export const STALE_LINE = 'Old band: Garrick › Settings › About › Update the band, or ask Claude.'

// The line to show, or null. A band dated later than the workspace is the newer
// one: the workspace is what needs the update, and this line says nothing of that.
export function staleBand(band: Release | null, workspace: Release | null): string | null {
  if (band === null || workspace === null) return null
  if (band.commit.startsWith(workspace.commit) || workspace.commit.startsWith(band.commit)) return null
  if (band.date !== null && workspace.date !== null && band.date > workspace.date) return null

  // Short enough to read whole in the desktop app, which cuts a line that does not fit (#1056): 70 characters at most.
  return STALE_LINE
}

async function checkBand($: any) {
  stale = null
  const root = await findRoot($)
  if (root === null) return
  const dir: string = $.plugin.root
  const own = await $.fs.read(`${parent(parent(parent(dir)))}/VERSION`).catch(() => null)
  const stamp = await $.fs.read(`${root}/System/garrick-version.json`).catch(() => null)
  stale = staleBand(bandRelease(own), workspaceRelease(stamp))
}

async function refresh($: any) {
  await checkBand($).catch(() => { stale = null })
  const found = await findNote($).catch(() => null)
  last = found
  await update($, note, () => found)
  await measure($)

  return found
}

// The note the band last found, kept by the module. A /clear starts a new
// conversation with no session.start, and its atoms start empty, so `note`
// reads null until that conversation's first turn.complete; meanwhile the band
// draws from this, with no figure, since `used` starts empty too. Undefined
// until a search has run in this module, which then searches once; a folder
// with no note above it keeps null and never searches again, so a render
// costs no file read.
let last: Note | null | undefined = undefined
let finding: Promise<Note | null> | null = null
// The line checkBand made, or null: the band is as new as the workspace, or cannot tell.
let stale: string | null = null

async function noteOf($: any): Promise<Note | null> {
  const n = await read($, note)
  if (n !== null) return n
  if (last !== undefined) return last
  finding ??= findNote($).catch(() => null).then(found => (last ??= found))

  return finding
}

// --- Clickable paths -------------------------------------------------------
// Every file and folder in the workspace, relative to its root, by basename.
// find never follows symlinks, so a cloud folder linked into the workspace is
// never walked.
type Index = { root: string; byName: Map<string, string[]> }
let index: Index | null = null

export function buildIndex(root: string, listing: string): Index {
  const byName = new Map<string, string[]>()
  for (const line of listing.split('\n')) {
    if (!line.startsWith(root + '/')) continue
    const rel = line.slice(root.length + 1)
    const name = basename(rel)
    byName.set(name, [...(byName.get(name) ?? []), rel])
  }

  return { root, byName }
}

async function findRoot($: any): Promise<string | null> {
  let dir: string = await $.session.cwd()
  while (dir !== '/') {
    if (await $.fs.exists(`${dir}/System/rules.md`)) return dir
    dir = parent(dir)
  }

  return null
}

async function reindex($: any) {
  const root = await findRoot($)
  if (root === null) return
  const prune = ['.git', 'node_modules', '__pycache__', '.obsidian', '.trash']
  const args = prune.flatMap((name, i) => (i === 0 ? ['-name', name] : ['-o', '-name', name]))
  const { exitCode, stdout } = await $.process.run(['find', root, '(', ...args, ')', '-prune', '-o', '-print'])
  if (exitCode === 0) index = buildIndex(root, stdout)
}

// The workspace-relative path a code span names, or null. Bare names and partial
// paths match by suffix; an ellipsis falls back to the basename. Ambiguity
// prefers the session's folder, then gives up.
export function lookup(idx: Index, span: string, cwdRel: string): string | null {
  const p = span.replace(/:\d+(:\d+)?$/, '').replace(/^\.\//, '').replace(/\/$/, '')
  const tail = p.includes('…') ? basename(p) : p
  const hits = (idx.byName.get(basename(tail)) ?? []).filter(rel => rel === tail || rel.endsWith('/' + tail))
  if (hits.length === 1) return hits[0]!
  const near = hits.filter(rel => cwdRel !== '' && rel.startsWith(cwdRel + '/'))

  return near.length === 1 ? near[0]! : null
}

const looksLikePath = (s: string) =>
  !/[\n`<>|*]/.test(s) && !s.startsWith('-') && (s.includes('/') || /\.[A-Za-z0-9]{1,5}(:\d+)?$/.test(s))

export const fileHref = (abs: string) => 'file://' + abs.split('/').map(encodeURIComponent).join('/')

// Rewrites `path` code spans outside fences into [`path`](file://...) links.
export async function linkify(text: string, resolve: (span: string) => Promise<string | null>): Promise<string> {
  const parts = text.split(/(^```[\s\S]*?^```)/m)
  for (let i = 0; i < parts.length; i += 2) {
    const part = parts[i]!
    let out = ''
    let at = 0
    for (const m of part.matchAll(/(?<!\[)`([^`\n]+)`(?!\]\()/g)) {
      const span = m[1]!
      const abs = looksLikePath(span) ? await resolve(span) : null
      out += part.slice(at, m.index) + (abs ? `[\`${span}\`](${fileHref(abs)})` : m[0])
      at = m.index + m[0].length
    }
    parts[i] = out + part.slice(at)
  }

  return parts.join('')
}

// The session's folder and each folder above it, up to and including the root, never higher.
// A folder outside the root has only the root.
export function foldersUp(cwd: string, root: string): string[] {
  if (cwd !== root && !cwd.startsWith(root + '/')) return [root]
  const out: string[] = []
  for (let dir = cwd; ; dir = parent(dir)) {
    out.push(dir)
    if (dir === root) return out
  }
}

async function resolver($: any) {
  const cwd: string = await $.session.cwd()
  const home: string = (await $.env.get('HOME')) ?? ''

  return async (span: string): Promise<string | null> => {
    const bare = span.replace(/:\d+(:\d+)?$/, '')
    if (bare.startsWith('/') || bare.startsWith('~/')) {
      const abs = bare.startsWith('~/') ? home + bare.slice(1) : bare

      return (await $.fs.exists(abs)) ? abs.replace(/\/$/, '') : null
    }
    if (index === null) return null
    const cwdRel = cwd.startsWith(index.root + '/') ? cwd.slice(index.root.length + 1) : ''
    const rel = lookup(index, span, cwdRel)
    if (rel !== null) return `${index.root}/${rel}`
    // Written this turn, not indexed yet: try each folder from the session's up to the root.
    if (bare.split('/').includes('..')) return null
    for (const base of foldersUp(cwd, index.root)) {
      if (await $.fs.exists(`${base}/${bare}`)) return `${base}/${bare}`.replace(/\/$/, '')
    }

    return null
  }
}

// The workspace root a note was found under.
export const rootOf = (n: Note) => (n.rel === '' ? n.path : n.path.slice(0, n.path.length - n.rel.length - 1))

let running: string | null = null          // the main loop's turn, while it runs

// --- Close ------------------------------------------------------------------
// Close wraps the thread if it needs it, then closes the session where it runs.
// It fails closed: only a wrap that ended cleanly, with the Resume here block
// rewritten, lets the session go, and a turn that is running is never cut off.
//
// The session counts as wrapped when a wrap finished (wrap_lock.py end) after
// its last main-loop turn began, and no turn has run since. The module keeps that, so a reload forgets it and
// Close then wraps once more, which is safe.

// The text a wrap is judged by: the Resume here block, or at a project kept in
// threads, the blocks of its live threads.
export function signature(n: Note | null): string {
  if (n === null) return ''

  return n.resume ?? n.threads.map(t => t.resume).join('\n\n')
}

// A reply that ends by asking: its last character, past closing marks, is a ?.
export function endsWithQuestion(text: string): boolean {
  return text.replace(/[\s*_`"'”’)\]>]+$/, '').endsWith('?')
}

type Host = 'cmux' | 'desktop' | 'terminal' | 'other'

// cmux sets CMUX_SURFACE_ID in every tab it opens; the desktop app draws on
// the `desktop` surface; a plain terminal on `terminal`.
async function hostOf($: any): Promise<Host> {
  if (await $.env.get('CMUX_SURFACE_ID').catch(() => undefined)) return 'cmux'
  const surfaces: string[] = [...((await $.session.surfaces().catch(() => [])) as string[])]
  if (surfaces.includes('terminal')) return 'terminal'
  if (surfaces.includes('desktop')) return 'desktop'

  return 'other'
}

let closing: 'queued' | 'starting' | 'wrapping' | 'closing' | null = null
let wrapTurn: string | null = null          // the turn the wrap runs in, once it starts
let wrapped = false                         // a wrap finished during the last turn, and none has run since
let before: string | null = null            // the block as the running turn found it
let asked = false                           // the running turn put a question to the person
let turnMs: number | null = null            // when the session's last main-loop turn began
let asking = false                          // Wrap was pressed and its turn has not ended: the question is being asked
let askStage: 'pending' | 'running' | null = null     // pending: the wrap's turn has not begun; running: it has
let poller: { cancel: () => void } | null = null

const rels = (n: Note) => (n.resume !== null ? [n.rel] : n.threads.map(t => t.rel))

// When the newest wrap of the thread finished, from the records beside the locks; null when none reads.
async function finishedMs($: any, n: Note): Promise<number | null> {
  const root = rootOf(n)
  let newest: number | null = null
  for (const rel of rels(n)) {
    const path = `${root}/System/generated/${doneFile(rel)}`
    if (!(await $.fs.exists(path).catch(() => false))) continue
    const t = doneFinished(await $.fs.read(path).catch(() => null))
    if (t !== null && (newest === null || t > newest)) newest = t
  }

  return newest
}

// The slot for the thread the band shows, from the last wrap's time, the last turn's
// time and the lock. No model: file reads only.
async function slotFor($: any, n: Note | null): Promise<Slot> {
  if (!liveNote(n)) return null
  const root = rootOf(n)
  const now = Date.now()
  let wrapping = asking
  for (const rel of rels(n)) {
    const path = `${root}/System/generated/${lockFile(rel)}`
    if (!(await $.fs.exists(path).catch(() => false))) continue
    if (lockRunning(lockStart(await $.fs.read(path).catch(() => null)), now)) wrapping = true
  }
  const doneMs = await finishedMs($, n).catch(() => null)

  return bandSlot({ live: true, wrapping, doneMs, turnMs })
}

// Looks again and keeps the answer for the band. While a wrap runs it looks every
// few seconds, so Resume appears when the lock is gone and the wrap's record has landed.
async function evaluate($: any): Promise<Slot> {
  const slot = await slotFor($, await noteOf($).catch(() => null)).catch(() => null)
  await update($, slotAtom, () => slot)
  poller?.cancel()
  poller = null
  if (slot === 'wrapping') poller = $.clock.after(5000, () => { poller = null; void evaluate($).catch(() => undefined) })

  return slot
}

// Wrap, from the button or /garrick: not while one is running on this thread.
async function startWrap($: any, n: Note): Promise<boolean> {
  if ((await slotFor($, n).catch(() => null)) === 'wrapping') {
    $.ui.toast('A wrap is already running.')

    return false
  }
  // The band takes the lock itself where it can, so the guard does not hang on the model following the skill.
  let lock: 'taken' | 'take' | null = null
  if (n.resume !== null) {
    const root = rootOf(n)
    const script = `${root}/System/tools/wrap_lock.py`
    if (await $.fs.exists(script).catch(() => false)) {
      const r = await $.process.run(['python3', script, 'start', n.rel], { timeoutMs: 10_000 }).catch(() => ({ exitCode: 127 }))
      if (r.exitCode === 0) lock = 'taken'
      else if (r.exitCode === 1) {
        $.ui.toast('A wrap is already running.')
        void evaluate($).catch(() => undefined)

        return false
      } else lock = 'take'
    } else lock = 'take'
  }
  asking = true
  askStage = 'pending'
  await update($, slotAtom, () => 'wrapping')
  try {
    await $.prompt.submit({ text: n.resume ? wrapPrompt(n, false, lock) : projectWrapPrompt(n), asUser: true })
  } catch (err) {
    // A prompt that never went must not leave the band saying Wrapping, nor the lock standing.
    asking = false
    askStage = null
    if (lock === 'taken') await $.process.run(['python3', `${rootOf(n)}/System/tools/wrap_lock.py`, 'end', '--abandon', n.rel]).catch(() => undefined)
    await evaluate($).catch(() => undefined)
    throw err
  }
  // A wrap whose turn never begins must not hold the band for ever: ten minutes, as the lock.
  $.clock.after(WRAP_LOCK_MS, () => { if (askStage === 'pending') { asking = false; askStage = null; void evaluate($).catch(() => undefined) } })

  return true
}

const pause = ($: any, ms: number) => new Promise<void>(done => void $.clock.after(ms, () => done()))
const lastLine = (text: string) => String(text).trim().split('\n').pop() ?? ''

async function needsWrap($: any, n: Note | null): Promise<boolean> {
  if (n === null || !resumable(n) || n.status === 'done' || wrapped) return false

  return (await $.session.turns().catch(() => 0)) > 0
}

// Ends the session where it runs. Called a moment after a turn has ended, so
// the desk sees the tab idle.
async function closeSession($: any) {
  const say = (text: string) => $.ui.toast(text)
  try {
    const host = await hostOf($)
    const done = wrapped ? 'Wrapped, but not closed' : 'Not closed'
    if (host === 'cmux') {
      const id: string = await $.session.id()
      let why = ''
      for (let i = 0; i < 3; i++) {
        const r = await $.process.run(['desk', 'close', '--session', id, '--yes'], { timeoutMs: 60_000 })
          .catch((err: unknown) => ({ exitCode: 127, stdout: '', stderr: String(err) }))
        if (r.exitCode === 0) return
        why = lastLine(r.stderr) || lastLine(r.stdout) || 'desk did not answer'
        // The desk reads the transcript, which can lag the turn's end by a moment.
        if (!/mid-turn/.test(why)) break
        await pause($, 2000)
      }
      say(`${done}: ${why}`)
    } else if (host === 'terminal') {
      await $.command.run({ command: 'exit' }).catch(() => say('Wrapped. Type /exit to close this session.'))
    } else if (host === 'desktop') {
      // The mods API has no call that ends a desktop session or archives it.
      say('Wrapped. Archive this session from the sidebar.')
    } else {
      say('Wrapped. Close this session where you opened it.')
    }
  } finally {
    closing = null
  }
}

function closeSoon($: any) {
  closing = 'closing'
  $.clock.after(1000, () => void closeSession($).catch(() => { closing = null }))
}

async function startClose($: any): Promise<string> {
  const n = await noteOf($)
  // Close does not start a wrap beside one that is running, and does not end the session under it.
  if (n !== null && (await slotFor($, n).catch(() => null)) === 'wrapping') {
    closing = null

    return `A wrap of ${n.title} is running. Close it when the wrap has landed.`
  }
  if (n !== null && (await needsWrap($, n))) {
    closing = 'wrapping'
    wrapTurn = null
    // A wrap that cannot be sent must not leave Close answering "already under way" until a reload.
    void Promise.resolve()
      .then(() => wrap($, n, true))
      .catch(() => {
        closing = null
        wrapTurn = null
        $.ui.toast('Not closed: the wrap did not finish.')
      })

    return `Wrapping ${n.title}, then closing.`
  }
  closeSoon($)

  return n === null ? 'Closing.' : `Closing ${n.title}: nothing to wrap.`
}

async function close($: any): Promise<string> {
  if (closing !== null) return 'Close is already under way.'
  const n = await noteOf($)
  if (running !== null) {
    closing = 'queued'

    return `Close waits for the turn to end, then wraps ${n?.title ?? 'the session'} if it needs it.`
  }

  return startClose($)
}

// Why a wrap does not let the session go, or null when it does.
export function wrapFault(reason: string, answer: string, rewrote: boolean, question: boolean): string | null {
  if (reason === 'aborted') return 'Not closed: the wrap was interrupted.'
  if (reason === 'error') return 'Not closed: the wrap ended with an error.'
  if (reason !== 'answer') return 'Not closed: the wrap was refused.'
  if (question || endsWithQuestion(answer)) return 'Not closed: the wrap is waiting on you.'
  if (!rewrote) return 'Not closed: the wrap did not rewrite the Resume here block.'

  return null
}

// Active says nothing: nearly every session is in a live thread. Parked and
// done name themselves; any other word shows in grey.
const STATUS_COLOR: Record<string, string> = { parked: 'yellow', done: 'gray' }

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    // immediate: typed while a turn runs, it answers at once instead of
    // waiting for the turn to end.
    await $.command.register({
      name: 'garrick',
      description: 'Show the Garrick band; "hide" it, "resume" or "wrap" the thread, "close" wraps it if needed and closes the session, "note" shows its Resume here block, "finder" or "open" opens the note',
      argumentHint: '[hide|resume|wrap|close|note|finder|open]',
      immediate: true,
    })
    await refresh($)
    await reindex($).catch(() => undefined)
    await evaluate($).catch(() => undefined)

    return next(e)
  })

  // The main loop's turn begins.
  on('turn.start', async ($, e, next) => {
    if (e.agentId === undefined) {
      running = e.turnId
      asked = false
      wrapped = false
      turnMs = Date.now()
      if (askStage === 'pending') askStage = 'running'      // the wrap's own turn has begun
      if (closing === 'wrapping' && wrapTurn === null) wrapTurn = e.turnId
      const start = await noteOf($).catch(() => null)
      void evaluate($).catch(() => undefined)
      before = start === null ? null : signature(start)
    }

    return next(e)
  })

  // The note may have been rewritten by the turn (thread-wrap, an edit), files
  // may have been added, and the context has grown.
  on('turn.complete', async ($, e, next) => {
    if (e.agentId === undefined) {
      running = null
    }
    const found = await refresh($)
    await reindex($).catch(() => undefined)
    if (e.agentId === undefined) {
      if (askStage !== 'pending') {                         // the turn that was running when Wrap was pressed does not release it
        asking = false
        askStage = null
      }
      turnMs ??= Date.now()       // a turn whose start was missed: taken as begun now, so the band offers Wrap, not Resume
    }
    await evaluate($).catch(() => undefined)
    if (e.agentId === undefined) {
      const rewrote = before !== null && signature(found) !== before
      const doneMs = liveNote(found) ? await finishedMs($, found).catch(() => null) : null
      wrapped = e.reason === 'answer' && doneMs !== null && turnMs !== null && doneMs >= turnMs
      if (closing === 'wrapping' && e.turnId === wrapTurn) {
        const fault = wrapFault(e.reason, e.answer, rewrote, asked)
        wrapTurn = null
        if (fault === null) {
          closeSoon($)
        } else {
          closing = null
          $.ui.toast(fault)
        }
      } else if (closing === 'queued') {
        // Submitted once this hook has answered, as a command's prompt is.
        closing = 'starting'
        $.clock.after(50, () => void startClose($).then(t => $.ui.toast(t)).catch(() => { closing = null }))
      }
    }

    return next(e)
  })

  // The turn put a question to the person in a dialog: it is waiting on them.
  on('tool.call', { tool: 'AskUserQuestion' }, async ($, e, next) => {
    asked = true

    return next(e)
  })

  // After a compaction the API has no figure until the next response, so the
  // band shows none rather than the one from before.
  on('session.compact', async ($, e, next) => {
    const done = await next(e)
    await measure($).catch(() => undefined)

    return done
  })

  // A /clear, typed or from the band, ends the conversation and goes on in a
  // new one with no session.start; so does a resume. The new conversation has
  // no figure until its first reply, so the band shows none rather than the
  // old one's, which may be red and tell the person to clear again. Its atoms
  // start empty, `note` too, so the band draws from noteOf()'s fallback.
  // After a clear the last turn belongs to a conversation that is gone, so the
  // band forgets it and offers Resume, not Wrap (#746). A resume may still need
  // a wrap: only the reason 'clear' resets, and any other reason leaves them.
  on('session.end', async ($, e, next) => {
    await update($, used, () => null).catch(() => undefined)
    const cleared = e.reason === 'clear'
    if (cleared) {
      turnMs = null
      wrapped = false
    }
    const done = await next(e)
    if (cleared) await evaluate($).catch(() => undefined)

    return done
  })

  on('ui.render', { component: 'AssistantMessage' }, async ($, e, next) => {
    const text = await linkify(e.props.text, await resolver($))

    return text === e.props.text ? next(e) : next({ ...e, props: { ...e.props, text } })
  })

  // /garrick shows the band and /garrick hide takes it away; any other word
  // shows it too. Not a toggle: the [-] beside the band is Claude Code's own
  // fold, which a mod can neither read nor undo, so a toggle would guess wrong.
  on('command.run', { command: 'garrick' }, async ($, e) => {
    const arg = String(e.args ?? '').trim().toLowerCase()
    if (arg === 'hide') {
      await update($, isHidden, () => true)

      return { text: 'Garrick band hidden. /garrick brings it back.' }
    }
    await update($, isHidden, () => false)
    const shown = 'Garrick band shown. If it is folded under [+], ctrl+x ctrl+a opens it.'
    if (arg === '' || arg === 'show') return { text: shown }
    if (arg === 'close') return { text: await close($) }
    const current = await noteOf($)
    if (arg === 'finder' || arg === 'open' || arg === 'obsidian') {
      // `/garrick obsidian` stays as an alias of `/garrick open` for this release.
      const what = arg === 'finder' ? 'Finder' : 'Note'
      if (current === null || current.path === '') return { text: 'No project or thread note above this folder.' }
      const switched = (await launchers($, rootOf(current))).on
      if (switched[arg === 'finder' ? 'finder' : 'note'] === false) return { text: switchedOff(what) }
      if (!(arg === 'finder' ? current.finder : current.note)) return { text: arg === 'finder' ? 'Finder is not available here.' : 'The note is not available here.' }
      void (arg === 'finder' ? finder($, current) : openFile($, current))

      return { text: `Opening ${current.title} in ${arg === 'finder' ? 'Finder' : 'your app for notes'}.` }
    }
    if (!resumable(current)) return { text: 'No Resume here block above this folder.' }
    if (arg === 'note') {
      await openNote($, current)

      return { text: 'Resume here pane opened.' }
    }
    if (arg === 'resume' || arg === 'wrap') {
      if (arg === 'wrap' && (await slotFor($, current).catch(() => null)) === 'wrapping') return { text: 'A wrap is already running.' }
      // Submitted once this hook has answered: a prompt submitted from inside a
      // command.run hook would wait on the very turn the hook is holding.
      $.clock.after(50, () => void (arg === 'resume' ? resume($, current) : startWrap($, current).catch(() => $.ui.toast('The wrap did not start.'))))

      return { text: `${arg === 'resume' ? 'Resuming' : 'Wrapping'} ${current.title}.` }
    }

    return { text: `Unknown argument "${arg}": use hide, resume, wrap, close, note, finder or open.` }
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const current = await noteOf($)
    if (e.props.hasSurvey || current === null || (await read($, isHidden))) return next(e)

    const percent = await read($, used)
    const chosen = await read($, slotAtom)
    // Before the first look the band offers Wrap on any thread that is not finished, as it always did.
    const slot: Slot = chosen === 'unknown' ? (resumable(current) && current.status !== 'done' ? 'wrap' : null) : chosen
    const { Box, Text, Button, ...rest } = $.ui.resolve(e)
    const Raster = (rest as any).Raster
    // Without Raster, the same cabinet in two rows of text.
    const mark = Raster ? (
      <Raster key="mark" columns={MARK.columns} rows={MARK.rows} cells={markCells()} />
    ) : (
      <Box flexDirection="column">
        <Text>█ <Text color="#3d73e0">▀▀</Text></Text>
        <Text>█ ██</Text>
      </Box>
    )

    // Two lines: where the session is, then what can be done there, every
    // button at one weight.
    return (
      <Box flexDirection="row" gap={1}>
        {mark}
        <Box flexDirection="column" flexGrow={1} flexShrink={1}>
          <Text wrap="truncate-end">
            <Text bold color="#3d73e0">Garrick</Text>
            <Text dimColor> · </Text>
            <Text bold>{current.where}</Text>
            {current.status && current.status !== 'active' && <Text color={STATUS_COLOR[current.status] ?? 'gray'}> {current.status}</Text>}
            {percent !== null && <Text dimColor> · </Text>}
            {percent !== null && (
              <Text {...(percent > FULL ? { color: 'red' } : { dimColor: true })}>{percent}%</Text>
            )}
          </Text>
          {stale !== null && <Text dimColor wrap="truncate-end">{stale}</Text>}
          <Box flexDirection="row" gap={2}>
            {slot === 'wrap' && resumable(current) && (
              <Button key="wrap" label="Wrap" hotkey="w" plain onPress={() => void startWrap($, current).catch(() => $.ui.toast('The wrap did not start.'))} />
            )}
            {slot === 'resume' && resumable(current) && (
              <Button key="resume" label="Resume" hotkey="r" plain onPress={() => void resume($, current)} />
            )}
            {slot === 'wrapping' && <Text dimColor>Wrapping…</Text>}
            <Button key="clear" label="Clear" hotkey="c" plain onPress={() => void clear($)} />
            <Button key="close" label="Close" hotkey="q" plain onPress={() => void close($).then(t => $.ui.toast(t))} />
            {current.finder && <Button key="finder" label="Finder" hotkey="f" plain onPress={() => void finder($, current)} />}
            {current.note && <Button key="note" label="Note" hotkey="n" plain onPress={() => void openFile($, current)} />}
          </Box>
        </Box>
      </Box>
    )
  })

  // The block as the renderer draws a reply: tables, emphasis, and links a
  // click opens, wikilinks and file paths included. For the whole note, typeset,
  // the pane offers the note and Finder as the band does.
  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text, Button, Markdown } = $.ui.resolve(e)
    const current = await noteOf($)
    if (!resumable(current)) return <Text dimColor>No Resume here block found.</Text>
    const byTarget = (target: string) => {
      if (index === null) return null
      const rel = lookup(index, /\.[A-Za-z0-9]{1,5}$/.test(target) ? target : `${target}.md`, '')

      return rel === null ? null : `${index.root}/${rel}`
    }
    // The note's own block, or at a project kept in threads, each thread's.
    const blocks: Thread[] = current.resume !== null
      ? [{ title: current.heading ?? 'Resume here', rel: current.rel, heading: current.heading, resume: current.resume }]
      : current.threads.map(t => ({ ...t, title: `${t.title} · ${t.heading ?? 'Resume here'}` }))
    const resolve = await resolver($)
    const texts = await Promise.all(blocks.map(b => linkify(paneMarkdown(b.resume.slice(0, 20000), byTarget), resolve)))

    return (
      <Box flexDirection="column" gap={1}>
        {blocks.map((b, i) => (
          <Box key={`block-${i}`} flexDirection="column" gap={1}>
            <Box flexDirection="row" gap={2}>
              <Text bold color="#3d73e0">{b.title}</Text>
              <Text dimColor wrap="truncate-end">{b.rel}</Text>
            </Box>
            <Markdown text={texts[i]!} />
          </Box>
        ))}
        {(current.note || current.finder) && (
          <Box flexDirection="row" gap={2}>
            {current.note && <Button key="pane-note" label="Open the note" hotkey="n" plain onPress={() => void openFile($, current)} />}
            {current.finder && <Button key="pane-finder" label="Reveal in Finder" hotkey="f" plain dimColor onPress={() => void finder($, current)} />}
          </Box>
        )}
      </Box>
    )
  })
}
