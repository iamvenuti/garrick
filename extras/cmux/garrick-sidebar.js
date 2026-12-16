// garrick-sidebar.js: a cmux sidebar for a Garrick workspace (#22).
//
// Each cmux workspace by name, with its unread count, and its tabs under it,
// one line each. A tab whose agent started in a project of the workspace is
// named by its work: "Project" in the project or a folder of it, "Project /
// Thread" in a thread or below (#862), by the rule of page_action.cmux_folder.
// Elsewhere, a tab titled by a path, or with a title that says only which
// program runs in it (Claude Code, Codex, a shell), shows the last part of its
// folder instead. Each tab's dot is
// blue while its agent is working, orange when it has an unread notification,
// grey otherwise. cmux reports every finished turn as needs_input, so that
// state alone does not colour it. A workspace with a colour in cmux has a bar
// of it before its name: the desk sets a zone's workspace to the colour its
// zone has in the status page's Settings. The zone's icon is not drawn, since
// a sidebar cannot read the file that names it. Click a workspace to select
// it, a tab to focus it. Garrick's mark sits on top. The Garrick app is the
// one place the status page opens, and the app has no link a sidebar can follow
// to show its window, so the mark opens nothing.
//
// Install: where cmux is installed, install.py links
// ~/.config/cmux/sidebars/garrick.js to this file in the copy of Garrick it
// keeps, and selects it unless another sidebar is selected; every update keeps
// the link on the new release (#862). By hand: link it there, then
// `cmux sidebar select garrick`. Right-click the sidebar button to go back to
// cmux's own, which can still drag workspaces into another order.
//
// Written from cmux's published custom-sidebar API (docs/custom-sidebars.md
// in the cmux repository), with nothing from the templates cmux ships. MIT,
// like the rest of Garrick.

// The mark's dark-ground colours (docs/assets/brand.md): the runtime does not
// say whether cmux is light or dark, and its sidebar follows the terminal's
// background, dark by default.
const INK = "#F5F0E6";
const BLUE = "#8EB1F5";
const GREY = "#8A8F98";

// A title that names the program, not the work, after any spinner or symbol
// an agent puts in front of it.
const GENERIC = /^(claude code|claude|codex|zsh|bash|fish|sh|login|terminal)$/i;

// A name page_action.cmux_folder takes for a project or a thread: not empty,
// not hidden, not starting with "_", and not "Threads". A sidebar cannot read
// files, so whether the note is there is not checked; the names a project is
// never (Inbox, Sources, Deliverables) are left out, as the Finder menu leaves them.
const NOT_A_PROJECT = ["Inbox", "Sources", "Deliverables"];

function named(n) {
  return !!n && n.charAt(0) !== "." && n.charAt(0) !== "_" && n !== "Threads";
}

// The work a folder is in: "Project" for a project or any folder of it,
// "Project / Thread" for a thread or any folder below it, "" outside the
// Zones/<Zone>/<Project> of a workspace. Sources/Threads/X is no thread.
function workName(folder) {
  const parts = (folder || "").replace(/\/+$/, "").split("/");
  const z = parts.indexOf("Zones");
  if (z < 0 || parts.length < z + 3) return "";
  const zone = parts[z + 1], project = parts[z + 2];
  if (!named(zone) || !named(project) || NOT_A_PROJECT.indexOf(project) >= 0) return "";
  const thread = parts[z + 3] === "Threads" ? parts[z + 4] : "";
  return named(thread) ? project + " / " + thread : project;
}

// Where the tab's agent started: its own folder when cmux gives one, else the tab's.
function startFolder(w, t) {
  const agent = (w && w.agents ? w.agents : []).find((a) => a.panelId === t.id) || {};
  return [agent.cwd, agent.workingDirectory, t.directory].find((d) => typeof d === "string" && d) || "";
}

function tabName(t, w) {
  const work = workName(startFolder(w, t));
  if (work) return work;
  const title = (t.title || "").replace(/^[^A-Za-z0-9~\/]+/, "").trim();
  if (title && !GENERIC.test(title) && title.indexOf("/") < 0 && title.charAt(0) !== "~") return title;
  const folder = (t.directory || "").replace(/\/+$/, "");
  return folder ? folder.slice(folder.lastIndexOf("/") + 1) : title || "Tab";
}

function dot(w, t) {
  const working = (w.agents || []).some((a) => a.panelId === t.id && a.status === "working");
  return working ? BLUE : t.hasUnread ? "orange" : GREY;
}

// The workspace's colour as cmux holds it, for the bar before its name; clear
// when it has none, so every name still starts at the same place.
function swatch(w) {
  return /^#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?$/.test(w.color || "") ? w.color : "clear";
}

// The small cut on its 16-point grid, in plain rectangles: the spine, the
// open compartment in blue, the closed one beneath it.
function mark() {
  return HStack({ spacing: 1 }, [
    Rectangle().fill(INK).frame({ width: 5, height: 14 }),
    VStack({ spacing: 1 }, [
      Rectangle().fill(BLUE).frame({ width: 8, height: 6 }),
      Rectangle().fill(INK).frame({ width: 8, height: 7 }),
    ]),
  ]).padding(1);
}

sidebar(() =>
  VStack({ spacing: 4 }, [
    HStack({ spacing: 8 }, [mark(), Text("Garrick").font("headline").color(INK), Spacer()]).padding(8),
    Divider(),
    ForEach({ items: () => data.workspaces() ?? [], key: (w) => w.id }, (w) =>
      VStack({ spacing: 1 }, [
        HStack({ spacing: 6 }, [
          Capsule().fill(() => swatch(w())).frame({ width: 4, height: 14 }),
          Text(() => w().title).weight("semibold").lineLimit(1),
          Spacer(),
          Text(() => (w().unread > 0 ? String(w().unread) : "")).font("caption").color("orange"),
        ])
          .padding(6)
          .background(() => (w().selected ? "#FFFFFF14" : null))
          .cornerRadius(6)
          .hoverBackground("#FFFFFF0D")
          .onTap(() => cmux("workspace.select", { workspace_id: w().id })),
        ForEach({ items: () => w().tabs ?? [], key: (t) => t.id }, (t) =>
          HStack({ spacing: 7 }, [
            Circle({ size: 7 }).fill(() => dot(w(), t())),
            Text(() => tabName(t(), w())).lineLimit(1).secondary(),
            Spacer(),
          ])
            .paddingHorizontal(18)
            .paddingVertical(3)
            .hoverBackground("#FFFFFF0D")
            .onTap(() => {
              if (t().surfaceId) cmux("surface.focus", { surface_id: t().surfaceId, workspace_id: w().id });
            })
        ),
      ])
    ),
    Spacer(),
  ])
);
