// The demo owns only the samples in this closure. It never uses the transport.
(() => {
  "use strict";
  const user = {
    name: "Demo",
    projects: ["Atlas", "Beacon"],
    readonly: false,
    role: "editor",
  };
  const projects = new Map(user.projects.map((name) => [name, new Map()]));
  const feedback = new Map();
  const started = Date.now();
  function seed(
    topic,
    hours,
    kind,
    body,
    source,
    status = "active",
    evidence = {},
    author = "m.kim",
    project = "Atlas",
  ) {
    const notes = projects.get(project);
    const revisions = notes.get(topic) || [];
    revisions.unshift({
      project,
      topic,
      kind,
      body,
      source,
      status,
      evidence,
      author,
      updated: new Date(started - hours * 3600000).toISOString(),
      revision: revisions.length + 1,
      archived: status === "archived",
      expires: null,
      verified_at: null,
    });
    notes.set(topic, revisions);
  }
  seed(
    "import-retry-policy",
    72,
    "procedure",
    "Retry a timed-out import up to three times. Double the wait after each attempt.",
    "atlas/ingest@7f1668a",
  );
  seed(
    "import-retry-policy",
    24,
    "procedure",
    "Allow five attempts for transient import errors. Add jitter to the backoff so workers do not retry in lockstep.",
    "atlas/ingest@1cda233",
    "active",
    {},
    "r.chen",
  );
  seed(
    "import-retry-policy",
    2,
    "procedure",
    "Retry timeouts and temporary service errors up to five times with exponential backoff and jitter. Stop immediately on invalid records. Log the batch ID, attempt number and final outcome for each import.",
    "atlas/ingest@b7e4c9d",
    "proposed",
    {},
    "r.chen",
  );
  seed(
    "vector-index-hnsw-vs-ivf",
    5,
    "decision",
    "Keep HNSW for interactive queries. On the Atlas validation set it met the recall target without a training step. Revisit IVF when the graph exceeds the worker memory budget.",
    "benchmarks/index-comparison.md",
  );
  seed(
    "model-handoff-v3-to-v4",
    8,
    "handoff",
    "The v4 encoder runs alongside v3 on the staging workers. Check the vocabulary checksum before switching readers. Keep the v3 index available for rollback.",
    "atlas/encoder@a30c7ed",
    "active",
    {
      branch: "encoder/v4",
      commit: "a30c7ed",
      tests: ["Encoder parity", "Cold start on staging"],
      pending: ["Replay multilingual queries"],
      next_steps: ["Compare recall by language", "Switch one reader to v4"],
    },
    "s.park",
  );
  seed(
    "dataset-deduplication-approach",
    12,
    "decision",
    "Hash normalized text within each dataset. Keep every source reference on the retained row so a later correction can be traced to its original file.",
    "design/deduplication.md",
    "proposed",
    {},
    "j.rivera",
  );
  seed(
    "gpu-scheduling-defaults",
    24,
    "convention",
    "Reserve one worker for online queries. Run embedding backfills in the batch pool and pause them when the queue age exceeds ten minutes.",
    "deploy/pools.yaml",
  );
  seed(
    "eval-suite-recall-at-k",
    30,
    "procedure",
    "Run the frozen query set against a fresh index. Report recall at 5 and 20 separately for each language, including the number of unjudged results.",
    "evaluation/README.md",
    "active",
    {},
    "s.park",
  );
  seed(
    "embedding-timeouts",
    48,
    "failure",
    "Sending a full partition in one request exceeded the worker deadline. Smaller batches let imports resume after an interruption.",
    "incidents/embedding-timeouts.md",
    "archived",
    { reconsider: "Replay after the streaming encoder ships." },
  );
  seed(
    "context-window-sizing",
    55,
    "fact",
    "The staging summarizer accepts 32k tokens. Leave space for the task instructions, citations and response when packing source excerpts.",
    "config/summarizer.toml",
    "stale",
  );
  seed(
    "parallel-index-rebuild",
    68,
    "failure",
    "Rebuilding every shard at once starved foreground reads. Limiting the rebuild to one shard per host kept interactive latency stable.",
    "incidents/rebuild.md",
    "active",
    {
      reconsider:
        "Try parallel rebuilds after isolating batch I/O from query traffic.",
    },
    "j.rivera",
  );
  seed(
    "snapshot-checklist",
    80,
    "procedure",
    "Verify the manifest checksum before restoring a snapshot. Compare the restored document count with the manifest.",
    "ops/recovery.md",
  );
  seed(
    "snapshot-integrity",
    84,
    "lesson",
    "Verify the manifest checksum before restoring a snapshot. Compare the restored document count with the manifest.",
    "docs/snapshots.md",
    "active",
    {},
    "r.chen",
  );
  seed(
    "language-routing",
    94,
    "decision",
    "Use the original query language for retrieval. Translate only when a collection lacks an index for that language.",
    "decisions/014.md",
  );
  seed(
    "ingest-offsets",
    120,
    "convention",
    "Advance the partition cursor only after the document and its source reference are committed together.",
    "ingest/cursor.py",
  );
  seed(
    "batch-size-experiment",
    130,
    "outcome",
    "Batches of 64 reduced queue time in the replay run. Larger batches increased tail latency on long documents.",
    "reports/batch-replay.md",
    "active",
    {},
    "s.park",
  );
  seed(
    "chunk-boundaries",
    156,
    "lesson",
    "Keep table headings with their rows when splitting long documents. Include the heading in the next chunk when a table spans a boundary.",
    "parser/tables.py",
  );
  seed(
    "alert-routing",
    4,
    "decision",
    "Route ingest warnings to the owning team. Page the on-call engineer only when fresh data stops arriving.",
    "beacon/alerts.yaml",
    "active",
    {},
    "r.chen",
    "Beacon",
  );
  seed(
    "latency-baseline",
    28,
    "fact",
    "Measure end-to-end delay from the event timestamp to the first successful read. Exclude synthetic health checks.",
    "beacon/metrics.md",
    "active",
    {},
    "j.rivera",
    "Beacon",
  );

  const ratingKey = (n) => JSON.stringify([n.project, n.topic, n.revision]);
  feedback.set(
    ratingKey(projects.get("Atlas").get("vector-index-hnsw-vs-ivf")[0]),
    "helpful",
  );
  feedback.set(
    ratingKey(projects.get("Atlas").get("context-window-sizing")[0]),
    "outdated",
  );

  function overview(notes, { offset = 0, limit = 500, project }) {
    const metrics = {
      briefs: 0,
      hits: 0,
      resumes: 0,
      estimated_tokens_trimmed: 0,
      helpful: 0,
      unhelpful: 0,
      outdated: 0,
    };
    for (const [key, rating] of feedback)
      if (JSON.parse(key)[0] === project) metrics[rating]++;
    const issues = { stale: [], review: [], duplicates: [], counts: {} };
    const groups = new Map();
    for (const n of notes) {
      issues.counts[n.status] = (issues.counts[n.status] || 0) + 1;
      if (n.archived) continue;
      if (n.status === "stale") issues.stale.push(n.topic);
      const flags = Number(
        ["unhelpful", "outdated"].includes(feedback.get(ratingKey(n))),
      );
      if (flags || ["stale", "proposed", "disputed"].includes(n.status))
        issues.review.push({ ...n, flags });
      const key = n.body.trim().toLowerCase();
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(n.topic);
    }
    issues.duplicates = [...groups.values()].filter((g) => g.length > 1);
    const bytes = new TextEncoder().encode(
      JSON.stringify([...projects.values()].map((p) => [...p.values()])),
    ).length;
    return {
      notes: notes
        .slice(offset, offset + limit)
        .map((n) => ({ ...n, excerpt: n.body.slice(0, 240) })),
      total: notes.length,
      issues,
      metrics,
      bytes,
      capacity: 16 * 1024 * 1024,
    };
  }
  function dispatch(action, args) {
    if (action === "memory_projects") return user;
    const { project, topic, revision, status, expected_revision } = args;
    const store = projects.get(project);
    if (!store) throw Error("Choose a sample project.");
    if (action === "overview" || action === "memory_search") {
      const notes = [...store.values()]
        .map(([n]) =>
          n.expires && Date.parse(n.expires) <= Date.now() && !n.archived
            ? { ...n, status: "stale" }
            : n,
        )
        .sort((a, b) => b.updated.localeCompare(a.updated));
      if (action === "overview") return overview(notes, args);
      const terms = args.query.toLowerCase().trim().split(/\s+/);
      return {
        project,
        notes: notes
          .filter(
            (n) =>
              ["active", "verified"].includes(n.status) &&
              (!args.kind || n.kind === args.kind) &&
              terms.every((t) =>
                [n.topic, n.source, n.body].join(" ").toLowerCase().includes(t),
              ),
          )
          .slice(0, args.limit || 25),
      };
    }
    const revisions = store.get(topic) || [];
    const current = revisions[0];
    if (!current && action !== "memory_commit")
      throw Error("Unknown sample note.");
    if (action === "memory_history") return { history: revisions };
    if (action === "memory_read") {
      const n =
        revision == null
          ? current
          : revisions.find((r) => r.revision === revision);
      if (!n) throw Error("Unknown revision.");
      return n;
    }
    if (expected_revision !== (current?.revision || 0))
      throw Error(
        "Revision conflict. Reopen this note and merge your changes.",
      );
    if (action === "memory_feedback") {
      if (!["helpful", "unhelpful", "outdated"].includes(args.rating))
        throw Error("Choose a rating.");
      feedback.set(ratingKey(current), args.rating);
      return { topic, revision: current.revision, rating: args.rating };
    }
    let next;
    if (action === "memory_commit") {
      const {
        kind = "lesson",
        body,
        source,
        evidence = {},
        expires = null,
      } = args;
      if (
        !/^[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,199}$/.test(topic) ||
        !body.trim() ||
        !source.trim()
      )
        throw Error("Provide a topic identifier, note and source.");
      if (expires && !Number.isFinite(Date.parse(expires)))
        throw Error("Invalid expiry.");
      if (kind === "failure" && !evidence.reconsider?.trim())
        throw Error("Add a reconsideration condition.");
      if (
        kind === "handoff" &&
        (!evidence.branch?.trim() ||
          !evidence.commit?.trim() ||
          !["tests", "pending", "next_steps"].every((k) =>
            Array.isArray(evidence[k]),
          ))
      )
        throw Error("Complete the handoff fields.");
      next = {
        project,
        topic,
        kind,
        body,
        source,
        evidence,
        expires,
        status: status || "proposed",
        archived: false,
        verified_at: null,
      };
    } else if (action === "memory_archive") {
      next = { ...current, status: "archived", archived: true };
    } else if (action === "memory_review") {
      if (
        status === "active" &&
        current.expires &&
        Date.parse(current.expires) <= Date.now()
      )
        throw Error("Renew expired evidence before approval.");
      next = { ...current, status };
    } else throw Error("Unavailable in demo mode.");
    Object.assign(next, {
      author: user.name,
      revision: expected_revision + 1,
      updated: new Date().toISOString(),
    });
    revisions.unshift(next);
    store.set(topic, revisions);
    return next;
  }
  window.ledgerDemo = {
    user: structuredClone(user),
    api: async (action, args = {}) =>
      structuredClone(dispatch(action, structuredClone(args))),
  };
})();
