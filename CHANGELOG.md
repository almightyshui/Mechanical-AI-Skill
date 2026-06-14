# Changelog

All notable changes to the Community Edition are documented here.
Format loosely follows [Keep a Changelog](https://keepachangelog.com/).

## [0.8.1] - 2026-06-14

Theme: **Benchmark Freeze** — make the baselines from 0.8.0 immutable by
mechanism, not convention. Honest trend data depends on old baselines still
meaning what they meant the day they were written; the common failure mode is a
test set quietly getting easier or re-scored until metrics climb for the wrong
reason. This release makes that impossible to do by accident.

### Added
- **Frozen baselines** — `--save-baseline` now refuses to overwrite an existing
  file (a new version adds `baseline_vX.Y.Z.json`, never regenerates an old one)
  and stamps each snapshot with `version`, `frozen_at`, and an `integrity` hash
  over its metric values.
- **`--verify-baselines`** — recomputes every baseline's integrity hash and flags
  any hand-edited record as TAMPERED. Intended for CI, so a silently altered
  historical baseline is caught.
- `benchmarks/FROZEN.md` documents the three rules (never overwrite, never
  hand-edit, never re-run history to "correct" old numbers) and why trend
  integrity matters.

### Notes
- A baseline is only as meaningful as the corpus it ran against; the
  authoritative v0.8.x baseline is the one frozen against the full real-file
  corpus on the maintainer's machine. The repo ships a sandbox-subset baseline as
  a format example.
- Next (v0.8.1 line continues into the data work): the Ground Truth Project —
  maintainer-annotated correct answers for the 19 real assemblies, enabling
  Precision / Recall / False-Positive-Rate and real Confidence calibration
  ("the 65 band is actually right X% of the time"). This is the one step that
  requires the maintainer's engineering judgement and the private corpus.

## [0.8.0] - 2026-06-14

Theme: **Real-World Benchmark Release (foundation)** — the project pivots from
feature-driven to data-driven development. The most valuable asset is no longer
the rule library (copyable) but the corpus of real industrial assemblies with
known-correct answers (not copyable). This release lays the infrastructure to
turn that corpus into an objective, regressable capability baseline.

### Added — Capability Metrics (indicators before dashboards)
- `tests/run_cases.py --metrics` aggregates across all run cases and prints the
  objective baseline: PASS/PARTIAL/BLOCKED mix, mechanism recall, vendor recall,
  average classification coverage, average confidence, and false-positive count.
  "How good am I, measured on real files" is now a number, not a feeling — e.g.
  the current corpus shows ~6% average classification coverage, the honest weak
  spot that drives the coverage roadmap.
- **Release Health Score** — failures are severity-weighted (critical −100,
  major −30, minor −10) into a 0-100 score with a band (clean / releasable /
  risky / do not release), so "1 critical" and "4 major" are no longer scored
  the same. Gives a single go/no-go number per run.
- **Baseline snapshot + `--compare`** — `--save-baseline <path>` writes the
  metrics (with version) to `benchmarks/`, and `--compare <path>` diffs the
  current run against a saved baseline, e.g. `avg_coverage: 3 ↑ 6 (+3)`,
  `mechanism_recall: 50 ↑ 100`. Every future version's gain is quantified
  against history instead of guessed; a rise in false positives is tagged
  `(REGRESSION)`. Ships with `benchmarks/baseline_v0.8.0.json`.
- **Blocked root-cause analytics** — the metrics now bucket every BLOCKED case by
  cause (geometry-flattened export / hierarchy collapsed / parser / other) and
  report the distribution, so resource investment can be aimed at the real
  bottleneck (currently 100% export-side, confirming format/export work outranks
  parser work).

### Fixed — case-matching reliability (P0 enabler)
- `_find_step` is now separator-insensitive: `vacuum_gripper`, `vacuum gripper`,
  and `vacuum-gripper` all match. Previously a hint with `_` never matched a file
  named with a space, so real cases silently SKIPPed (e.g. vacuum_gripper).
  Combined with the 0.7.9 exact-stem fix, the harness now reliably locates the
  right file across the messy separator conventions of real CAD exports — the
  precondition for fixing the full 19-file corpus into cases.

### Notes
- Fixing the 19 real assemblies into permanent cases is the data-asset work this
  release enables; because the STEP files live outside the repo, that step is
  driven where the files are (run with `--cases-data <corpus> --metrics`).
- Next (data-driven, reviewer-aligned): 0.8.1 Unknown-Parts tiering + coverage
  benchmark + confidence calibration; 0.8.2 dashboard/trends; 0.9.0 Mechanism
  Library V2 (conveyor/scissor-lift/worm-gearbox/gripper — real-file-driven).

## [0.7.9] - 2026-06-14

Theme: **Harness reliability fix** — the first real-machine run of the Case
Regression System caught two defects, both in the *testing infrastructure and
test assumptions*, not the product. A regression harness that silently tests the
wrong file is worse than none, so these took priority over any new capability.

### Fixed
- **`_find_step` matched the wrong file.** The case runner located a STEP by its
  first hint-token ("fixture") and returned the first file in the tree containing
  it — so on a full corpus it could test a *different* fixture than intended
  (observed: toggle_clamp tested a 7-part file instead of the real 20-part STEP).
  Rewritten to: (1) prefer an exact filename/stem match; (2) otherwise rank by
  how many distinctive hint-tokens each candidate contains and require at least
  half, with a clear single winner; (3) return None (→ SKIP) when ambiguous,
  rather than ever guessing. Verified against a multi-folder tree.
- **Corrected a wrong test assumption (belt_conveyor).** The `must_not_contain`
  guard forbade "Chain Drive", but the real BeltConveyor-1 file genuinely
  contains a `CHAIN` part plus chain covers — many industrial belt conveyors have
  a chain in the drive, so the detection was correct, not a false positive. The
  assertion now forbids only genuinely-impossible detections for this assembly
  (Robot Arm, Pneumatic Cylinder). Lesson logged: test assertions encoding domain
  assumptions must be validated against the real file, not intuition.

### Verified (no change needed)
- The skill extracts a consistent 20 parts from the toggle-clamp STEP in every
  environment (identical md5), and correctly detects Gear Train + Timing Belt +
  Chain Drive on the belt conveyor. Both batch "failures" were harness/assertion
  issues; the product behaved correctly.

## [0.7.8] - 2026-06-14

Theme: **Reliability hardening (reviewer-driven)** — extends the Case Regression
System with the two things a reviewer flagged as highest long-term value:
severity tiers and false-positive tracking. For an Engineering-Honesty product,
preventing *wrong* detections ("it's hallucinating") matters more than raising
the detection rate ("it missed one").

### Added — Case Regression v2
- **Severity per case** (`critical` / `major` / `minor`). The runner reports
  failures by tier and gates releases accordingly: any critical/major failure
  blocks (`RELEASE BLOCKED`), minor failures warn only. "3 minor fails" and
  "1 critical fail" are no longer the same event. AGV/F1 flattening = critical
  (misleads the engineer); garble display = minor (cosmetic).
- **False-positive tracking** (`must_not_contain`): a case can assert that
  specific strings must NEVER appear in detected mechanisms/vendors/categories.
  The F1-racer and AGV cases now forbid "Robot Arm"/"Gear Train", so the exact
  hallucination fixed in 0.7.6 can never silently return when the mechanism
  library is later expanded. Verified: re-injecting the bug trips a critical
  FALSE POSITIVE failure and blocks release.

### Added — Unknown Mining 2.0
- `unknown_parts_report.md` (alongside `unknown_parts.csv`): the flat list is now
  triaged into three actionable tiers —
    - **Worth classifying**: model/brand-code shapes a real rule could match
      (e.g. `E2B-…`, `HLQ16X50`, `MVFTN25`) — the high-ROI补库 targets.
    - **Unclassifiable**: pure serial/sequence names (`PART234`, `SUB10`,
      `AP.02`) no rule can match — accepted honestly, not chased.
    - **Suspect encoding**: names the garble guard marked not-decodable.
  Turns raw mining output into a ready-to-action补库 worklist.

### Fixed
- `extract_components` now applies the same decode + garble-sanitize as the BOM
  path, so corrupt source names surface consistently (and land in the report's
  "Suspect encoding" tier) instead of leaking raw mojibake into component lists.

### Deferred (reviewer-aligned)
- Review Stability metric and Known Limitations Library need cross-version
  history → scheduled with the Review Dataset Dashboard (v0.7.9).
- Mechanism Library V2 stays deferred to v0.8.0: the 19-file batch shows >80% of
  real failures are Review-Quality / Coverage / Export, not mechanism blind spots.

## [0.7.7] - 2026-06-14

Theme: **Real-World Reliability Update** — the project crosses from "feature
development" into "reliability engineering." Driven by a 19-file real industrial
test batch (fixtures, gearboxes, conveyors, grippers, scissor lift, hydraulic
press, etc.), the headline addition is not a new capability but a *regression
safety net*: every file that ever exposed a bug or anchors a capability is now a
permanent, executable test.

### Added — Case Regression System (the new P0)
- `cases/<name>/expected.json` — ground-truth invariants for each anchor file,
  and `tests/run_cases.py`, a zero-dependency (stdlib-only) runner that executes
  `review_summary` on the matching STEP and checks the assertions. Real files
  stay outside the repo; point the runner at them with `--cases-data` (or
  `MAI_CASES_DATA`). Files it can't locate are SKIPPED, not failed, so the suite
  runs in CI without the private corpus and stays strict wherever files exist.
- Initial cases lock in every fix from 0.7.4–0.7.6 so they can never silently
  regress:
    - `agv_flattened` — geometry-only export stays BLOCKED, emits no mechanism/
      vendor/category (verified the suite FAILS if this fix is reverted).
    - `f1_racer` — flattened single part stays BLOCKED, never reports a mechanism.
    - `belt_conveyor` — Belt/Timing-Belt detected, vendors matched, coverage >0.
    - `nmrv040_worm` — unresolved-name file is PARTIAL (missing_names), NOT a
      false geometry-only BLOCK.
    - `toggle_clamp` — clean parse, no subassembly node leaks into the BOM.
    - `vacuum_gripper` — PARTIAL, garbled name sanitized, SMC+OMRON detected.

### Added — Coverage expansion (evidence-based, from the real batch)
- Vendors: **SMC** (`MDBB`/`MDB`/`HLQ`/`CDQ`/`MXH`), **OMRON** (`E2B-`/`E2E-`/
  `E3Z-`), **MISUMI** (`CBM`/`CBSS`/`SWY`/`SFJ`), **LM / Linear Bearing**
  (`LBFM`/`LM..UU`/`SBR`/`LMK`). Every pattern was validated against a real
  part-name occurrence in the test files before being added — no speculative
  families. Generic codes that would over-match (e.g. bare `MB32`) were
  deliberately left out.

### Fixed
- **Garble guard**: some source CAD tools write malformed (internally
  inconsistent multi-byte) name strings that no decoder can recover. Instead of
  showing mojibake like `M09701-05-015-A_??è?[°′?ó...`, the readable
  drawing-number head is kept and the unreadable tail is marked
  `<name not decodable>`. Verified not to touch valid CJK names. This is the
  honest behavior — say the name couldn't be read, don't display garbage.

### Investigation notes (no code change)
- Two suspected bugs from the batch did NOT reproduce on the real files and were
  retracted: subassembly nodes do **not** leak into the BOM (clean 20-part parse
  on the toggle clamp), and NMRV040 is correctly PARTIAL, not a BLOCKED
  misjudgement. The no-space STEP syntax (`#N=PRODUCT_DEFINITION(...)`) parses
  correctly. The Case Regression System now makes such claims checkable rather
  than asserted.

## [0.7.6] - 2026-06-14

Theme: **Review Trustworthiness** — a numeric, dimension-by-dimension answer to
"how much of this file could the skill actually see?", plus the data-mining
side-product that turns every run into classification-roadmap input. Also fixes
a P0 honesty bug surfaced by the 19-file real test batch.

### Fixed (P0)
- **BLOCKED consistency**: a geometry-only / flattened export was correctly
  marked `Mechanism/Vendor Detection: FAIL` at the top, yet still printed
  `Primary: Robot Arm`, vendors, categories, and design findings below — pulled
  from unresolved-name noise (a 3D-printed F1 car was reported as a "Robot Arm").
  A BLOCKED file now emits **no** mechanism, vendor, category, or design-finding
  content; the body can no longer contradict the verdict. This is the core
  "didn't see it ⇒ don't report it" principle, enforced end to end.

### Added
- **Review Confidence (0-100)** — a transparent four-dimension weighted score in
  the Analysis Quality section, Structure-weighted because the product is a
  STEP-text understanding engine:
    Structure 40% · Category 25% · Mechanism 20% · Vendor 15%.
  Each dimension's coverage and contribution is shown, so "Medium (60)" comes
  with *why* — e.g. structure 100%/+40 but category 17%/+4. Bands: High ≥80,
  Medium ≥50, Low ≥25, Very Low <25. Validated: belt conveyor → Medium (60),
  flattened NX → Very Low (0), a well-named robot cell → High range. The score
  tells an engineer "data incomplete," never "machine simple."
- **Unknown Parts CSV** (`unknown_parts.csv`, written next to the report): every
  part name that matched no category and no custom series, frequency-first, with
  the source file. Run across many assemblies, the top rows *are* the next rules
  to add — a fully data-driven classification roadmap instead of guesswork.
  UTF-8 BOM so Excel opens CJK / Korean / Turkish names correctly. Skipped for
  BLOCKED files (no usable names). `unknown_parts_count` added to the summary.

### Notes
- Confidence dimensions are computed from data already in the report (NAUO
  presence, classification coverage, top mechanism confidence, vendor match
  fraction) — no new inference, nothing invented.

## [0.7.5] - 2026-06-14

Theme: **Analysis Quality Review** — the skill now states, up front, whether a
file can be reviewed at all, and refuses to print conclusions it cannot stand
behind. This closes the contradiction field-testing exposed (a blocked file that
warned "cannot judge complexity/risk" while still printing "Complexity: Low /
Risk: 100"). The product is now as much a STEP-quality reviewer as a mechanical
reviewer — because export quality is where real users hit the wall first.

### Added
- **Assessment Status (PASS / PARTIAL / BLOCKED)** and a new **Analysis Quality**
  section placed *before* the Executive Summary, with a per-check breakdown
  (Assembly Structure / Part Identity / BOM Generation / Mechanism Detection /
  Vendor Detection → PASS|PARTIAL|FAIL). An engineer sees "is this even
  reviewable?" before reading any number.
  - PASS — structure and names usable; conclusions sound.
  - PARTIAL — analysable, but a quality signal scopes some conclusions.
  - BLOCKED — a structural signal removes the basis for review entirely.
- **Not Assessable gating**: when a file is BLOCKED (e.g. geometry-only export),
  Complexity and Risk now render `Status: Not Assessable` + reason, instead of a
  misleading Low / 100 that contradicts the banner. Manufacturing-mix is dropped
  rather than shown on a flattened solid.
- **`unknown_part_ratio` signal** (Review Quality Signals): when classification
  coverage is low, the report says so explicitly — e.g. "Classification coverage
  17%: 36 of 212 instances classified, 176 not." This stops "100% commercial"
  (computed over the classified subset) from reading as a whole-assembly claim.
  Validated on the real belt conveyor (36/212 classified).
- **Review Quality Finding**: a new finding class alongside the design findings,
  reporting low coverage as fact / evidence / impact — no recommendation (stays
  within the Community boundary).
- Manufacturing-mix line now carries an inline scope note ("based on N of M
  classified instances; K unclassified") so the percentage is never read as
  whole-assembly even out of context.

### Notes
- BLOCKED files suppress redundant coverage/missing-name signals (everything is
  already unjudgeable) to keep the banner clean.
- These three checks — geometry_only_export (0.7.4), unknown_part_ratio (0.7.5),
  and mechanism confidence (already present) — form the Geometry / Classification
  / Detection quality gates targeted before 0.8.0 (DFA Signals).

## [0.7.4] - 2026-06-14

Theme: **Export Quality & Conveyor Coverage** — not "Mechanism Library V2."
Field testing shifted the priority: the dominant real-world failure is export
hygiene (wrong-format or lossy exports), and the skill's real moat is knowing
*when it cannot judge*, not adding more mechanism names.

### Added
- **Export Quality Signals** (`connectors/export_quality.py`) — a new Review
  Quality Layer, kept separate from Format Intelligence. Format Intelligence
  answers "wrong kind of file" (swap it); Export Quality answers "right file,
  but exported in a way that costs information" (status stays `ok`, but the
  report says what was lost). Every signal reports three honest things: what was
  **seen**, what was **not seen**, and which conclusions **cannot be judged**.
  - `geometry_only_export` (shipped, validated on a real 120 MB NX export:
    1 PRODUCT / 723 `MANIFOLD_SOLID_BREP` / 0 NAUO). Catches assemblies flattened
    to a single dumb-solid on export, which previously reported a misleading
    "1 part / Low complexity / no risk." Now surfaced as a ⚠️ warning above the
    summary, with the part/BOM/mechanism conclusions explicitly marked unsafe.
  - `flat_bom_export`, `missing_names`, `unicode_encoded_names` wired in
    (conservative thresholds). Coverage-percentage signals land in 0.7.5.
- **Belt Conveyor detection** (`mechanism_detect`) — recognized by COMBINATION
  (`belt` + `tensioner`, or `belt` + `pulley`), never a lone keyword, to avoid
  over-triggering on frames/guards (输送机支架, 皮带防护罩). Same discipline as
  Robot Arm requiring axis1/axis2 rather than the word "robot."
- **Vendors** (`data/vendors.json`): SEW-EURODRIVE (`R\d+DRN\d+`), SICK
  (`WSE2S-…`, robust to Chinese-glued model numbers), ASAHI/UC bearing units
  (`UCT\d{3}` etc.). High-frequency industrial-automation parts; pattern-driven,
  no inference.
- **Categories** (`data/categories.json`): objective single-part types only —
  `Belt`, `Pulley`, plus bilingual tokens for Bearings/Motors/Sensors/Gears and
  lead-screw (丝杆) under Linear Motion. Deliberately no abstract "Material
  Handling"/"Conveyor Components" buckets (those are inference, not Community).
- Bilingual (CJK) tokens across mechanism roles and category rules, so Chinese
  CAD exports classify as well as English ones.

### Fixed
- ASCII arrows: `detect_format` export-guidance strings used Unicode `→`, which
  rendered as mojibake on Windows cp936 consoles. Replaced with `->`.

### Notes
- Validated end-to-end on a real structured belt conveyor (61 parts / 212
  instances): mechanism, 3 vendors, and objective categories all detected;
  geometry guard correctly stays silent (real structure present).

## [0.7.3] - 2026-06-13

### Added
- **Format Intelligence** (`detect_format`): non-STEP inputs are now recognized
  and explained instead of failing blindly. SolidWorks (`.sldasm`/`.sldprt`),
  IGES (`.igs`), Parasolid (`.x_t`/`.x_b`), ACIS (`.sat`), Inventor / CATIA / Creo
  native, JT, 3DXML, and mesh (`.stl`/`.obj`) files return the **format name,
  "not directly analyzable," and the exact step to export STEP**. SolidWorks
  assemblies also report how many parts they reference, so the user sees the model
  isn't empty — just in the wrong format. This addresses the largest real-world
  adoption gap surfaced in field testing (users often have SLDASM/IGS, not STEP),
  without parsing proprietary formats — the skill stays pure-Python and
  cross-platform; STEP remains the one supported input.

## [0.7.2] - 2026-06-13

### Fixed
- **CJK part names from STEP string escapes**: SolidWorks exports of Chinese
  models encode names as ISO 10303-21 escapes (`\X2\<UTF-16BE hex>\X0\`,
  `\X4\…`, `\X\<hex>`). These were shown raw — a whole class of assemblies came
  out as garbage like `\X2\653e7f29\X0\`, which also broke category/custom
  matching. Names are now decoded (e.g. → "放缩螺丝", "垫片", "电机"), so the BOM is
  readable and classification works on real names. Validated on two real Chinese
  assemblies from field testing.

### Improved
- **Category coverage on real assemblies**: added GB national-standard fasteners
  (`GB__T70…`), CJK fastener words (螺丝/螺栓/螺钉/螺母/垫圈/垫片), aluminium
  extrusion / frame profiles (`20x20-400mm`, 2020/4040), and an Electronics
  category (PCB / capacitor / resistor / LED / SMD / 电池 / 编码器 / 驱动器). On a
  field test assembly this lifted classified instances from ~2 to ~320.

## [0.7.1] - 2026-06-13

### Docs
- **Case study asset**: `examples/robot_welding_cell/review.md` captures the real
  39 MB welding-cell review verbatim (142 parts, 78% custom, 6 vendors, complexity
  High, 4 findings) — the reference example for README, GitHub, and write-ups.
  `examples/README_CASE_STUDIES.md` explains the case-study layout and how to add
  one.
- **README rewritten around the real output**: the Example section now shows the
  actual welding-cell review (executive summary → complexity → manufacturing mix →
  mechanisms → vendors → categories → risk → findings) instead of a synthetic
  gearbox with simulation numbers, matching the product's honest, no-FEA position.
- **`TEST_MATRIX.md`**: regression matrix across assembly types, input formats, and
  degradation paths, with a per-release log — so a rule change that helps one
  assembly can't silently break another.
- Removed two outdated/synthetic case-study docs that implied simulation the
  Community Edition doesn't do.

## [0.7.0] - 2026-06-13

### Added
- **Findings Engine (rule-driven, what/why only)**: a new `findings` capability
  and `data/risk_rules.json` turn the risk roll-up into explicit, transparent
  findings — each with a **fact, evidence, impact, and severity**, plus the points
  it deducts from a 100 baseline. Rules live in JSON (threshold + signal +
  severity), so they're explainable and community-extensible. The Executive Review
  now includes a **Findings** section (e.g. "High part variety — 142 unique parts
  across 357 instances — Medium"; "High custom-part ratio — 78% — Medium").
- **Clean Community/Professional boundary**: findings state the fact and its
  impact (Community, the *what/why*); the **recommendation** — what to change — is
  a Professional capability and is shown as `(Professional)` in the free report.
  This is the monetization seam for the rest of the roadmap (DFA/DFM reviews,
  cost/procurement/maintenance agents): Community explains, Professional advises.

## [0.6.1] - 2026-06-13

### Added
- **Review Summary V2 — engineer-facing intelligence**: the Executive Review now
  derives, from the already-computed figures (no new data, nothing invented):
  - **Complexity** — High / Medium / Low with transparent drivers (instance count,
    unique-part variety, assembly depth, number of mechanism subsystems).
  - **Manufacturing mix** — custom (in-house drawing-number series) vs commercial /
    classified, as instance counts and percentages (e.g. 89% custom / 11%
    commercial), the kind of ratio a manager reads at a glance.
  - **Vendor concentration** — how many vendors are identified and how many parts
    they cover, with the top names.
  These render as their own sections in `review_summary.md`, turning the report
  from "what's in the file" into "what kind of machine this is."

## [0.6.0] - 2026-06-13

### Added
- **Vendor & category libraries externalized to JSON** (`data/vendors.json`,
  `data/categories.json`): detection rules are no longer hard-coded — anyone can
  add a brand, model series, or category by editing JSON and opening a PR, no code
  change needed. Falls back to built-in defaults if the files are missing. Vendor
  patterns now match model series, not just brand words (e.g. FANUC via `M-16iB` /
  `RJ3iB`, Lincoln/welding via `TIG375`), so brands embedded in part names are
  caught.
- **Custom-part clustering**: parts that match no known category but share a
  drawing-number series (e.g. `301065_P024`, `301065_P025`) are now grouped as
  "Custom Machined (301065)" instead of going unclassified. Real industrial
  assemblies are mostly in-house parts; on the validating robot cell this lifts
  category coverage from ~13% of instances to ~98%, honestly labelled (clustered
  by drawing-number series, not invented function).

## [0.5.6] - 2026-06-13

### Fixed
- **Executive Review report rendering**: the Markdown report had four display
  bugs surfaced on a real assembly — mechanisms showed `?` (wrong field; now reads
  `mechanism`), vendors printed raw Python dicts (now `Vendor (N parts)`), the risk
  score showed `None` (wrong field; now reads `overall_score`), and the score
  direction was ambiguous (now labelled "higher = lower risk; 100 = no flags",
  with deductions shown as `−points`).

### Improved
- **Category classification on real part names**: rules now recognize common
  abbreviations and brand/model conventions (e.g. `Prox`→Sensors, `Bimba`→Pneumatic,
  `Nook`/`BSJ`/`THK`→Linear Motion, `M-16iB`/`FANUC`/`axisN`→Robot, `SCHUNK`/`PSH`→
  Grippers, `TIG`/`weld`→Welding), so a real assembly classifies instead of
  returning "no categories." Vendor and category libraries will be externalized to
  JSON next for easy extension.

## [0.5.5] - 2026-06-13

### Fixed
- **`review_summary` had two entry points; now unified**: `design_review.py`
  still routed `review_summary` to the old metrics-aggregator in `free_fea.py`
  (which demands pre-computed `inputs.metrics`), while `sw_mechanism.py` had the
  new self-orchestrating Executive Review. An agent that picked the former got a
  misleading `needs_input: metrics` even though the real capability runs from the
  STEP alone. `design_review.py` now delegates `review_summary` to the same
  Executive Review, so there is one behaviour regardless of which script is
  invoked. SKILL.md command map now names `sw_mechanism.py` as the script for
  `review_summary`.

## [0.5.4] - 2026-06-13

### Added
- **`review_summary` now writes a report you can find**: it generates
  `review_summary.md` (human-readable: executive summary, mechanisms, vendors,
  categories, risk, name-level BOM table, limits) and `review_summary.json`
  (machine-readable, full BOM) into a **`mech_review/` folder next to the STEP
  file** — a predictable location, not a temp dir the agent picks. Both exact
  paths are returned in `artifacts.summary_md` / `artifacts.summary_json`.

### Docs
- SKILL.md tells the agent to report the exact `artifacts` paths for the review
  and never to invent or guess an output location.

## [0.5.3] - 2026-06-13

### Fixed
- **BOM/structure name resolution on real-world STEP (huge unresolved drop)**:
  the PRODUCT_DEFINITION → FORMATION → PRODUCT name chain failed on common CAD
  exports because the referenced `#id` is not the last argument (e.g.
  `PRODUCT_DEFINITION_FORMATION_WITH_SPECIFIED_SOURCE('任何','',#product,.NOT_KNOWN.)`
  and `PRODUCT_DEFINITION('未知','',#formation,#context)`). The old regexes
  required the ref to sit right before the closing paren, so every part resolved
  to "unresolved" — a BOM that counted parts but couldn't name them. The chain
  now takes the first `#ref` in the parameter list per the STEP entity layout,
  resolving real (incl. CJK) part names. On the validating fixture, unresolved
  instances drop from all-of-them to zero. Improves BOM, vendor, category, and
  mechanism detection (all depend on resolved PRODUCT names).

## [0.5.2] - 2026-06-13

### Changed
- **`review_summary` is now an Executive Review, not an aggregator**: instead of
  requiring the caller to pre-run every check and hand in `metrics`, it now reads
  the STEP/zip/folder itself once and orchestrates the free checks — assembly
  scale (unique parts, instances, subassemblies, depth), detected mechanisms,
  vendors, categories, a name-level BOM (top rows inline, full list to
  `artifacts.full_bom`), and a transparent risk score — returning one
  engineer-facing verdict. One command in, a review out. Every figure is
  computed; sub-checks that can't run are omitted, never faked. Design intent /
  load paths / functional reasoning remain Professional.

### Docs
- README updated: executive review, no-SolidWorks name-level BOM, forgiving path
  input (file / odd extension / zip / folder), and the unified status/headline
  layer.

## [0.5.1] - 2026-06-13

### Added
- **Forgiving task input (`normalize_task`)**: agents repeatedly wrote near-miss
  task shapes — `task_type`/`command` instead of `capability`,
  `input_file`/`file`/`path` at the top level (or `model.file`) instead of
  `model.path` — which produced `failed` or a misleading `needs_input` and forced
  several retry rounds. `load_task` now maps these aliases onto the canonical
  schema, so all three entry points (understand / diagnostics / mechanism) accept
  the common variants. The canonical schema is unchanged.
- **Self-healing `needs_input`**: when a command can't auto-extract because no
  `model.path` was given, the caveat now includes a copy-pasteable correct task
  example, so an agent can fix it in one step instead of guessing or falling back
  to manual component lists.

## [0.5.0] - 2026-06-13

### Added
- **STEP text-level BOM (no geometry engine needed)**: `generate_bom` and
  `part_count` now produce a real name-level BOM from STEP PRODUCT names and
  NAUO instance counts when neither SolidWorks nor a geometry kernel is present
  — instead of falling straight to `deck_only`. Quantities are real (counted
  from how many times each part is placed via NEXT_ASSEMBLY_USAGE_OCCURRENCE).
  New `step_context.extract_bom()` backs this. The degradation chain is now
  SolidWorks → geometry kernel → STEP-text → macro, so a plain STEP upload
  almost always returns an actual BOM. Honest about limits: results carry
  `source: "STEP-text"`, `geometry: false`, and a caveat that there is no
  volume / mass / material / standard-part classification (those need a geometry
  kernel or the SolidWorks assembly). Unresolved-name instances are counted and
  reported separately, never invented. Large BOMs inline a 20-row preview and
  write the full list to `artifacts.full_bom` to keep agent context small.

## [0.4.2] - 2026-06-13

### Added
- **Unified status layer (`headline` + `tier` on every result)**: each result now
  carries a one-line `headline` that states the outcome unambiguously —
  `[SUCCESS]` / `[PARTIAL]` / `[NEEDS INPUT]` / `[NOT IN COMMUNITY]` / `[FAILED]`
  — so an agent can't misread a successful or gracefully-degraded result as a
  failure. This addresses the observed failure mode where an agent saw
  `deck_only` or a summarized `ok` and reported "0 succeeded / needs SolidWorks",
  then fabricated part names, vendors, and counts.
- **SKILL.md "READ THIS FIRST" block**: explicit rules for reporting each status
  (deck_only is NOT a failure; ok is a real result; never fabricate part
  names/vendors/counts from filenames or preview images), plus a note that the
  model path accepts a STEP file, a non-standard extension, a zip, or an
  unzipped folder.

### Changed
- **`_read` tries multiple encodings** (utf-8-sig → utf-8 → gb18030, then lossy)
  so CJK part names from Chinese CAD exports are read intact instead of dropped,
  strengthening vendor/category matching. Never raises.

## [0.4.1] - 2026-06-13

### Fixed
- **Accept a directory as the model path**: agents and users frequently point
  at the unzipped assembly *folder* (e.g. `.../-7549.snapshot.1/`) rather than
  the exact `.STEP` inside it. Previously that read as a non-STEP and every
  command returned `needs_input`/`deck_only`, looking like "can't read the
  file." `resolve_step_path()` and `is_step()` now treat a directory as a STEP
  source — they pick the best STEP within it (largest = most likely the top
  assembly), the same selection used for zips. Verified: all 7 STEP Auto Context
  commands return `ok` when handed the folder path.

## [0.4.0] - 2026-06-13

### Changed
- **Summary-by-default output (big token savings for agents)**: the
  structure/graph commands (`assembly_tree`, `exploded_view`, `adjacency_graph`)
  used to dump the entire tree / Mermaid / neighbour map inline — on a 400-part
  assembly that was ~18k tokens across the set, most of it the same node list
  drawn three ways. They now return a compact summary by default (counts +
  graph_type + a short preview) and write the full result to a `.full.json`
  sidecar referenced under `artifacts.full_results`. Same 8-command run drops
  from ~18k to ~2.5k tokens (-86%). Pass `"detail":"full"` (in `inputs` or at
  the task root) to get everything inline as before. Summary counts are
  identical to the full result and truncation is labelled (e.g. "401 nodes
  total") — the summary never alters or invents data. Small commands
  (`assembly_stats`, `vendor_summary`, `category_summary`, `mechanism_detect`)
  were already tiny and are unchanged.

## [0.3.4] - 2026-06-13

### Fixed
- **UTF-8 everywhere (Windows CJK paths)**: task files, result files, and all
  generated macros/reports are now read and written as explicit UTF-8. Before,
  bare `open()` used the platform default (GBK on Chinese-locale Windows) and
  raised on any task carrying a CJK path or part name (e.g.
  `机器人自动焊接机.STEP`), which made callers misreport capabilities as
  "missing" or "Pro-only" when in fact the command simply never ran. Result JSON
  now uses `ensure_ascii=False` so CJK names stay readable instead of `\uXXXX`.
- **`adjacency_graph` on real assemblies**: previously returned `needs_input`
  (0 edges) on a large STEP even though the file carried hundreds of assembly
  links, because unresolved PRODUCT_DEFINITION ids were silently dropped. The
  NAUO fallback now keeps a `pd_<id>` placeholder so no edge is lost, and —
  critically — the output is explicitly tagged `graph_type: "hierarchy_fallback"`
  (parent→child "belongs-to", NOT geometric "touches") whenever no geometry
  kernel is present. A true contact graph (`graph_type: "geometric"`) still
  requires SolidWorks or cadquery. The hierarchy graph is never presented as a
  geometric adjacency graph — consistent with the never-fabricate rule.

## [0.3.3] - 2026-06-13

### Fixed
- **Zip assembly packages work directly**: capabilities now accept a `.zip`
  (a common way CAD assemblies are shared, e.g. `part-7549.snapshot.1.zip`)
  without the caller unzipping by hand. A new `resolve_step_path()` layer in
  `step_context` detects a zip (by name or signature), extracts it once
  (cached + path-traversal guarded), and picks the best STEP inside — largest
  STEP wins, since that is almost always the top assembly rather than a single
  part. `is_step()` recognizes such a zip, and the 7 STEP Auto Context commands
  plus BOM (`generate_bom`/`part_count`) and interference/clearance diagnostics
  resolve the zip transparently. Previously every command returned `needs_input`
  on a zip, which read as "can't analyze this assembly." Verified end to end on
  a multi-STEP zip: 7 commands return `ok` with real extracted structure.

## [0.3.2] - 2026-06-13

### Fixed
- **STEP detection by content, not extension**: `is_step()` now sniffs the file
  for ISO-10303 / PRODUCT / NAUO markers instead of trusting only a `.step`/`.stp`
  suffix. CAD tools sometimes export a STEP under a non-standard name (e.g.
  `foo.snapshot.1`); previously every capability returned `needs_input` on such a
  file, which read as "can't open STEP." Now content wins: the 7 STEP Auto Context
  commands (`assembly_tree`, `assembly_stats`, `mechanism_detect`, `vendor_summary`,
  `category_summary`, `adjacency_graph`, `exploded_view`) plus BOM (`generate_bom` /
  `part_count`) and interference/clearance diagnostics all recognize a STEP
  regardless of its file extension. Verified end to end on a `.snapshot.1` file.

## [0.3.1] - 2026-06-12

### Fixed
- **STEP Auto Context**: `assembly_tree`, `assembly_stats`, `mechanism_detect`,
  `vendor_summary`, `category_summary`, `adjacency_graph`, and `exploded_view` now
  extract their inputs (components / nodes / subassemblies / edges) **directly from a
  STEP file** via a new `connectors/step_context.py` layer. Previously they returned
  `needs_input` unless the caller pre-extracted the data by hand. Now a STEP path is
  enough — "upload a STEP -> get a result" actually works end to end.

## [0.3.0] - 2026-06-12

Capability expansion driven by real-assembly testing (a 39 MB robotic welding cell).

### Added
- **STEP geometry fallback** for diagnostics: approximate interference / clearance and
  BOM run directly from a STEP when SolidWorks isn't present (instead of `deck_only`),
  with a scale guard that defers very large assemblies to the SolidWorks macro.
- **Fastener intelligence v2** (`fastener_check`): thread-engagement (n x D by mating
  material) and missing-washer / missing-nut stack screens.
- **Composite mechanism patterns**: motor+coupling+shaft -> rotary drive train;
  guide+carriage+screw -> linear motion module (on top of single-type detection).
- **Adjacency graph** (`adjacency_graph`): geometric "who touches whom", auto-computed
  from a STEP; force-flow / constraint graph remain Professional.
- **Assembly statistics**, **component category summary**, **exploded structure graph**
  (Mermaid), **vendor summary** — structure/statistics outputs for large cells.
- Flagship **case study**: robotic welding cell (real 39 MB STEP).
- **Benchmarks** doc and a **how-it-compares** table.

### Changed
- DFA proactively flags a likely fastener under-count on STEP-derived assemblies.
- Repositioned as the **first AI-native engineering review layer**; Professional framed
  as the **Engineering Intelligence Layer** (why / force-flow / where-it-fails / how-to-make).

### Notes
- Community now exposes 14 free capabilities. The closed `mechanical_ai_core` engine
  skeleton (API contracts only) exists separately; advanced engineering stays Professional.

## [0.2.0] - 2026-06-12

Major capability and positioning update — the skill is now self-sufficient on a STEP
file alone for structure and approximate geometry, with several new review outputs.

### Added
- **STEP geometry fallback** (`connectors/step_geometry.py`): with no SolidWorks,
  BOM / part count, and **approximate** interference / clearance now run directly from
  the STEP solids (boolean intersection / distance), instead of returning `deck_only`.
  Flagged approximate; large assemblies (> 40 solids) fall back to the macro rather
  than running a slow O(n^2) boolean.
- **Mechanism detection** extended: robot arm, linear slide, pneumatic cylinder,
  rotary table (in addition to gear train / belt / chain / lead screw).
- **Vendor summary** — detect component brands from part names (FANUC, SCHUNK, SMC,
  THK, Banner, Nook, Bimba, …).
- **Assembly statistics** — top-level subassemblies with instance counts.
- **Component category summary** — counts by kind (motors, sensors, cylinders, …);
  statistics only, not a procurement list.
- **Exploded structure graph** — Mermaid diagram of the assembly tree.
- **Review summary** dashboard + **assembly tree** text view.
- **Risk score** is now multi-factor with transparent contributors (interference,
  DFM, part/fastener counts, assembly depth, tool clearance, subassemblies, instances,
  mechanisms).
- **Basic DFA** is now free (complexity + tool-clearance); it proactively flags a
  likely fastener under-count on STEP-derived assemblies.

### Changed
- README repositioned as an *engineering review layer* (Why / What-it-is-not /
  Example-first / Community-first), with logo, architecture diagram, and badges.
- Wording tightened for honesty: "assembly structure summary" (not "explanation"),
  "material metadata when available", mechanism detection marked experimental.

### Notes
- Advanced engineering (fatigue, thermal, CFD, multibody, optimization, advanced
  DFM/DFA, automated design review, procurement) remains the closed Professional Edition.

## [0.1.0] - 2026-06-12

First public release of the Community Edition — an AI mechanical-engineering CAD
**review** skill for Claude Code, Codex, and Cursor.

### Added
- **CAD understanding**: BOM generation, part count, standard-part identification,
  assembly explanation (`sw_understand.py`).
- **Assembly diagnostics**: interference / mate / clearance checks via the SolidWorks
  API (`sw_diagnostics.py`).
- **Basic DFM**: deep holes, thin walls, sharp internal corners (`sw_dfm.py` +
  `free_fea.py`).
- **Free-tier analysis**: single-load-case static (stress, deflection, safety factor)
  and first-3-mode modal (frequencies, resonance) via analytical formulas — no
  commercial solver needed (`run_analysis.py`).
- **Simple risk score**: transparent weighted roll-up of the free checks
  (`design_review.py`).
- **Reporting**: render any result to a PDF/HTML report (`report_pdf.py`).
- **Freemium architecture**: a single tier guard (`tier.py`) and a core bridge
  (`core_bridge.py`) — Professional capabilities return `enterprise_required` and
  degrade gracefully until the licensed core is installed.
- **Stable JSON contract** (`sdk/CONTRACT.md`), open connectors (`connectors/`),
  task examples, and an end-to-end `examples/demo.sh`.
- **Packaging**: Claude Code plugin manifest, `install.sh` for Codex/Cursor, CI
  workflow, issue templates, logo, architecture diagram, and a gear-reducer case study.

### Notes
- Advanced engineering (fatigue, thermal, CFD, multibody dynamics, optimization,
  advanced DFM/DFA, automated design review) is the closed Professional Edition.
- Free-tier results use public textbook formulas and are verifiable by hand.

[0.1.0]: https://github.com/almightyshui/Mechanical-AI-Skill/releases/tag/v0.1.0
[0.2.0]: https://github.com/almightyshui/Mechanical-AI-Skill/releases/tag/v0.2.0
[0.3.0]: https://github.com/almightyshui/Mechanical-AI-Skill/releases/tag/v0.3.0
[0.3.1]: https://github.com/almightyshui/Mechanical-AI-Skill/releases/tag/v0.3.1
