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


def _find_step(file_hint, data_dir):
    """Locate the STEP file for a case within data_dir.

    Robust matching, because a loose match can silently test the WRONG file
    (a regression harness testing the wrong file is worse than none):
      1. exact filename match (stem + .step/.stp) wins outright;
      2. otherwise rank every STEP/STP by how many distinctive hint-tokens its
         name contains, and require at least half of them — pick the best;
      3. ties / no strong match -> return None (reported as SKIP, never a guess).
    """
    if not data_dir or not os.path.isdir(data_dir):
        return None
    hint = (file_hint or "").strip()
    if not hint:
        return None
    hint_l = hint.lower()
    stem = os.path.splitext(hint_l)[0]
    tokens = [t for t in stem.replace("/", " ").replace("(", " ").replace("-", " ").split()
              if len(t) > 2]
    candidates = []
    for root, _dirs, files in os.walk(data_dir):
        for fn in files:
            if not fn.lower().endswith((".step", ".stp")):
                continue
            low = fn.lower()
            low_stem = os.path.splitext(low)[0]
            # 1. exact name (any of the hint's extensions)
            if low == hint_l or low_stem == stem:
                return os.path.join(root, fn)
            score = sum(1 for t in tokens if t in low_stem)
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases-data", default=os.environ.get("MAI_CASES_DATA"),
                    help="directory containing the real STEP files")
    args = ap.parse_args()

    case_names = sorted(d for d in os.listdir(CASES_DIR)
                        if os.path.isdir(os.path.join(CASES_DIR, d)))
    n_pass = n_skip = 0
    fail_by_sev = {"critical": 0, "major": 0, "minor": 0}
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
            fails = [f"runner error: {e}"]
        if fails:
            print(f"FAIL  [{sev:^8}] {name}")
            for fl in fails:
                print(f"        - {fl}")
            fail_by_sev[sev] = fail_by_sev.get(sev, 0) + 1
        else:
            print(f"PASS  [{sev:^8}] {name}")
            n_pass += 1

    n_fail = sum(fail_by_sev.values())
    print(f"\n{n_pass} passed, {n_fail} failed "
          f"(critical {fail_by_sev['critical']}, major {fail_by_sev['major']}, "
          f"minor {fail_by_sev['minor']}), {n_skip} skipped")
    # Release gate: any critical or major failure blocks; minor warns only.
    blocking = fail_by_sev["critical"] + fail_by_sev["major"]
    if blocking:
        print(f"RELEASE BLOCKED: {blocking} critical/major failure(s)")
        return 1
    if fail_by_sev["minor"]:
        print(f"WARNING: {fail_by_sev['minor']} minor failure(s) — release allowed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
