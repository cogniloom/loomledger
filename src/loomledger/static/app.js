"use strict";
const app = document.querySelector("#app"),
  modal = document.querySelector("dialog"),
  alertBox = document.querySelector("#error");
let key = "",
  user,
  project = "",
  page = 0,
  generation = 0,
  selected = "",
  archive = false,
  query = "",
  sort = "Updated";
const views = [
  "Memory atlas",
  "Decisions",
  "Review queue",
  "Quality",
  "Projects",
  "Devices",
  "Backups",
  "Usage",
  "Handoffs",
  "Failed approaches",
];
const descriptions = [
  "Browse, search, and inspect project memory and its revisions.",
  "Trace decisions through retained revisions.",
  "Inspect proposals before making them active.",
  "Check stale notes and possible duplicates.",
  "Manage the projects available to this account.",
  "Inspect access grants and issue scoped keys.",
  "Download a snapshot and plan recovery.",
  "Project activity over the last 30 UTC days and current database size.",
  "Check the branch, commit and remaining tasks before resuming work.",
  "Review previous attempts and when to reconsider them.",
];
const paths = [
  "M2 5l7-3 6 3 7-3v17l-7 3-6-3-7 3z M9 2v17 M15 5v17",
  "M10 5a2 2 0 1 0 4 0a2 2 0 1 0-4 0 M3 18a2 2 0 1 0 4 0a2 2 0 1 0-4 0 M17 18a2 2 0 1 0 4 0a2 2 0 1 0-4 0 M6 16l5-9m2 0 5 9",
  "M3 3h18v18H3z M7 12l4 4 6-7",
  "M12 2l9 4v6q0 6-9 10-9-4-9-10V6z M8 12l3 3 5-6",
  "M2 5h7l3 3h10v12H2z",
  "M2 4h20v13H2z M12 17v4m-5 0h10",
  "M2 6a10 4 0 1 0 20 0a10 4 0 1 0-20 0v12a10 4 0 0 0 20 0V6M2 12a10 4 0 0 0 20 0",
  "M3 21v-6m6 6V9m6 12V3m6 18V7",
  "M3 7h17l-5-5m5 5-5 5M21 17H4l5 5m-5-5 5-5",
  "M12 3 2 21h20zM12 9v5m0 3v1",
  "M10 3H3v18h7 M9 12h13l-5-5m5 5-5 5",
  "M5 2h10l5 5v15H5z M14 2v6h6M9 12h7m-7 5h7",
  "M16 16l5 5M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0",
  "M3 4h18l-7 8v7l-4 2v-9z",
];
function icon(i) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"),
    p = document.createElementNS(svg.namespaceURI, "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  p.setAttribute("d", paths[i]);
  svg.append(p);
  return svg;
}
function el(tag, cls, ...children) {
  const e = document.createElement(tag);
  e.className = cls;
  e.append(...children.filter((c) => c != null));
  return e;
}
const box = (cls, ...kids) => el("div", cls, ...kids),
  row = (...kids) => box("row", ...kids),
  stack = (...kids) => box("stack", ...kids),
  small = (t) => el("small", "", t),
  heading = (t) => el("h3", "", t),
  para = (t) => el("p", "", t),
  brand = () => box("brand", "LoomLedger");
