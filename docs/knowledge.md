# Structured notes

Existing databases gain metadata, revision metadata and feedback tables on open. Older notes appear as active lessons unless archived. Write using the revision you read, or zero for a new topic. A conflict requires another read and a merge. Changes to lifecycle or evidence increment the same revision as text edits. History and feedback follow the store's revision retention limit.

Use structured capture for a concise lesson, decision, convention, fact, procedure, outcome, failure or handoff. Supply a source and evidence object. Failures require a nonempty `reconsider` string describing what would justify a retry. Successful capture reports `created`, `updated` or `unchanged`. Duplicate bodies in the same project trigger an error. Screening catches some common credential patterns and transcripts. Always remove secrets and raw conversations yourself.

Proposals await review. Approve with an active transition. Normal recall includes active and verified notes until the optional timezone-aware ISO expiry. Expiry filters recall without changing stored revisions. Recapture with fresh evidence and expiry to renew. Mark contested claims disputed, obsolete claims stale, and replaced claims superseded with the topic of a different current note in the same project. Archive to retire a note. Read by topic for review of any state.

Handoffs store a summary, source, branch and commit strings plus lists of tests, pending items and next steps. Resume returns current handoffs newest first, optionally by exact branch. Feedback is one rating per author per revision, with an optional comment. Health lists stored status counts, duplicate topic groups and review candidates including expired notes and notes with negative feedback.

## Local verification

For example, from a trusted checkout on the client run this Python code.

```python
from loomledger.evidence import observe, recheck

checks = ["git:HEAD", "file:README.md", "json:config.json:server.port",
          "yaml:settings.yml:features.0", "symbol:app.py:Service.run"]
evidence = {"assertions": observe(".", checks)}
# Later, use the assertions from the revision under review.
report = recheck(".", evidence["assertions"])
```

Choose only relevant checks. Commit checks change after any commit. File checks hash bytes, JSON and YAML checks hash a selected scalar, and Python checks hash the standard library AST of a named function, class or method. A missing file or selector yields null, which can explicitly assert absence. Inspect assertions before saving. Checks accept up to 32 entries and regular files up to 1 MiB within the checkout. Check names disclose paths and selectors. Avoid sensitive values even when hashed.

Submit the report's observations with a verified transition. The server compares supplied values against all saved assertions. Missing or differing observations mark the revision stale. Matching assertions record the verification time. This records client testimony. The server never executes checks or reads checkout files.

## Example with a scoped CLI key

In a trusted checkout, choose the exact files and selectors to check.

```sh
loomledger observe file:README.md
```

For a new decision use a stable topic and a source that someone else can inspect. Replace these examples with real evidence.

```sh
echo '{"project":"demo","topic":"imports/retries","kind":"decision","body":"Retry timeouts only. Invalid records need correction.","source":"import.py@abc1234","expected_revision":0,"status":"proposed"}' | loomledger call memory_commit
loomledger read demo imports/retries
```

To attach checks, include the object printed by observe as the value of the evidence field when proposing a note. Review it before submission. After approval, an editor can run `loomledger check demo imports/retries --allow file:README.md`. Add `--publish` to record the result. A mismatch exits with code 2.
