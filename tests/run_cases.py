#!/usr/bin/env python3
"""Case Regression runner — the project's ground-truth safety net.

Every file that ever exposed a bug or anchors a capability gets a permanent
case under cases/<name>/expected.json. This runner executes review_summary on
the matching STEP and checks the assertions, so a rule change that fixes one
assembly can never silently break another — and so nobody (human or AI) can
claim a regression without evidence.

Real STEP files are large/private and live outside the repo. Point the runner
at a directory of them with --cases-data, or set MAI_CASES_DATA. Each case dir
may also contain a `model` symlink/file, or the runner matches by `file_hint`
substring against files in --cases-data. Cases whose file can't be located are
reported as SKIPPED (not failures), so the suite still runs in CI without the
private corpus while staying strict wherever the files are present.

Usage:
    python3 tests/run_cases.py --cases-data /path/to/steps
    python3 tests/run_cases.py            # uses MAI_CASES_DATA or skips all

Exit code 0 = all present cases passed; 1 = at least one FAIL.
No third-party deps (no pytest needed).
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CASES_DIR = os.path.join(ROOT, "cases")
SW = os.path.join(ROOT, "scripts", "sw_mechanism.py")


def _norm(s):
    """Lowercase and flatten all common separators so 'vacuum_gripper',
    'vacuum gripper' and 'vacuum-gripper' compare equal."""
    s = s.lower()
    for ch in ("_", "-", ".", "/", "\\", "(", ")", ","):
        s = s.replace(ch, " ")
    return " ".join(s.split())


def _find_step(file_hint, data_dir):
    """Locate the STEP file for a case within data_dir.

    Robust matching, because a loose match can silently test the WRONG file
    (a regression harness testing the wrong file is worse than none):
      1. exact normalized-stem match (separator-insensitive) wins outright;
      2. otherwise rank every STEP/STP by how many distinctive hint-tokens its
         name contains, and require at least half of them — pick the best;
      3. ties / no strong match -> return None (reported as SKIP, never a guess).
    """
    if not data_dir or not os.path.isdir(data_dir):
        return None
    hint = (file_hint or "").strip()
    if not hint:
        return None
    hint_stem = _norm(os.path.splitext(hint)[0])
    tokens = [t for t in hint_stem.split() if len(t) > 2]
    candidates = []
    for root, _dirs, files in os.walk(data_dir):
        for fn in files:
            if not fn.lower().endswith((".step", ".stp")):
                continue
            cand_stem = _norm(os.path.splitext(fn)[0])
            # 1. exact normalized stem (separator-insensitive)
            if cand_stem == hint_stem:
                return os.path.join(root, fn)
            score = sum(1 for t in tokens if t in cand_stem.split())
            candidates.append((score, os.path.join(root, fn)))
    if not candidates or not tokens:
        return None
    candidates.sort(key=lambda c: -c[0])
    best_score, best_path = candidates[0]
    # require a strong match: at least half the distinctive tokens, and a clear
    # winner (no tie at the top) to avoid grabbing a same-family wrong file.
    if best_score < max(1, (len(tokens) + 1) // 2):
        return None
    if len(candidates) > 1 and candidates[1][0] == best_score:
        return None  # ambiguous — refuse rather than test the wrong file
    return best_path


def _run_review(step_path):
    with tempfile.TemporaryDirectory() as td:
        task = os.path.join(td, "task.json")
        out = os.path.join(td, "out.json")
        with open(task, "w", encoding="utf-8") as f:
            json.dump({"capability": "review_summary",
                       "model": {"path": step_path},
                       "workdir": td}, f)
        subprocess.run([sys.executable, SW, "--task", task, "--out", out],
                       capture_output=True, timeout=600)
        with open(out, encoding="utf-8") as f:
            return json.load(f)


def _check(expected, result):
    """Return list of failure strings (empty = pass)."""
    r = result.get("results", {})
    a = r.get("assessment", {}) or {}
    sigs = {s.get("signal") for s in r.get("export_quality", [])}
    fails = []
    A = expected.get("assert", {})

    def has_mechs():
        m = r.get("mechanisms") or {}
        return [d.get("mechanism") for d in m.get("detected", [])]

    if "assessment_status" in A and a.get("status") != A["assessment_status"]:
        fails.append(f"status {a.get('status')} != {A['assessment_status']}")
    for s in A.get("signals_include", []):
        if s not in sigs:
            fails.append(f"missing signal {s} (have {sorted(sigs)})")
    for s in A.get("signals_exclude", []):
        if s in sigs:
            fails.append(f"unexpected signal {s}")
    if A.get("mechanisms_empty") and r.get("mechanisms"):
        fails.append(f"mechanisms present on blocked file: {has_mechs()}")
    if A.get("vendors_empty") and r.get("vendors"):
        fails.append("vendors present when expected empty")
    if A.get("categories_empty") and r.get("categories"):
        fails.append("categories present when expected empty")
    if A.get("findings_empty") and (r.get("findings") or {}).get("findings"):
        fails.append("findings present when expected empty")
    if "confidence_max" in A:
        sc = (a.get("confidence") or {}).get("score", 100)
        if sc > A["confidence_max"]:
            fails.append(f"confidence {sc} > max {A['confidence_max']}")
    if A.get("complexity_not_assessable"):
        if (r.get("complexity") or {}).get("level") != "Not Assessable":
            fails.append("complexity not marked Not Assessable")
    if "mechanisms_include_any" in A:
        got = set(has_mechs())
        if not got & set(A["mechanisms_include_any"]):
            fails.append(f"none of {A['mechanisms_include_any']} detected (got {sorted(got)})")
    if "vendor_count_min" in A:
        vc = (r.get("vendors") or {}).get("vendor_count", 0)
        if vc < A["vendor_count_min"]:
            fails.append(f"vendor_count {vc} < {A['vendor_count_min']}")
    if "coverage_min" in A:
        cov = next((s["seen"].get("coverage_pct") for s in r.get("export_quality", [])
                    if s.get("signal") == "unknown_part_ratio"), 100)
        if cov < A["coverage_min"]:
            fails.append(f"coverage {cov} < {A['coverage_min']}")
    if "structure_dim_min" in A:
        bd = {d["dimension"]: d["coverage_pct"]
              for d in (a.get("confidence") or {}).get("breakdown", [])}
        if bd.get("Structure", 0) < A["structure_dim_min"]:
            fails.append(f"structure dim {bd.get('Structure')} < {A['structure_dim_min']}")
    if "unique_parts_min" in A:
        up = (r.get("assembly") or {}).get("unique_parts", 0)
        if up < A["unique_parts_min"]:
            fails.append(f"unique_parts {up} < {A['unique_parts_min']}")
    if A.get("no_raw_garble"):
        names = [i.get("part", "") for i in r.get("bom_full", [])] or \
                [i.get("part", "") for i in r.get("top_parts", [])]
        for n in names:
            # raw mojibake = many latin-1 mid-range bytes and no honest marker
            junk = sum(1 for ch in n if 0x80 <= ord(ch) <= 0xBF)
            if junk >= 3 and "not decodable" not in n:
                fails.append(f"raw garble leaked: {n!r}")
                break
    if A.get("no_asm_node_in_bom"):
        names = [i.get("part", "") for i in r.get("bom_full", [])] or \
                [i.get("part", "") for i in r.get("top_parts", [])]
        leaked = [n for n in names if n.upper().endswith((".ASM", ".AS")) or n.upper().endswith("_ASM")]
        if leaked:
            fails.append(f"subassembly node(s) in BOM: {leaked[:3]}")
    # False-positive guard: these strings must NOT appear anywhere the skill
    # claims to have detected something (mechanisms, primary, vendors,
    # categories). Wrong detection ("it's hallucinating") is worse than a miss.
    if A.get("must_not_contain"):
        haystack = []
        m = r.get("mechanisms") or {}
        haystack.append(str(m.get("primary") or ""))
        haystack += [d.get("mechanism", "") for d in m.get("detected", [])]
        haystack += [d.get("composite", "") for d in m.get("composites", [])]
        haystack += [v.get("vendor", "") for v in (r.get("vendors") or {}).get("vendors", [])]
        haystack += [c.get("category", "") for c in (r.get("categories") or {}).get("categories", [])]
        hay = " | ".join(haystack)
        for forbidden in A["must_not_contain"]:
            if forbidden in hay:
                fails.append(f"FALSE POSITIVE: '{forbidden}' detected (must not appear)")
    return fails


def _print_metrics(rows):
    """Aggregate capability metrics across all run cases — the objective baseline.

    rows: list of (name, severity, result_dict, fails_list, expected_dict).
    Indicators come before any dashboard: PASS/PARTIAL/BLOCKED mix, mechanism &
    vendor recall (how often we detected the thing the case says should be there),
    average confidence, and false-positive count.
    """
    n = len(rows)
    if not n:
        print("no cases run")
        return
    status_mix = {"PASS": 0, "PARTIAL": 0, "BLOCKED": 0}
    conf_sum = conf_n = 0
    mech_expected = mech_hit = 0
    vendor_expected = vendor_hit = 0
    fp = 0
    cov_sum = cov_n = 0
    blocked_reasons = {}
    for name, sev, res, fails, exp in rows:
        r = res.get("results", {})
        st = (r.get("assessment") or {}).get("status")
        if st in status_mix:
            status_mix[st] += 1
        if st == "BLOCKED":
            # root-cause bucket from the signals present
            sigs = {s.get("signal") for s in r.get("export_quality", [])}
            if "geometry_only_export" in sigs:
                cause = "Export: geometry flattened (structure stripped)"
            elif "flat_bom_export" in sigs:
                cause = "Export: hierarchy collapsed"
            else:
                cause = "Other / parser"
            blocked_reasons[cause] = blocked_reasons.get(cause, 0) + 1
        c = (r.get("assessment") or {}).get("confidence", {})
        if "score" in c:
            conf_sum += c["score"]; conf_n += 1
        A = exp.get("assert", {})
        # mechanism recall: cases that expect a mechanism, did we get one?
        if A.get("mechanisms_include_any") or A.get("must_detect"):
            mech_expected += 1
            got = set()
            m = r.get("mechanisms") or {}
            got |= {d.get("mechanism") for d in m.get("detected", [])}
            want = set(A.get("mechanisms_include_any", []) + A.get("must_detect", []))
            if got & want:
                mech_hit += 1
        # vendor recall
        if A.get("vendor_count_min") or A.get("vendor_contains"):
            vendor_expected += 1
            if (r.get("vendors") or {}).get("vendor_count", 0) > 0:
                vendor_hit += 1
        # coverage
        cov = next((s["seen"].get("coverage_pct") for s in r.get("export_quality", [])
                    if s.get("signal") == "unknown_part_ratio"), None)
        if cov is not None:
            cov_sum += cov; cov_n += 1
        # false positive: a must_not_contain failure
        if any("FALSE POSITIVE" in f for f in fails):
            fp += 1
    print("\n===== Capability Metrics =====")
    print(f"Cases run: {n}")
    print(f"  PASS {status_mix['PASS']}  PARTIAL {status_mix['PARTIAL']}  BLOCKED {status_mix['BLOCKED']}")
    if mech_expected:
        print(f"Mechanism recall: {mech_hit}/{mech_expected} "
              f"({round(100*mech_hit/mech_expected)}%)")
    if vendor_expected:
        print(f"Vendor recall:    {vendor_hit}/{vendor_expected} "
              f"({round(100*vendor_hit/vendor_expected)}%)")
    if cov_n:
        print(f"Avg classification coverage: {round(cov_sum/cov_n)}%")
    if conf_n:
        print(f"Avg confidence: {round(conf_sum/conf_n)}")
    print(f"False positives: {fp}/{n}")
    if blocked_reasons:
        print("Blocked root cause:")
        tot = sum(blocked_reasons.values())
        for cause, c in sorted(blocked_reasons.items(), key=lambda kv: -kv[1]):
            print(f"  {cause}: {c} ({round(100*c/tot)}%)")
    # return a compact metrics dict for baseline snapshot / --compare
    return {
        "cases": n,
        "pass": status_mix["PASS"], "partial": status_mix["PARTIAL"],
        "blocked": status_mix["BLOCKED"],
        "mechanism_recall": round(100*mech_hit/mech_expected) if mech_expected else None,
        "vendor_recall": round(100*vendor_hit/vendor_expected) if vendor_expected else None,
        "avg_coverage": round(cov_sum/cov_n) if cov_n else None,
        "avg_confidence": round(conf_sum/conf_n) if conf_n else None,
        "false_positive": fp,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases-data", default=os.environ.get("MAI_CASES_DATA"),
                    help="directory containing the real STEP files")
    ap.add_argument("--metrics", action="store_true",
                    help="print aggregate capability metrics after the run")
    ap.add_argument("--save-baseline", metavar="PATH",
                    help="write the metrics snapshot to PATH (JSON)")
    ap.add_argument("--compare", metavar="PATH",
                    help="compare metrics against a saved baseline JSON")
    ap.add_argument("--verify-baselines", action="store_true",
                    help="check the integrity hash of every frozen baseline and exit")
    args = ap.parse_args()

    if args.verify_baselines:
        import hashlib as _h
        bdir = os.path.join(ROOT, "benchmarks")
        if not os.path.isdir(bdir):
            print("no benchmarks/ dir")
            return 0
        bad = 0
        for fn in sorted(os.listdir(bdir)):
            if not fn.endswith(".json"):
                continue
            with open(os.path.join(bdir, fn), encoding="utf-8") as f:
                snap = json.load(f)
            stored = snap.get("integrity")
            if not stored:
                print(f"  {fn}: no integrity hash (legacy)")
                continue
            payload = json.dumps({k: snap[k] for k in sorted(snap)
                                  if k != "integrity"}, sort_keys=True)
            calc = _h.sha256(payload.encode()).hexdigest()[:16]
            if calc == stored:
                print(f"  {fn}: OK ({stored})")
            else:
                print(f"  {fn}: TAMPERED — stored {stored}, computed {calc}")
                bad += 1
        print(f"\n{bad} tampered baseline(s)")
        return 1 if bad else 0

    case_names = sorted(d for d in os.listdir(CASES_DIR)
                        if os.path.isdir(os.path.join(CASES_DIR, d)))
    n_pass = n_skip = 0
    n_xfail = n_xpass = 0
    fail_by_sev = {"critical": 0, "major": 0, "minor": 0}
    xpass_cases = []    # known_issue cases that unexpectedly PASSed -> human review
    bad_known_ref = []  # known_issue pointing at a missing finding -> invalid
    metric_rows = []
    for name in case_names:
        spec_path = os.path.join(CASES_DIR, name, "expected.json")
        if not os.path.exists(spec_path):
            continue
        with open(spec_path, encoding="utf-8") as f:
            spec = json.load(f)
        sev = spec.get("severity", "major")
        # locate the file: explicit `model` file in the case dir, else hint match
        step = None
        local = os.path.join(CASES_DIR, name, "model.step")
        if os.path.exists(local):
            step = local
        else:
            step = _find_step(spec.get("file_hint"), args.cases_data)
        if not step or not os.path.exists(step):
            print(f"SKIP  {name}  (no STEP found; set --cases-data)")
            n_skip += 1
            continue
        try:
            result = _run_review(step)
            fails = _check(spec, result)
        except Exception as e:
            result, fails = {}, [f"runner error: {e}"]
        metric_rows.append((name, sev, result, fails, spec))

        # known_issue: a SINGLE finding id marking a CONFIRMED, DOCUMENTED defect
        # with its own fix plan -- NOT "we don't want to fix this". To stop xfail
        # becoming a free pass, the referenced findings/<id>.md MUST exist, else
        # the annotation is rejected and the case is a normal FAIL.
        known = spec.get("known_issue")
        known_ok = bool(known) and os.path.exists(
            os.path.join(ROOT, "findings", str(known) + ".md"))
        if known and not known_ok:
            bad_known_ref.append((name, known))

        if fails:
            if known_ok:
                print(f"XFAIL [{sev:^8}] {name}  (known: {known})")
                for fl in fails:
                    print(f"        - {fl}")
                n_xfail += 1
            else:
                tag = (f"  !! known_issue '{known}' -> findings/{known}.md missing;"
                       f" annotation rejected, counted as FAIL") if known else ""
                print(f"FAIL  [{sev:^8}] {name}{tag}")
                for fl in fails:
                    print(f"        - {fl}")
                fail_by_sev[sev] = fail_by_sev.get(sev, 0) + 1
        else:
            if known_ok:
                print(f"XPASS [{sev:^8}] {name}  (known: {known}) "
                      f"-- known issue no longer reproduces; review & clear")
                xpass_cases.append((name, known))
                n_xpass += 1
            else:
                print(f"PASS  [{sev:^8}] {name}")
                n_pass += 1

    metrics = None
    if args.metrics or args.save_baseline or args.compare:
        metrics = _print_metrics(metric_rows)

    if args.save_baseline and metrics:
        # Benchmark Freeze: a baseline is an immutable historical record. Refuse
        # to overwrite an existing one — new versions add baseline_vX.Y.Z.json,
        # they never regenerate an old one. Re-baselining silently is how trend
        # data dies (metrics "improve" because the test set got easier, and no
        # one can tell real gains from a moved goalpost).
        if os.path.exists(args.save_baseline):
            print(f"\nREFUSED: baseline {args.save_baseline} already exists.")
            print("Baselines are frozen — never overwrite. Save a new versioned "
                  "file (e.g. baseline_vX.Y.Z.json) instead.")
            return 2
        snap = dict(metrics)
        import datetime as _dt
        snap["frozen_at"] = _dt.datetime.now().isoformat(timespec="seconds")
        try:
            import json as _j
            with open(os.path.join(ROOT, ".claude-plugin", "plugin.json")) as f:
                snap["version"] = _j.load(f).get("version")
        except Exception:
            pass
        # integrity hash over the metric values, so accidental hand-edits are
        # detectable later (a frozen record that changed is a red flag).
        import hashlib as _h
        payload = json.dumps({k: snap[k] for k in sorted(snap)
                              if k not in ("integrity",)}, sort_keys=True)
        snap["integrity"] = _h.sha256(payload.encode()).hexdigest()[:16]
        with open(args.save_baseline, "w", encoding="utf-8") as f:
            json.dump(snap, f, indent=2)
        print(f"\nbaseline frozen -> {args.save_baseline} "
              f"(integrity {snap['integrity']})")

    if args.compare and metrics:
        try:
            with open(args.compare, encoding="utf-8") as f:
                base = json.load(f)
            print(f"\n===== vs baseline {base.get('version','?')} =====")
            for k in ("avg_coverage", "mechanism_recall", "vendor_recall",
                      "avg_confidence", "pass", "false_positive"):
                old, new = base.get(k), metrics.get(k)
                if old is None or new is None:
                    continue
                delta = new - old
                arrow = "→" if delta == 0 else ("↑" if delta > 0 else "↓")
                # for false_positive, up is bad
                tag = ""
                if k == "false_positive" and delta > 0:
                    tag = "  (REGRESSION)"
                print(f"  {k}: {old} {arrow} {new} ({'+' if delta>=0 else ''}{delta}){tag}")
        except Exception as e:
            print(f"compare failed: {e}")

    n_fail = sum(fail_by_sev.values())
    # Release Health Score: severity-weighted, so "1 critical" and "4 major" are
    # not the same event. Start at 100, deduct per failure by severity.
    _W = {"critical": 100, "major": 30, "minor": 10}
    health = 100 - sum(_W[s] * c for s, c in fail_by_sev.items())
    health = max(0, health)
    band = ("clean" if health == 100 else "releasable" if health >= 90
            else "risky" if health >= 60 else "do not release")
    parts = [f"{n_pass} passed", f"{n_fail} failed "
             f"(critical {fail_by_sev['critical']}, major {fail_by_sev['major']}, "
             f"minor {fail_by_sev['minor']})"]
    if n_xfail:
        parts.append(f"{n_xfail} xfail")
    if n_xpass:
        parts.append(f"{n_xpass} xpass")
    parts.append(f"{n_skip} skipped")
    print("\n" + ", ".join(parts))
    print(f"Release Health Score: {health}/100 ({band})")
    if n_xfail:
        print(f"  ({n_xfail} known issue(s) tracked as XFAIL "
              f"-- see findings/, not counted against health)")
    if bad_known_ref:
        print("\nINVALID known_issue annotation(s) -- finding file missing:")
        for nm, kid in bad_known_ref:
            print(f"  {nm}: known_issue '{kid}' -> findings/{kid}.md not found")
    if xpass_cases:
        print("\nXPASS -- known issue(s) no longer reproduce; confirm & clear:")
        for nm, kid in xpass_cases:
            print(f"  {nm}: known_issue '{kid}' expected to fail but PASSED")
    # Release gate: any critical or major failure blocks; minor warns only.
    blocking = fail_by_sev["critical"] + fail_by_sev["major"]
    if blocking:
        print(f"RELEASE BLOCKED: {blocking} critical/major failure(s)")
        return 1
    if bad_known_ref:
        print(f"RELEASE BLOCKED: {len(bad_known_ref)} invalid known_issue reference(s)")
        return 1
    if xpass_cases:
        print(f"REVIEW REQUIRED: {len(xpass_cases)} XPASS -- known issue may be resolved")
        return 1
    if fail_by_sev["minor"]:
        print(f"WARNING: {fail_by_sev['minor']} minor failure(s) — release allowed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
