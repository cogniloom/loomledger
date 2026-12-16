"""Scoped retrieval over the live SQLite snapshot. No external model calls."""

import hashlib
import json
import os
import re
from array import array
from collections import Counter
from functools import lru_cache
from pathlib import Path

from .store import clean, identifier

BUDGETS = {"tiny": 200, "normal": 700, "deep": 1500, "full": 4000}
STOP = set(
    "the in of a an to how why is are on for fix with this that and or please our we "
    "as was were into about at from by what when where which who have has do did does "
    "can could should would will must you they it its be been i my me us these those "
    "if then just after before during between now make find add change work keeps bug".split()
)


@lru_cache(maxsize=1)
def _model(directory):
    if not directory or not Path(directory).is_dir():
        raise ValueError(
            "Set LOOMLEDGER_MODEL to a local sentence transformer directory"
        )
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise ValueError("Install the semantic extra first") from exc
    return SentenceTransformer(
        directory, local_files_only=True, trust_remote_code=False
    )


def _similarities(store, project, query, rows):
    directory = os.getenv("LOOMLEDGER_MODEL")
    model = _model(directory)
    documents = {}
    keys = {}
    for row in rows:
        text = row["topic"] + " " + row["body"]
        digest = hashlib.sha256(text.encode()).hexdigest()
        documents[digest] = text
        keys[row["id"]] = digest
    with store.connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS embeddings(
            project TEXT, model TEXT, digest TEXT, vector BLOB,
            UNIQUE(project,model,digest))""")
        vectors = {
            key: array("f", blob)
            for key, blob in db.execute(
                "SELECT digest,vector FROM embeddings WHERE project=? AND model=?",
                (project, directory),
            )
            if key in documents
        }
    missing = documents.keys() - vectors.keys()
    if missing:
        batch = model.encode([documents[k] for k in missing], normalize_embeddings=True)
        vectors.update(
            (key, array("f", vec)) for key, vec in zip(missing, batch, strict=True)
        )
        with store.connect() as db:
            db.executemany(
                "INSERT OR REPLACE INTO embeddings VALUES(?,?,?,?)",
                ((project, directory, key, vectors[key].tobytes()) for key in missing),
            )
            db.execute(
                "DELETE FROM embeddings WHERE rowid IN (SELECT rowid FROM embeddings ORDER BY rowid DESC LIMIT -1 OFFSET 4096)"
            )
    query_vector = model.encode([query], normalize_embeddings=True)[0]
    return {key: float(query_vector @ vectors[digest]) for key, digest in keys.items()}


def _words(text):
    return set(re.findall(r"[^\W_]+", text.casefold())) - STOP


def search(
    store,
    project,
    query,
    limit=5,
    *,
    paths=None,
    kind=None,
    explain=False,
    semantic=False,
):
    """Rank live notes. Semantic mode explicitly scans the selected project."""
    identifier(project)
    if not 1 <= limit <= 25:
        raise ValueError("Limit must be 1-25")
    query = clean(query, 512)
    paths = paths or []
    if not isinstance(paths, list) or len(paths) > 16:
        raise ValueError("Expected up to 16 paths")
    hints = [clean(p, 512).removeprefix("./").casefold() for p in paths]
    terms = _words(query)
    tokens = sorted(terms)
    if not tokens and not hints:
        return []
    match = " OR ".join(f'"{t}"' for t in tokens[:32]) or '""'
    fields = """ FROM notes n
        LEFT JOIN details d ON n.id=d.note WHERE n.project=? AND n.archived=0
        AND coalesce(d.status,'active') IN ('active','verified')
        AND (d.expires IS NULL OR julianday(d.expires)>julianday('now'))
        AND (? IS NULL OR coalesce(d.kind,'lesson')=?)"""
    args = (project, kind, kind)
    with store.connect() as db:
        db.execute("BEGIN")
        sql = "SELECT n.*,coalesce(d.kind,'lesson') AS kind,d.evidence" + fields
        if not (semantic or hints):
            sql += " AND n.id IN (SELECT rowid FROM search WHERE search MATCH ?)"
            args += (match,)
        rows = [dict(r) for r in db.execute(sql, args)]
        # Count matched query terms with the index's Porter stemming, including
        # plurals and verb forms that differ from the literal task wording.
        lexical = Counter()
        coverage = Counter()
        for token in tokens[:32]:
            for key, score in db.execute(
                """SELECT rowid, bm25(search,6,1,3) FROM search WHERE search MATCH ?
                AND rowid IN (SELECT id FROM notes WHERE project=?)""",
                (f'"{token}"', project),
            ):
                lexical[key] += score
                coverage[key] += 1
    similarities = {}
    if semantic and rows:
        similarities = _similarities(store, project, query, rows)
    ranked = []
    symbols = re.findall(r"\w+", query)
    symbols = [s for s in symbols if "_" in s or re.search("[a-z][A-Z]", s)]
    for row in rows:
        key = row["id"]
        similarity = float(similarities.get(key, 0))
        source = row["source"].casefold()
        evidence = (row["evidence"] or "").casefold()
        path = any(p in source or p in evidence for p in hints)
        if key not in lexical and not path and similarity < 0.45:
            continue
        text = " ".join((row["topic"], row["body"], row["source"]))
        parts = {
            "topic": 3 * len(terms & _words(row["topic"])),
            "source": 2 * len(terms & _words(source)),
            "coverage": coverage[key],
            "symbol": 5 * sum(s in text for s in symbols),
            "path": 8 * int(path),
            "semantic": round(6 * max(0, similarity), 4),
        }
        if (
            parts["coverage"] < (3 if len(terms) > 5 else 2)
            and len(terms) > 1
            and not (parts["topic"] or parts["symbol"] or path or similarity >= 0.45)
        ):
            continue
        hit = {
            k: row[k]
            for k in ("topic", "source", "revision", "author", "updated", "kind")
        }
        body = row["body"]
        start = next(
            (
                m.start()
                for m in re.finditer(r"[^\W_]+", body)
                if m[0].casefold() in terms
            ),
            0,
        )
        hit["excerpt"] = body[max(0, start - 80) :][:500]
        if explain:
            hit["explain"] = {k: v for k, v in parts.items() if v}
            hit["explain"]["bm25"] = lexical.get(key)
        ranked.append((-sum(parts.values()), lexical.get(key, 0), row["topic"], hit))
    return [entry[-1] for entry in sorted(ranked)[:limit]]


def _size(obj):
    return len(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode())


def brief(
    store, project, task, shared=None, limit=4, mode="normal", *, scopes=None, **kwargs
):
    if mode not in BUDGETS or not 1 <= limit <= 8:
        raise ValueError("Expected a known mode and limit 1-8")
    budget = BUDGETS[mode]
    result = dict(
        project=project, matches=[], recent=[], shared_project=shared, shared_matches=[]
    )
    if _size(result) > budget:
        raise ValueError("Project identifiers exceed budget")
    primary = search(store, project, task, limit, **kwargs)
    extras = []
    for scope in dict.fromkeys(([shared] if shared else []) + (scopes or [])):
        if scope != project:
            extras.extend(
                dict(hit, project=scope)
                for hit in search(store, scope, task, limit, **kwargs)
            )
    candidates = [(hit, "matches") for hit in primary]
    candidates[1:1] = [(hit, "shared_matches") for hit in extras[:limit]]
    for i, (hit, section) in enumerate(candidates):
        item = {
            k: hit[k]
            for k in ("project", "topic", "revision", "source", "explain")
            if k in hit
        }
        item["excerpt"] = ""
        result[section].append(item)
        room = budget - _size(result)
        if room < 16 and mode == "tiny":
            item.pop("source", None)
            room = budget - _size(result)
        if room < min(16, _size(hit["excerpt"]) - 2):
            result[section].pop()
            continue
        if i + 1 < len(candidates) and room > 240:
            room //= 2
        excerpt = hit["excerpt"][:room]
        while _size(excerpt) - 2 > room:
            excerpt = excerpt[:-1]
        item["excerpt"] = excerpt
    return result
