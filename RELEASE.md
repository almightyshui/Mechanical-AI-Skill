# RELEASE.md — Community Release Process

This repository has two layers that must never be conflated:

- **Internal (Research Workspace)** — the full working tree: RC investigations,
  FINDING documents, truth registry, blind-eval harness, baselines, handoff and
  discipline notes, and all verification scripts. This is where the work happens.
- **Community (Release)** — the public product: README, demo, CI, library code,
  cases, tests, and a basic benchmark. This is what users see.

The relationship is strictly one-directional:

```
Internal (Research Branch)
        ↓ select
   Release Review
        ↓
 Community Release
        ↓
       Tag
```

Internal is a **superset** of Community. A release is an act of *selection and
sanitisation*, never a wholesale copy. The two histories are independent (no
common git ancestor), so releases are done by **content sync**, not git merge or
cherry-pick.

---

## Release pipeline

Every Community release passes through these gates in order. A release is not cut
until all gates pass.

```
Internal Commit
        ↓
  Finding Review        — are the relevant FINDINGs closed / understood?
        ↓
 Benchmark Review       — do code changes hold against the benchmark?
        ↓
 Ground Truth Review    — (REQUIRED whenever any expected.json / truth data /
        ↓                 baseline changes — see below)
 Community Release
        ↓
       Tag
```

### Ground Truth Review (mandatory gate)

Triggered whenever **any** of the following change between the last release and
this one:

- `cases/*/expected.json`
- the truth registry
- any frozen `baseline_*.json`

**Why this gate exists.** A benchmark's ground truth can itself be wrong — a past
parser bug once produced an expected value that a *correct* code fix then
"failed" against. The lesson: when the expected answer changes, you must
independently confirm the *new* expected value is the honest one, not just that
the test now passes. Code review alone cannot catch a contaminated ground truth.

**What the gate requires:**

1. For each changed `expected.json`, confirm the new assertion reflects the
   genuinely correct result (verified against the real model), not an artefact of
   a code change.
2. Confirm code change and ground-truth change are an **atomic pair**: old code +
   new expected, or new code + old expected, must both be expected to *fail*.
   Only new code + new expected may pass. Ship them together or not at all.
3. Strip any internal research provenance from the published `expected.json`
   (RC/FINDING identifiers, internal corpus filenames, staging notes). Keep the
   product-facing description and the assertion only.

---

## What gets synced vs. withheld

### Synced to Community (product surface)

- Library / algorithm code (`connectors/`, `scripts/`, `tests/`, etc.)
- Public cases and their `expected.json` (sanitised — see below)
- Public-facing docs (README, CHANGELOG, demo, CI config)

### Sanitised before sync

Published code and case files must not carry internal research provenance:

- Internal investigation identifiers (RC / FINDING numbers)
- Internal corpus filenames and per-corpus statistics
- Staging / closeout notes, reviewer shorthand

Keep the *technical intent* of a comment (what the code does and why, in neutral
terms); remove the *internal trail* (which investigation produced it).

### Never synced (stays Internal only)

- Discipline / handoff / process documents
- FINDING documents and RC investigation scripts
- Truth registry and blind-evaluation harness/outputs
- Frozen baselines and raw run outputs / audit dumps
- Coverage matrices and corpus-expansion statistics

---

## Pre-release checklist

- [ ] Identify the exact set of files changed since the last Community release.
- [ ] Separate them into: product code · public cases · research assets.
- [ ] Sync only product code + public cases.
- [ ] Run the **Ground Truth Review** gate on every changed `expected.json` /
      truth / baseline.
- [ ] Confirm code + expected changes are atomic (regression passes only with
      both).
- [ ] Sanitise published files (no RC/FINDING/internal-corpus/staging notes).
- [ ] Scan the full release tree for internal terms before tagging.
- [ ] Run the benchmark against the real corpus locally — all cases pass.
- [ ] Tag the release.
