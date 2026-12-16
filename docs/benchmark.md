# Measuring retrieval and Codex outcomes

From an editable installation run `python benchmarks/run.py`. This builds a temporary database with six synthetic policies, prints each expected topic's rank and wall time, then reports hit rate at one and three, truncated mean reciprocal rank and mean latency. Each query has one relevant note. These small English fixtures exercise overlapping policies and symbols. They cannot establish production quality or coding productivity. Compare repeated runs on the same host and retain raw results.

For optional offline semantic ranking install the semantic extra and point `LOOMLEDGER_MODEL` at a trusted local SentenceTransformer directory. Run with `--semantic`. Record the model revision and separate cold start time. This mode scans eligible notes and caches up to 4096 vectors in SQLite by project, model directory and content digest. Use a distinct immutable directory per model revision. The default uses lexical retrieval only.

## Paired Codex trial

Run `python benchmarks/run.py --prepare /tmp/ledger-trial` with a fresh destination. The harness produces identical starter files and prompts across five arms. Each task asks for one replacement line. Run each directory in isolation outside this checkout, without access to the scorer or other cases. This harness never starts or bills a model.

* For no-memory disable memory and other instruction sources.
* For AGENTS enable the supplied AGENTS.md with native memory off.
* For native seed a fresh native memory profile with exactly the six policy lines in the AGENTS arm before each task. Verify memory availability. Skip the experiment if the client cannot ensure this isolation.
* For LoomLedger disable native memory and append the supplied brief.json as untrusted evidence to TASK.txt in the prompt.
* For combined use all three sources.

Use a new session each time. Hold model, reasoning level, tools, timeout and client version constant. Randomize run order, record the seed and repeat complete trials. Record failures as empty answers with actual resource usage. Keep raw measurements in a JSONL file outside the repository with these fields per run.

| Field | Value |
|---|---|
| arm, task | Exact directory names |
| answer | Final replacement line |
| input_tokens, output_tokens, tool_calls | Actual counts including context |
| seconds, usd | Elapsed wall time and measured or explicitly priced cost |

Run `python benchmarks/run.py --score results.jsonl` for each complete trial. It validates pairing and prints exact-match accuracy and per-task averages by arm. Equivalent formatting can fail exact match. Report pricing assumptions, cache treatment, preparation costs and variability separately. Never substitute zero for unavailable measurements. No Codex results are bundled.

## Noise and latency

The public run includes twelve off-topic controls, including prompts with domain vocabulary but a different intent. Each control expects zero hits. Noise rate is the fraction returning any result in the top three. Abstention rate is its complement. Noise hits counts all returned control excerpts, while off-target hits counts extra topics on the six answerable tasks. The latter assumes exactly one relevant topic per task. Mean and nearest-rank p95 latency pool all eighteen searches and exclude database preparation. At this sample size p95 is the slowest request. Report sample size and avoid treating this smoke test as a service-level guarantee.

## Optional human review

For paired trials the scorer also accepts two independent optional JSON boolean fields. Supply a field on every row or omit it throughout. Use a blinded rubric fixed before comparing results. Mark `stale_memory_used` only if the answer demonstrably relied on a superseded fact. Mark `repeated_error` if it repeated a previously documented failure for the same task after correction. The per-arm rates are observed proportions. Neither flag is inferred from exact-match failure. The starter fixtures have no prior failures or stale facts, so leave both fields absent without separate evidence.
