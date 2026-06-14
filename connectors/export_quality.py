"""Export Quality Signals — "what I can and cannot see in this file, and why".

This is the Review Quality Layer, kept deliberately SEPARATE from Format
Intelligence:

  - Format Intelligence answers "you handed me the WRONG KIND of file"
    (SLDASM / IGS / STL) -> needs_input, swap the file.
  - Export Quality Signals answers "you handed me the RIGHT kind of file, but
    it was EXPORTED in a way that costs me information" -> status stays ok, but
    the report must say what was lost so the user is never misled.

Philosophy: the skill's job here is not to be always right — it is to know, and
SAY, when it cannot judge. Every signal reports three honest things:
    seen      — what the file does contain
    not_seen  — what is missing / unavailable
    cannot_judge — which downstream conclusions are therefore unsafe

All signals are computed from the STEP text already in hand — no geometry kernel,
no invention. A signal that cannot be computed is omitted, never guessed.

Each signal returns a dict or None:
    {"signal": <id>, "severity": "info|warn", "seen": {...}, "not_seen": [...],
     "cannot_judge": [...], "message": "<one-line human summary>"}

Community: emits the signals (the WHAT). Coverage percentages and any
remediation guidance beyond "re-export with structure" are Professional.
"""

# --- thresholds (transparent, tunable; no hidden magic) ---
_FLAT_SOLID_MIN = 5      # solids that outnumber products this much => flattened
_FLAT_PARTS_MAX = 1      # "single product" ceiling for geometry_only_export
_FLAT_BOM_DEPTH = 1      # depth-1 with many parts => structure squashed
_FLAT_BOM_PARTS_MIN = 20
_MISSING_NAMES_FRAC = 0.5  # >=50% unresolved/blank names => names unusable


def geometry_only_export(bom):
    """1 PRODUCT but many discrete solid bodies => assembly tree stripped on export.

    The single most dangerous case: structure-level counts say "1 part, low
    complexity", while the geometry holds dozens/hundreds of bodies. Correct
    numbers, misleading conclusion. We surface the discrepancy as a signal.
    """
    parts = bom.get("unique_parts", 0)
    solids = bom.get("solid_bodies", 0)
    if parts <= _FLAT_PARTS_MAX and solids >= _FLAT_SOLID_MIN:
        return {
            "signal": "geometry_only_export",
            "severity": "warn",
            "seen": {"products": parts, "solid_bodies": solids},
            "not_seen": ["assembly-usage links (NAUO)", "per-part identity",
                         "sub-assembly hierarchy"],
            "cannot_judge": ["part count", "BOM", "mechanism", "vendor mix",
                             "complexity", "risk"],
            "message": (f"Geometry-only export: {parts} PRODUCT but {solids} solid "
                        f"bodies. Assembly structure was not preserved on export — "
                        f"part/BOM/mechanism analysis cannot run on a flattened solid. "
                        f"Re-export with assembly/product structure enabled."),
        }
    return None


def flat_bom_export(bom):
    """Many parts but depth 1 => hierarchy collapsed (all parts dumped at top).

    Less severe than geometry_only_export (parts ARE individuated), but the
    sub-assembly structure — which drives assembly-sequence and mechanism
    grouping — is gone.
    """
    parts = bom.get("unique_parts", 0)
    depth = bom.get("assembly_depth")
    if depth == _FLAT_BOM_DEPTH and parts >= _FLAT_BOM_PARTS_MIN:
        return {
            "signal": "flat_bom_export",
            "severity": "warn",
            "seen": {"unique_parts": parts, "assembly_depth": depth},
            "not_seen": ["sub-assembly grouping", "assembly hierarchy"],
            "cannot_judge": ["assembly sequence", "mechanism grouping by sub-assembly"],
            "message": (f"Flat BOM: {parts} parts at a single level (depth 1). "
                        f"Sub-assembly structure was not preserved; per-part data "
                        f"is fine but grouping/sequence cannot be inferred."),
        }
    return None


def missing_names(bom):
    """A large fraction of instances have no resolvable name => names unusable.

    When names are missing, vendor/category/mechanism rules (all name-driven)
    are blind regardless of how good the rules are. Say so, rather than
    reporting "0 vendors" as if the assembly genuinely had none.
    """
    total = bom.get("total_instances", 0)
    unresolved = bom.get("unresolved_instances", 0)
    if total and unresolved / total >= _MISSING_NAMES_FRAC:
        frac = round(100 * unresolved / total)
        return {
            "signal": "missing_names",
            "severity": "warn",
            "seen": {"total_instances": total, "unresolved_instances": unresolved},
            "not_seen": [f"{frac}% of part names"],
            "cannot_judge": ["vendor identification", "category classification",
                             "mechanism detection (all name-driven)"],
            "message": (f"{frac}% of instances have no resolvable name. Name-driven "
                        f"analysis (vendor/category/mechanism) is unreliable for this "
                        f"file — a '0 vendors' result reflects missing names, not "
                        f"absence of vendors."),
        }
    return None


def unicode_encoded_names(bom, decoded_any):
    """STEP carried ISO-10303-21 \\X2\\ Unicode names (e.g. Chinese exports).

    Informational, not a problem — we decode them. We note it so the user knows
    the names they see were reconstructed, not raw ASCII.
    """
    if decoded_any:
        return {
            "signal": "unicode_encoded_names",
            "severity": "info",
            "seen": {"unicode_encoded": True},
            "not_seen": [],
            "cannot_judge": [],
            "message": ("Part names were Unicode-encoded in the STEP (\\X2\\ ISO-10303-21) "
                        "and have been decoded. Names shown are reconstructed."),
        }
    return None


# Registry — extensible. v0.7.4 ships geometry_only_export (validated on a real
# 120MB NX flattened export, 1 PRODUCT / 723 solids). The rest are wired but
# conservative; v0.7.5 (Review Quality Signals) adds coverage-percentage signals
# (vendor_coverage_low, category_coverage_low, unknown_part_pct).
def assess(bom, decoded_any=False):
    """Run all export-quality signals; return the list that fired (order = severity)."""
    signals = []
    for fn, args in (
        (geometry_only_export, (bom,)),
        (flat_bom_export, (bom,)),
        (missing_names, (bom,)),
        (unicode_encoded_names, (bom, decoded_any)),
    ):
        try:
            s = fn(*args)
        except Exception:
            s = None
        if s:
            signals.append(s)
    # warns before infos
    signals.sort(key=lambda s: 0 if s["severity"] == "warn" else 1)
    return signals