async function run(fn) {
  const out = modal.open ? modal.querySelector(".error") : alertBox;
  out.textContent = "";
  try {
    await fn();
  } catch (err) {
    if (err.name !== "AbortError") {
      const dest = modal.open ? modal.querySelector(".error") : alertBox;
      dest.textContent = err.message;
      dest.scrollIntoView({ block: "nearest" });
    }
  }
}
function button(label, fn, cls = "") {
  const b = el("button", cls, label);
  b.type = "button";
  b.onclick = () =>
    run(async () => {
      b.disabled = true;
      try {
        await fn();
      } finally {
        b.disabled = false;
      }
    });
  return b;
}
function field(name, input) {
  return el("label", "", name, input);
}
function input(value = "", type = "text") {
  const i = el("input", "");
  i.type = type;
  i.value = value;
  i.required = true;
  return i;
}
function select(items, value) {
  const s = el("select", "");
  for (const item of items)
    s.add(new Option(item, item, false, item === value));
  return s;
}
function form(label, save, ...fields) {
  const submit = el("button", "primary", label),
    f = el("form", "", ...fields, submit);
  f.onsubmit = (e) => {
    e.preventDefault();
    if (!submit.disabled)
      run(async () => {
        submit.disabled = true;
        try {
          await save();
        } finally {
          submit.disabled = false;
        }
      });
  };
  return f;
}
function dialog(title, ...children) {
  const close = button("Close", () => modal.close(), "compact");
  modal.replaceChildren(
    stack(row(el("h2", "", title), close), ...children, box("error")),
  );
  if (!modal.open) modal.showModal();
}
modal.onclose = () => modal.replaceChildren();
async function api(action, args = {}) {
  if (isDemo) return window.ledgerDemo.api(action, args);
  const id = generation;
  const response = await fetch("/ui/" + action, {
    method: "POST",
    redirect: "error",
    cache: "no-store",
    headers: {
      Authorization: "Bearer " + key,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(args),
  });
  const result =
    response.ok && action === "backup"
      ? await response.blob()
      : await response.json().catch(() => ({
          error: "Unable to connect. Check your access key.",
        }));
  if (id !== generation) throw new DOMException("View changed", "AbortError");
  if (!response.ok || result.error)
    throw Error(result.error || "Request failed");
  return result;
}
function login() {
  generation++;
  key = "";
  user = null;
  project = "";
  page = 0;
  selected = query = "";
  archive = false;
  modal.close();
  alertBox.textContent = "";
  const pass = input("", "password");
  pass.autocomplete = "off";
  app.replaceChildren(
    box(
      "login stack",

      heading("Open your workspace"),
      form(
        "Sign in",
        async () => {
          key = pass.value.trim();
          pass.value = "";
          try {
            user = await api("memory_projects");
          } catch (e) {
            key = "";
            throw e;
          }
          await render();
        },
        field("Access key", pass),
      ),
      small("Use a device key or create an operator key on the server."),
      el("code", "", "loomledger admin NAME"),
    ),
  );
  launch();
}
function navigate(index, topic = "", archived = false) {
  page = index;
  selected = topic;
  archive = archived;
  query = "";
  return render();
}
const admin = () => user.role === "admin",
  editor = () => admin() || user.role === "editor";
async function render() {
  generation++;
  if (!user.projects.includes(project)) project = user.projects[0] || "";
  if (!project && (page < 4 || page >= 8)) page = 4;
  const picker = select(user.projects, project);
  picker.onchange = () =>
    run(() => {
      project = picker.value;
      return navigate(page);
    });
  const nav = el("nav", "");
  [0, 1, 8, 9, 2, 3, 4, 5, 6, 7].forEach((i) => {
    const v = views[i];
    if (i === 4) nav.append(el("hr", ""));
    if (!admin() && [5, 6].includes(i)) return;
    const b = button(v, () => navigate(i), page === i ? "selected" : "");
    b.dataset.view = i;
    b.setAttribute("aria-label", v);
    b.prepend(icon(i));
    nav.append(b);
  });
  const logout = isDemo
    ? button("Exit demo", () => location.assign("/"))
    : button("Sign out", login);
  logout.prepend(icon(10));
  const title = el(
    "header",
    "",
    box("", el("h1", "", views[page]), para(descriptions[page])),
  );
  const main = el("main", "", title);
  app.replaceChildren(
    el(
      "aside",
      "",
      brand(),
      field(isDemo ? "Demo · changes are temporary" : "Project", picker),
      nav,
      el("footer", "", small(user.name + " · " + user.role), logout),
    ),
    main,
  );
  if (innerWidth <= 950)
    nav
      .querySelector(".selected")
      ?.scrollIntoView({ block: "nearest", inline: "nearest" });
  if (page === 4) return projects(main, title);
  if (page === 5) return devices(main, title);
  if (page === 6) return backups(main);
  if (!project) return main.append(para("Choose a project to begin."));
  const loading = small("Loading…");
  main.append(loading);
  const data = await api("overview", { project });
  loading.remove();
  if (page === 7) return usage(main, data);
  while (data.notes.length < data.total) {
    const next = await api("overview", { project, offset: data.notes.length });
    if (!next.notes.length) break;
    data.notes.push(...next.notes);
  }
  if (page === 3) {
    data.issues.stale = data.notes
      .filter((n) => n.status === "stale")
      .map((n) => n.topic);
    return quality(main, data.issues);
  }
  explorer(main, title, data.notes);
}
function date(value, short = false) {
  return new Date(value).toLocaleDateString(
    undefined,
    short
      ? { month: "short", day: "numeric", year: "numeric" }
      : {
          month: "short",
          day: "numeric",
          year: "numeric",
          hour: "2-digit",
          minute: "2-digit",
        },
  );
}
const pageKinds = { 1: "decision", 8: "handoff", 9: "failure" };
function explorer(main, title, notes) {
  if (user.role !== "reader" && page !== 2)
    title.append(
      button(
        "＋  " +
          ({ 8: "New handoff", 9: "Record failure" }[page] || "New note"),
        () => edit(),
        "primary",
      ),
    );
  const search = input(query, "search");
  search.placeholder =
    archive || page === 2
      ? "Search topics, excerpts, authors, or sources…"
      : "Search notes, topics, authors, or sources…";
  search.setAttribute("aria-label", search.placeholder);
  title.className = "topline";
  title.firstChild.replaceWith(
    box(
      "crumb",
      icon(page),
      el("span", "", isDemo ? "Demo" : "Workspace"),
      small("/"),
      views[page],
    ),
  );
  const searchbar = box("searchbar", icon(12), search, el("kbd", "", "⌘ K"));
  title.insertBefore(searchbar, title.querySelector(".primary"));
  const toolbar = box("toolbar"),
    list = box("panel list"),
    detail = box("panel stack");
  if (page !== 2)
    toolbar.append(
      box(
        "group",
        ...["Current", "Archived"].map((name, i) =>
          button(
            name,
            () => navigate(page, "", !!i),
            archive === !!i ? "selected" : "",
          ),
        ),
      ),
    );
  const hint = small("");
  hint.setAttribute("role", "status");
  list.setAttribute("aria-label", "Note results");
  main.classList.add("browsing");
  main.append(box("split", list, detail));
  const types = select(
    ["All types", ...new Set(notes.map((n) => n.kind))],
    "All types",
  );
  const states = select(
    [
      "Any status",
      "verified",
      "active",
      "proposed",
      "stale",
      "disputed",
      "superseded",
    ],
    "Any status",
  );
  types.setAttribute("aria-label", "Note type");
  states.setAttribute("aria-label", "Status");
  if (page === 0) toolbar.append(types);
  if (page !== 2 && !archive) toolbar.append(states);
  types.onchange = states.onchange = () => filter();
  let map;
  if (page === 0) {
    map = atlas(main, title, notes, types, states, filter);
    map.addEventListener("current", () => {
      const target = types.value;
      navigate(0).then(() => {
        const t = app.querySelector('[aria-label="Note type"]');
        t.value = target;
        t.onchange();
      });
    });
  }
  const order = select(["Updated", "Topic"], sort);
  order.className = "compact";
  order.setAttribute("aria-label", "Sort notes");
  toolbar.append(order);
  order.onchange = () => {
    sort = order.value;
    filter();
  };
  let timer,
    matches = new Set(),
    pending = false;
  function searchNotes() {
    clearTimeout(timer);
    const term = query.trim();
    matches = new Set();
    pending = !archive && page !== 2 && term.length >= 3;
    hint.textContent = pending ? "Searching full text…" : "";
    filter();
    if (!pending) return;
    const id = generation;
    timer = setTimeout(async () => {
      if (generation !== id) return;
      try {
        const result = await api("memory_search", {
          project,
          query: term,
          limit: 25,
          kind: pageKinds[page] || null,
        });
        if (term !== query.trim()) return;
        matches = new Set(result.notes.map((n) => n.topic));
        hint.textContent = "Includes up to 25 ranked full-text results.";
      } catch (err) {
        if (generation !== id || term !== query.trim()) return;
        hint.textContent = "Full-text unavailable. Showing local matches.";
      }
      pending = false;
      filter();
    }, 300);
  }
  search.oninput = () => {
    query = search.value;
    selected = "";
    searchNotes();
  };
  function filter() {
    const term = query.trim().toLowerCase();
    document
      .querySelectorAll(".node")
      .forEach((node) =>
        node.setAttribute(
          "aria-pressed",
          String(node.dataset.kind === types.value),
        ),
      );
    const rows = notes.filter(
      (n) =>
        (types.selectedIndex === 0 || n.kind === types.value) &&
        (states.selectedIndex === 0 || n.status === states.value) &&
        (!pageKinds[page] || n.kind === pageKinds[page]) &&
        (page === 2
          ? n.status === "proposed"
          : (n.status === "archived") === archive) &&
        (matches.has(n.topic) ||
          [n.topic, n.excerpt, n.author, n.source, n.kind, n.status]
            .join(" ")
            .toLowerCase()
            .includes(term)),
    );
    if (sort === "Topic") rows.sort((a, b) => a.topic.localeCompare(b.topic));
    list.replaceChildren(toolbar);
    list.setAttribute("aria-label", rows.length + " results");
    if (hint.textContent) list.append(hint);
    if (!rows.length) {
      if (map) stars(map, [], []);
      delete detail.dataset.topic;
      if (!notes.length && page === 0 && !archive && !term) {
        detail.replaceChildren(
          heading("What should the next session know?"),
          para(
            "Start with a decision that changed how you work. Include the reason and a file or commit that supports it.",
          ),
          small(
            "Proposals stay in the review queue. Active and verified notes can appear in a task brief.",
          ),
          user.role === "reader"
            ? small("Ask an editor to add a first decision.")
            : button(
                "Record a decision",
                () => edit({ kind: "decision" }),
                "primary",
              ),
        );
        return;
      }
      detail.replaceChildren(
        heading(pending ? "Searching…" : "No matching notes"),
        small(pending ? "" : query ? "Try another term." : "Nothing here yet."),
      );
      return;
    }
    const items = rows.map((n) => {
      const b = button(
        box(
          "note-row",
          itemIcon(n.kind),
          box(
            "label",
            el("span", "", pretty(n.topic)),
            small("v" + n.revision + "  ·  " + n.kind),
          ),
          box(
            "item-meta",
            small(age(n.updated)),
            el("span", "state " + n.status, n.status),
          ),
        ),
        () => show(n, b, true),
        "item",
      );
      list.append(b);
      return b;
    });
    if (map) stars(map, rows, items);
    const index = Math.max(
      0,
      rows.findIndex((n) => n.topic === selected),
    );
    if (index) list.scrollTop = items[index].offsetTop - items[0].offsetTop;
    highlight(rows[index].topic);
    if (detail.dataset.topic === rows[index].topic)
      items[index].classList.add("selected");
    else run(() => show(rows[index], items[index]));
  }
  function highlight(topic) {
    map
      ?.querySelectorAll(".star")
      .forEach((star) =>
        star.classList.toggle("lit", star.dataset.topic === topic),
      );
  }
  async function show(n, b, scroll) {
    highlight(n.topic);
    if (scroll && innerWidth > 950) b.scrollIntoView({ block: "nearest" });
    detail.dataset.topic = selected = n.topic;
    list.querySelector(".item.selected")?.classList.remove("selected");
    b.classList.add("selected");
    const content = box("stack", small("Loading…"));
    detail.replaceChildren(content);
    detail.scrollTop = 0;
    if (scroll && innerWidth <= 950) detail.scrollIntoView();
    const args = { project, topic: n.topic };
    const [note, { history }] = await Promise.all([
      api("memory_read", args),
      api("memory_history", args),
    ]);
    if (!content.isConnected) return;
    const actions = row();
    if (editor()) {
      actions.append(
        button(note.archived ? "Restore" : "Edit", () => edit(note), "compact"),
      );
      if (!note.archived)
        actions.append(
          button("Archive", () => confirmChange(note, "Archive"), "compact"),
        );
      if (note.status === "proposed")
        actions.append(
          button("Dispute", () => confirmChange(note, "Dispute"), "compact"),
          button(
            "Approve",
            () => confirmChange(note, "Approve"),
            "primary compact",
          ),
        );
    }
    if (user.role !== "reader" && !note.archived)
      actions.append(button("Feedback", () => feedback(note), "compact"));
    const timeline = box("timeline");
    for (const h of history)
      timeline.append(
        row(
          "v" + h.revision + " · " + h.author + " · " + h.status,
          small(date(h.updated)),
          h.revision !== note.revision
            ? button(
                "Compare",
                async () => {
                  const old = await api("memory_read", {
                    ...args,
                    revision: h.revision,
                  });
                  dialog(
                    note.topic,
                    box(
                      "compare",
                      ...[old, note].map((r) =>
                        stack(
                          heading("Revision " + r.revision),
                          small(r.kind + " · " + r.status + " · " + r.author),
                          para(r.body),
                          source(r.source),
                          el("pre", "", JSON.stringify(r.evidence, null, 2)),
                        ),
                      ),
                    ),
                  );
                },
                "compact",
              )
            : small("Current"),
        ),
      );
    content.replaceChildren(
      box(
        "note-title",
        row(itemIcon(note.kind), el("h2", "", pretty(note.topic))),
        actions,
      ),
      box(
        "",
        ...[
          note.kind,
          note.status,
          note.expires && new Date(note.expires) <= new Date()
            ? "expired"
            : null,
        ]
          .filter(Boolean)
          .map((t) => el("span", "badge", t)),
      ),
      box(
        "meta",
        small("v" + note.revision),
        source(note.source),
        small(age(note.updated)),
        small(note.author),
      ),
      para(note.body),
      note.expires ? small("Expires " + date(note.expires)) : "",
      !isDemo && !note.archived
        ? button("Preview Codex recall", () => preview(note), "compact")
        : null,
    );
    const extra = { ...note.evidence };
    for (const [name, label] of structuredFields[note.kind] || []) {
      const value = extra[name];
      if (value != null)
        content.append(
          stat(
            label,
            para(
              Array.isArray(value)
                ? value.join("\n") || "None recorded"
                : String(value),
            ),
          ),
        );
      delete extra[name];
    }
    if (Object.keys(extra).length)
      content.append(
        heading("Evidence"),
        el("pre", "", JSON.stringify(extra, null, 2)),
      );
    content.append(el("hr", ""), heading("Revision history"), timeline);
  }
  searchNotes();
}
function preview(note) {
  const task = input(note.topic.replaceAll("/", " "));
  task.maxLength = 512;
  const results = stack();
  results.setAttribute("aria-live", "polite");
  dialog(
    "What will Codex recall?",
    small(
      "Run memory_bootstrap with the normal budget in this project. This counts as a brief. No model is called.",
    ),
    form(
      "Run preview",
      async () => {
        const brief = await api("memory_bootstrap", {
          project,
          task: task.value,
        });
        results.replaceChildren(
          ...brief.matches.map((hit) =>
            box(
              "panel stack",
              row(heading(pretty(hit.topic)), small("v" + hit.revision)),
              para(hit.excerpt),
              small(hit.source || hit.topic),
            ),
          ),
        );
        if (!brief.matches.length)
          results.append(
            para(
              "No matching active notes. Check the review queue or try different keywords.",
            ),
          );
      },
      field("Task keywords", task),
    ),
    results,
  );
}
function feedback(note) {
  const rating = select(["helpful", "unhelpful", "outdated"]),
    comment = el("textarea", "");
  dialog(
    "Revision feedback",
    form(
      "Submit feedback",
      async () => {
        await api("memory_feedback", {
          project,
          topic: note.topic,
          expected_revision: note.revision,
          rating: rating.value,
          comment: comment.value,
        });
        dialog(
          "Feedback saved",
          para(note.topic + " · v" + note.revision + " · " + rating.value),
        );
      },
      small(note.topic + " · v" + note.revision),
      field("Rating", rating),
      field("Comment (optional)", comment),
    ),
  );
}
function source(s) {
  if (/^https?:\/\/[^\s]+$/i.test(s)) {
    const a = el("a", "source", s + " ↗");
    a.href = s;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    return a;
  }
  return box("source", s);
}
function stat(label, value) {
  return box("", el("small", "caption", label), value);
}
function confirmChange(n, label) {
  dialog(
    label + " note?",
    para(project + " / " + n.topic + " · v" + n.revision),
    button(
      label,
      async () => {
        const args = { project, topic: n.topic, expected_revision: n.revision };
        if (label === "Archive") await api("memory_archive", args);
        else
          await api("memory_review", {
            ...args,
            status: label === "Approve" ? "active" : "disputed",
          });
        modal.close();
        await render();
      },
      "primary",
    ),
  );
}
const structuredFields = {
  failure: [["reconsider", "When to reconsider"]],
  handoff: [
    ["branch", "Branch"],
    ["commit", "Commit"],
    ["tests", "Tests", true],
    ["pending", "Pending", true],
    ["next_steps", "Next steps", true],
  ],
};
function edit(n = {}) {
  const topic = input(n.topic),
    body = el("textarea", ""),
    src = input(n.source),
    kind = select(
      [
        "lesson",
        "decision",
        "failure",
        "handoff",
        "convention",
        "fact",
        "procedure",
        "outcome",
      ],
      n.kind || pageKinds[page] || "lesson",
    ),
    status = select(
      editor() ? ["proposed", "active"] : ["proposed"],
      n.status === "active" ? "active" : "proposed",
    ),
    evidence = el("textarea", "");
  topic.readOnly = !!n.topic;
  topic.placeholder = "e.g. architecture/cache";
  body.value = n.body || "";
  body.rows = 6;
  body.required = true;
  evidence.rows = 3;
  const extra = { ...n.evidence },
    group = stack(),
    controls = new Map();
  for (const [name, , multi] of structuredFields[n.kind] || []) {
    const value = extra[name];
    controls.set(name, multi ? value?.join("\n") : value);
    delete extra[name];
  }
  function showFields() {
    group.replaceChildren();
    const fields = structuredFields[kind.value] || [];
    group.hidden = !fields.length;
    for (const [name, label, multi] of fields) {
      const control = multi ? el("textarea", "") : input();
      control.value = controls.get(name) || "";
      if (multi) control.placeholder = "One item per line";
      control.oninput = () => controls.set(name, control.value);
      group.append(field(label, control));
    }
  }
  kind.onchange = showFields;
  showFields();
  evidence.value = JSON.stringify(extra, null, 2);
  const expiry = input(n.expires || "");
  expiry.required = false;
  dialog(
    n.archived ? "Restore note" : n.topic ? "Edit note" : "New note",
    form(
      "Save note",
      async () => {
        const data = JSON.parse(evidence.value);
        if (!data || typeof data !== "object" || Array.isArray(data))
          throw Error("Evidence must be a JSON object.");
        for (const [name, , multi] of structuredFields[kind.value] || []) {
          const value = controls.get(name) || "";
          data[name] = multi
            ? value
                .split("\n")
                .map((v) => v.trim())
                .filter(Boolean)
            : value;
        }
        await api("memory_commit", {
          project,
          topic: topic.value,
          body: body.value,
          source: src.value,
          kind: kind.value,
          status: status.value,
          evidence: data,
          expires: expiry.value || null,
          expected_revision: n.revision || 0,
        });
        modal.close();
        await navigate(pageKinds[page] === kind.value ? page : 0, topic.value);
      },
      field("Topic", topic),
      row(field("Kind", kind), field("Status", status)),
      field("Note", body),
      field("Source", src),
      group,
      el(
        "details",
        "",
        el("summary", "", "Evidence and expiry"),
        field("Additional evidence · JSON object", evidence),
        field("Expiry · optional ISO date and time with zone", expiry),
      ),
    ),
  );
}
function quality(main, issues) {
  const review = box(
    "panel stack",
    heading("Needs review"),
    small(
      "Stale notes plus up to 25 review items, including proposals and flags.",
    ),
  );
  const duplicates = box(
    "panel stack",
    heading("Possible duplicates"),
    small("Up to 25 groups with matching note text."),
  );
  const open = (t) => button(t, () => navigate(0, t));
  for (const n of issues.review)
    review.append(
      row(
        open(n.topic),
        small(
          [
            n.status || "active",
            n.expires && new Date(n.expires) <= new Date() ? "expired" : null,
            n.flags ? n.flags + " flagged" : null,
          ]
            .filter(Boolean)
            .join(" · "),
        ),
      ),
    );
  for (const group of issues.duplicates)
    duplicates.append(row(...group.map(open)), el("hr", ""));
  for (const topic of issues.stale || [])
    if (!issues.review.some((n) => n.topic === topic))
      review.append(row(open(topic), small("stale")));
  if (!issues.review.length && !issues.stale?.length)
    review.append("No notes flagged.");
  if (!issues.duplicates.length) duplicates.append("No matches.");
  main.append(box("grid", review, duplicates));
}
function projects(main, title) {
  if (admin())
    title.append(
      button(
        "＋  New project",
        () => {
          const name = input();
          dialog(
            "Create project",
            form(
              "Create",
              async () => {
                const result = await api("create_project", {
                  project: name.value,
                });
                modal.close();
                user = await api("memory_projects");
                project = result.project;
                await navigate(0);
              },
              field("Project identifier", name),
            ),
          );
        },
        "primary",
      ),
    );
  const grid = box("grid");
  user.projects.forEach((p) =>
    grid.append(
      button(
        row(p, "→"),
        () => {
          project = p;
          return navigate(0);
        },
        "panel",
      ),
    ),
  );
  main.append(grid);
}
function copyField(label, value) {
  const field = input(value);
  field.readOnly = true;
  field.setAttribute("aria-label", label);
  field.onfocus = () => field.select();
  const copy = button(
    "Copy",
    async () => {
      field.select();
      try {
        await navigator.clipboard.writeText(value);
        copy.textContent = "Copied";
      } catch {
        copy.textContent = "Select & copy";
      }
    },
    "compact",
  );
  return box("connect-field", field, copy);
}
function connect(endpoint, pairing = false) {
  const link = el("a", "source", "Open ChatGPT Plugins ↗");
  link.href = "https://chatgpt.com/plugins";
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  const steps = [
    small("Streamable HTTP · MCP server URL"),
    copyField("MCP server URL", endpoint),
    link,
    para(
      "Use your installed LoomLedger plugin, or choose + → Add custom MCP server. Enter this URL, select OAuth with dynamic client registration and leave the client credentials blank.",
    ),
  ];
  if (!pairing) {
    dialog(
      "Connect ChatGPT",
      ...steps,
      para(
        "For a pairing code, sign in with an operator key and open Devices → Pair ChatGPT. With an external identity provider, follow its sign-in prompt.",
      ),
      small("For Codex CLI, run this inside your checkout."),
      copyField("Codex command", "loomledger setup --url " + endpoint),
    );
    return;
  }
  if (!user.projects.length) {
    dialog(
      "Create a project first",
      para("Create a project to limit what ChatGPT can read."),
      button("Projects", () => {
        modal.close();
        return navigate(4);
      }),
    );
    return;
  }
  const name = input("chatgpt"),
    role = select(["reader", "contributor", "editor"]);
  const scope = select(user.projects, project);
  role.setAttribute("aria-label", "Role");
  scope.multiple = true;
  scope.required = true;
  const action = form(
    "Generate pairing code",
    async () => {
      const projects = Array.from(scope.selectedOptions, (o) => o.value);
      const result = await api("pair_device", {
        name: name.value,
        role: role.value,
        projects,
      });
      dialog(
        "One-time pairing code",
        small(role.value + " · " + projects.join(", ")),
        copyField("One-time pairing code", result.code),
        para(
          "Expires in five minutes. Enter this code only on the LoomLedger sign-in page for a connection you started. Never send it in chat.",
        ),
        para(
          "After connecting, start a new chat, select @LoomLedger and ask it to call memory_projects.",
        ),
        small(
          "Access lasts up to 30 days. Refresh Devices to see or revoke the connection.",
        ),
      );
    },
    field("Device name", name),
    field("Role", role),
    small(
      "Readers can search. Contributors can also propose notes and give feedback. Editors can change active notes.",
    ),
    field("Projects · select one or more", scope),
  );
  dialog("Pair ChatGPT", ...steps, action);
}
async function devices(main, title) {
  if (user.pairing_url)
    title.append(
      button("Pair ChatGPT", () => connect(user.pairing_url, true), "primary"),
    );
  title.append(
    button(
      "＋  Issue key",
      () => {
        const name = input(),
          role = select(["reader", "contributor", "editor"]),
          scope = select(user.projects, project);
        scope.multiple = true;
        scope.required = true;
        dialog(
          "Issue device key",
          form(
            "Issue",
            async () => {
              const { token } = await api("issue_device", {
                name: name.value,
                role: role.value,
                projects: Array.from(scope.selectedOptions, (o) => o.value),
              });
              dialog(
                "Device key",
                para(
                  "Copy this key now. Closing this window removes it from view.",
                ),
                el("code", "", token),
              );
              await devicesList();
            },
            field("Name", name),
            field("Role", role),
            field("Projects · select one or more", scope),
          ),
        );
      },
      "primary",
    ),
  );
  const list = stack();
  main.append(list);
  async function devicesList() {
    const { devices } = await api("devices");
    list.replaceChildren(
      ...devices.map((d) =>
        box(
          "panel",
          row(
            stack(
              heading(d.name),
              small(
                [
                  d.type,
                  d.role,
                  (d.projects || []).join(", ") || "All projects",
                  d.expires ? "Expires " + date(d.expires * 1000) : "No expiry",
                ].join(" · "),
              ),
              small(d.id.slice(0, 12)),
            ),
            button("Revoke", () =>
              dialog(
                "Revoke access?",
                para(d.name + " · " + d.type + " · " + d.id.slice(0, 12)),
                para("This may end your own access."),
                button(
                  "Revoke",
                  async () => {
                    await api("revoke_device", { id: d.id, type: d.type });
                    modal.close();
                    await devicesList();
                  },
                  "primary",
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
  await devicesList();
}
function backups(main) {
  main.append(
    stack(
      box(
        "panel stack",
        heading("Database snapshot"),
        para(
          "Includes all projects and retained revisions. Store the downloaded database securely.",
        ),
        button(
          "Download SQLite backup",
          async () => {
            const url = URL.createObjectURL(await api("backup"));
            const a = el("a", "");
            a.href = url;
            a.download =
              "loomledger-" + new Date().toISOString().slice(0, 10) + ".db";
            a.click();
            setTimeout(() => URL.revokeObjectURL(url), 60000);
          },
          "primary",
        ),
      ),
      box(
        "panel stack",
        heading("Restore on the server"),
        para(
          "Stop the service and preserve the current database and its WAL files. Restore to a fresh location, verify the restored data, then switch the service to it. Keep device credentials separate.",
        ),
        el("code", "", "loomledger --data NEW_DIRECTORY restore BACKUP_FILE"),
      ),
    ),
  );
}
async function usage(main, data) {
  const mib = (b) =>
    (b / 1048576).toLocaleString(undefined, { maximumFractionDigits: 2 }) +
    " MiB";
  const meter = el("progress", "");
  meter.max = data.capacity;
  meter.value = data.bytes;
  meter.setAttribute("aria-label", "Database capacity used");
  const labels = {
    briefs: "Task briefs",
    hits: "Briefs with matches",
    helpful: "Helpful ratings",
    unhelpful: "Unhelpful ratings",
    resumes: "Successful resume queries",
    outdated: "Outdated ratings",
    estimated_tokens_trimmed: "Estimated input tokens trimmed",
  };
  main.append(
    stack(
      box(
        "grid",
        ...Object.entries(data.metrics).map(([k, v]) =>
          box("panel", stat(labels[k] || k, el("h2", "", v))),
        ),
      ),
      small(
        "Token estimates compare briefs with full matching note bodies at four bytes per token. Actual model usage and cost may differ.",
      ),
      box(
        "panel stack",
        heading("Storage"),
        row(
          stat("Project notes", data.total),
          stat(
            "Database · all projects",
            mib(data.bytes) + " / " + mib(data.capacity),
          ),
          meter,
        ),
      ),
    ),
  );
  if (admin()) {
    const { events } = await api("audit");
    const log = box(
      "panel stack",
      heading("Recent activity · all projects"),
      small("Latest 200 recorded events"),
    );
    for (const event of events)
      log.append(
        row(
          event.action,
          small(event.actor + " · " + event.project),
          small(date(event.created)),
        ),
      );
    main.append(el("hr", ""), log);
  }
}
const isDemo = location.pathname === "/demo";
function pretty(t) {
  return t
    .replace(/^note:/, "")
    .replace(/[-_]/g, " ")
    .replace(/^./, (c) => c.toUpperCase());
}
function age(value) {
  const mins = Math.max(
    0,
    Math.floor((Date.now() - Date.parse(value)) / 60000),
  );
  return mins < 1
    ? "now"
    : mins < 60
      ? mins + "m ago"
      : mins < 1440
        ? Math.floor(mins / 60) + "h ago"
        : Math.floor(mins / 1440) + "d ago";
}
const itemIcon = (kind) =>
  icon(
    { decision: 1, handoff: 8, failure: 9, procedure: 6, convention: 3 }[
      kind
    ] ?? 11,
  );
function launch() {
  const demo = el("a", "try", "Explore demo", icon(8));
  demo.href = "/demo";
  const github = el("a", "repo", "GitHub ↗");
  github.href = "https://github.com/cogniloom/loomledger";
  const access = document.querySelector(".login");
  const headline = box(
    "launch",
    el("h1", "", "Memory atlas"),
    para("Shared project memory for coding agents."),
    row(
      demo,
      location.protocol === "https:"
        ? button("Connect ChatGPT", () => connect(location.origin + "/mcp"))
        : null,
    ),
  );
  const layout = box(
    "landing",
    row(brand(), github),
    box("landing-inner", headline, access),
  );
  app.replaceChildren(layout);
}
// One star per recent result. The ordered list exposes the same notes to
// keyboards and small screens. Keep the sky clear of the title and labels.
const orbits = [
  [32, 56],
  [54, 23],
  [73, 48],
  [89, 30],
  [49, 62],
  [65, 17],
  [39, 48],
  [81, 26],
  [57, 35],
  [95, 14],
  [23, 65],
  [71, 29],
  [45, 55],
  [86, 44],
  [35, 12],
  [52, 46],
];
function stars(map, notes, items) {
  const sky = map.querySelector(".sky"),
    preview = box("star-preview");
  sky.replaceChildren(preview);
  preview.hidden = true;
  notes.slice(0, orbits.length).forEach((note, i) => {
    const [x, y] = orbits[i];
    const star = button("", () => items[i].click(), "star");
    star.tabIndex = -1;
    star.style.left = x + "%";
    star.style.top = y + "%";
    star.dataset.topic = note.topic;
    star.setAttribute("aria-label", "Open " + pretty(note.topic));
    star.onpointerenter = () => {
      preview.replaceChildren(
        small(note.kind + " · " + note.status + " · v" + note.revision),
        el("strong", "", pretty(note.topic)),
        el("span", "", note.excerpt),
      );
      preview.hidden = false;
    };
    star.onpointerleave = () => (preview.hidden = true);
    sky.append(star);
  });
}
function atlas(main, title, notes, kindSelect, stateSelect, filter) {
  const counts = new Map();
  for (const n of notes)
    if (n.status !== "archived")
      counts.set(n.kind, (counts.get(n.kind) || 0) + 1);
  const pending = notes.filter((n) => n.status === "proposed").length;
  const live = notes.filter((n) => n.status !== "archived").length;
  const review = button(pending + " pending", () => navigate(2), "link");
  const map = box(
    "atlas",
    box(
      "map-title",
      el("h1", "", "Memory atlas"),
      row(el("span", "", live + " notes"), el("span", "", "·"), review),
    ),
  );
  main.classList.add("with-map");
  title.after(map);
  const queue = document.querySelector("nav [data-view='2']");
  if (pending) queue.append(el("span", "queue", pending));
  const nodes = box("nodes");
  for (const [kind, count] of [...counts]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3)) {
    const chip = button(
      box("flag", kind, small(count + (count === 1 ? " note" : " notes"))),
      () => {
        kindSelect.value = kindSelect.value === kind ? "All types" : kind;
        stateSelect.selectedIndex = 0;
        if (archive) {
          archive = false;
          map.dispatchEvent(new Event("current"));
        }
        filter();
      },
      "node",
    );
    chip.title = "Filter by " + kind;
    chip.dataset.kind = kind;
    nodes.append(chip);
  }
  const toggle = button(
    "Hide labels",
    () => {
      nodes.hidden = !nodes.hidden;
      toggle.textContent = nodes.hidden ? "Show labels" : "Hide labels";
    },
    "map-btn",
  );
  const compact = button(
    "Collapse",
    () => {
      const hide = main.classList.toggle("collapsed");
      compact.textContent = hide ? "Show atlas" : "Collapse";
      compact.setAttribute("aria-expanded", String(!hide));
    },
    "map-btn",
  );
  map.append(box("sky"), nodes, box("map-actions", toggle, compact));
  return map;
}
document.addEventListener("keydown", (event) => {
  if (modal.open || !user) return;
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
    const s = app.querySelector("input[type=search]");
    if (s) {
      event.preventDefault();
      s.select();
    }
  }
  if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName))
    return;
  if (["ArrowDown", "ArrowUp"].includes(event.key)) {
    const here = app.querySelector(".item.selected");
    const next =
      event.key === "ArrowUp"
        ? here?.previousElementSibling
        : here?.nextElementSibling;
    if (next?.classList.contains("item")) {
      event.preventDefault();
      next.click();
      next.focus({ preventScroll: true });
      next.scrollIntoView({ block: "nearest" });
    }
  }
});

window.addEventListener("pagehide", () => {
  key = "";
  user = null;
  app.replaceChildren();
  modal.close();
});
window.addEventListener("pageshow", (e) => {
  if (e.persisted) location.reload();
});
if (isDemo) {
  import("/static/demo.js")
    .then(() => {
      user = window.ledgerDemo.user;
      return run(render);
    })
    .catch(
      () => (alertBox.textContent = "Demo unavailable. Reload to try again."),
    );
} else login();
