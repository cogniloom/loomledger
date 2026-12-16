"""Public synthetic tasks. No agent or network calls."""

import argparse
import json
import math
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from time import perf_counter

from loomledger.retrieval import brief, search
from loomledger.store import Store

# topic, task, note, expected one-line patch
CASES = [
    (
        "invoice",
        "Set the invoice retry count in billing.py.",
        "Invoice delivery allows seven retries.",
        "RETRIES = 7",
    ),
    (
        "shipping",
        "Set the shipping retry count in shipping.py.",
        "Shipping allows two retries.",
        "RETRIES = 2",
    ),
    (
        "dispatch",
        "Choose the queue name for sendDigest.",
        "sendDigest must enqueue on letters.",
        "QUEUE = 'letters'",
    ),
    (
        "locale",
        "Choose the fallback locale for PDF exports.",
        "PDF exports fall back to de-CH.",
        "LOCALE = 'de-CH'",
    ),
    (
        "auth",
        "Set the login timeout in seconds.",
        "Login timeout is 18 seconds.",
        "TIMEOUT = 18",
    ),
    (
        "exports",
        "Set the timeout for CSV exports in seconds.",
        "CSV exports timeout after 90 seconds.",
        "TIMEOUT = 90",
    ),
]
# Deliberate overlaps with unrelated tasks, plus short and generic controls.
NEGATIVES = [
    "What should we do about this?",
    "Can you fix the bug?",
    "Rotate the backup encryption keys after migration",
    "Set the timeout for polling a USB device",
    "Choose the fallback font family for chart labels",
    "Retry uploading pictures to the object store",
    "Generate a delivery report for the warehouse",
    "Report the queue depth in the telemetry panel",
    "Rename the CSV download link on the dashboard",
    "Enable landscape printing of PDF receipts",
    "Resize the image to seven pixels",
    "What is the shipping address for our office?",
]
ARMS = ["no-memory", "AGENTS", "native", "LoomLedger", "combined"]


def run(root, semantic):
    with TemporaryDirectory() as tmp:
        store = Store(Path(tmp) / "db")
        for topic, _, body, _ in CASES:
            store.change("demo", topic, 0, "fixture", body, topic + ".md")
        ranks = []
        off_target = 0
        elapsed = []
        for topic, task, _, patch in CASES:
            start = perf_counter()
            hits = search(store, "demo", task, 3, semantic=semantic)
            elapsed.append((perf_counter() - start) * 1000)
            rank = next((i for i, h in enumerate(hits, 1) if h["topic"] == topic), None)
            ranks.append(rank)
            off_target += len(hits) - int(rank is not None)
            print(json.dumps(dict(task=topic, rank=rank, ms=elapsed[-1])))
            if root:
                for arm in ARMS:
                    path = root / arm / topic
                    path.mkdir(parents=True, exist_ok=False)
                    file = {"invoice": "billing", "shipping": "shipping"}.get(
                        topic, "config"
                    ) + ".py"
                    (path / file).write_text(patch.split("=")[0] + "= None\n")
                    (path / "TASK.txt").write_text(
                        task + " Return only the replacement line for " + file + "."
                    )
                    if arm in ("AGENTS", "combined"):
                        (path / "AGENTS.md").write_text("\n".join(c[2] for c in CASES))
                    if arm in ("LoomLedger", "combined"):
                        (path / "brief.json").write_text(
                            json.dumps(
                                brief(store, "demo", task, semantic=semantic),
                                ensure_ascii=False,
                                separators=(",", ":"),
                            )
                        )
        noise = []
        for i, task in enumerate(NEGATIVES):
            start = perf_counter()
            hits = search(store, "demo", task, 3, semantic=semantic)
            elapsed.append((perf_counter() - start) * 1000)
            noise.append(len(hits))
            print(json.dumps(dict(control=i, hits=len(hits), ms=elapsed[-1])))
        print(
            json.dumps(
                {
                    "positives": len(ranks),
                    "controls": len(noise),
                    "abstention_rate": mean(n == 0 for n in noise),
                    "noise_rate": mean(n > 0 for n in noise),
                    "noise_hits": sum(noise),
                    "off_target_hits_on_positives": off_target,
                    "p95_ms": sorted(elapsed)[math.ceil(len(elapsed) * 0.95) - 1],
                    "recall@3": mean(bool(r) for r in ranks),
                    "top1": mean(r == 1 for r in ranks),
                    "mrr@3": mean(1 / r if r else 0 for r in ranks),
                    "mean_ms": mean(elapsed),
                }
            )
        )


def score(file):
    rows = [json.loads(line) for line in file.read_text().splitlines()]
    expected = {topic: patch for topic, _, _, patch in CASES}
    keys = {(r["arm"], r["task"]) for r in rows}
    if len(keys) != len(rows) or keys != {(a, t) for a in ARMS for t in expected}:
        raise ValueError("Supply exactly one row per arm and task")
    optional = []
    for field in ("stale_memory_used", "repeated_error"):
        if any(field in row for row in rows):
            if not all(type(row.get(field)) is bool for row in rows):
                raise ValueError(
                    f"Supply a boolean {field} for every trial row or omit throughout"
                )
            optional.append(field)
    for arm in ARMS:
        sample = [r for r in rows if r["arm"] == arm]
        metrics = {
            field + "_rate": mean(r[field] for r in sample) for field in optional
        }
        for field in ("input_tokens", "output_tokens", "seconds", "usd", "tool_calls"):
            values = [r[field] for r in sample]
            if any(not math.isfinite(v) or v < 0 for v in values):
                raise ValueError(field)
            metrics[field] = mean(values)
        print(
            json.dumps(
                dict(
                    arm=arm,
                    accuracy=mean(
                        r["answer"].strip() == expected[r["task"]] for r in sample
                    ),
                    **metrics,
                )
            )
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare", type=Path)
    parser.add_argument("--score", type=Path)
    parser.add_argument("--semantic", action="store_true")
    args = parser.parse_args()
    if args.score:
        score(args.score)
    else:
        run(args.prepare, args.semantic)
