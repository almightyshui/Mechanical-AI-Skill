# Benchmark Freeze

A baseline in this folder is an **immutable historical record** of how the skill
scored on the case corpus at one version. The point is honest trend data: a year
from now, `baseline_v0.8.0.json` must still mean what it meant the day it was
written, so improvements can be told apart from a moved goalpost.

## Rules (enforced by `tests/run_cases.py`)

1. **Never overwrite a baseline.** `--save-baseline <path>` refuses if the file
   exists. New versions add a new file (`baseline_v0.8.1.json`, …); they never
   regenerate an old one.
2. **Never hand-edit a baseline.** Each file carries an `integrity` hash over its
   metric values. `--verify-baselines` recomputes and flags any mismatch as
   TAMPERED. Run it in CI.
3. **Never re-run history to "correct" old numbers.** If an old baseline looks
   wrong, that is itself data (the skill scored that way then). Add a note,
   don't rewrite the record.

## Why this matters

Industrial-software teams routinely die here: the test set quietly gets easier or
gets re-scored, metrics climb, and no one can tell real progress from a softened
benchmark. A frozen baseline is the only thing that makes "coverage 6% → 11%"
trustworthy.

## How to add a new baseline

```
python tests/run_cases.py --cases-data <corpus> --save-baseline benchmarks/baseline_vX.Y.Z.json
python tests/run_cases.py --cases-data <corpus> --compare benchmarks/baseline_v0.8.0.json
```

> Note: a baseline is only as meaningful as the corpus it was run against. The
> authoritative v0.8.0 baseline is the one frozen against the full real-file
> corpus on the maintainer's machine; any baseline frozen against a partial set
> (e.g. a CI subset) should be named to make that clear.
