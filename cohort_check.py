"""Offline, conservative screening of two explicitly described post cohorts."""
import argparse
import json
import math
import statistics
from pathlib import Path

FIELDS = {"source", "platform", "metric", "definition", "unit", "age_hours",
          "format", "traffic", "audience", "period", "variant", "observations"}
UNITS = {"count", "seconds", "fraction", "percent"}
UNKNOWN = {"", "unknown", "n/a", "na", "none", "null", "unverified", "unspecified", "?"}
MAX_VALUE = 1e15

def hold(status, reason):
    return {"status": status, "reason": reason, "causal_claim_supported": False}

def known(value):
    return isinstance(value, str) and value == value.strip() and value.casefold() not in UNKNOWN

def number(value):
    return type(value) in (int, float) and 0 <= value <= MAX_VALUE and math.isfinite(value)

def valid_value(value, unit):
    if not number(value):
        return False
    if unit == "count":
        return type(value) is int
    if unit == "fraction":
        return value <= 1
    if unit == "percent":
        return value <= 100
    return True

def summarize(rows):
    return {"n": len(rows), "mean": statistics.mean(rows),
            "median": statistics.median(rows), "min": min(rows), "max": max(rows)}

def compare(a, b, min_sample=5):
    """Compare matched metadata and independent post IDs; never infer causation."""
    if type(min_sample) is not int or min_sample < 1:
        return hold("HOLD_INPUT", "Minimum sample must be a positive integer.")
    if any(not isinstance(c, dict) or set(c) != FIELDS for c in (a, b)):
        return hold("HOLD_INPUT", "Each cohort must contain precisely the documented fields.")
    if any(c["source"] != "native" for c in (a, b)):
        return hold("HOLD_SOURCE", "Both cohorts must be declared native-platform observations.")
    for field in ("platform", "metric", "definition", "unit"):
        if not all(known(c[field]) for c in (a, b)) or a[field] != b[field]:
            return hold("HOLD_METRIC", f"Unknown or mismatched {field}.")
    if a["unit"] not in UNITS:
        return hold("HOLD_METRIC", "Unsupported unit.")
    if not all(number(c["age_hours"]) for c in (a, b)) or a["age_hours"] != b["age_hours"]:
        return hold("HOLD_AGE", "Unknown or mismatched observation age.")
    for field in ("format", "traffic", "audience", "period"):
        if not all(known(c[field]) for c in (a, b)) or a[field] != b[field]:
            return hold("HOLD_COHORT", f"Unknown or mismatched {field}.")
    if not all(known(c["variant"]) for c in (a, b)) or a["variant"] == b["variant"]:
        return hold("HOLD_VARIANT", "Distinct known variants are required.")
    ids, values = set(), []
    for c in (a, b):
        records = c["observations"]
        if not isinstance(records, list) or len(records) < min_sample:
            return hold("HOLD_SAMPLE", "Not enough individual post observations.")
        group = []
        for row in records:
            if not isinstance(row, dict) or set(row) != {"id", "value"}:
                return hold("HOLD_INPUT", "Each observation requires exactly id and value.")
            if not known(row["id"]):
                return hold("HOLD_INPUT", "Observation identity must be known.")
            if row["id"] in ids:
                return hold("HOLD_DUPLICATE", "An observation ID occurs more than once.")
            ids.add(row["id"])
            if not valid_value(row["value"], c["unit"]):
                return hold("HOLD_VALUE", "Observation value invalid for the declared unit.")
            group.append(row["value"])
        values.append(group)
    first, second = map(summarize, values)
    delta = second["median"] - first["median"]
    relative = delta / first["median"] * 100 if first["median"] else None
    if relative is not None and not math.isfinite(relative):
        relative = None
    return {"status": "DESCRIPTIVE_ONLY", "a": first, "b": second,
            "unit": a["unit"], "median_difference": delta,
            "median_relative_change_percent": relative, "causal_claim_supported": False,
            "limitations": "Input metadata and source provenance are asserted, not verified. "
                           "Matching and minimum sample count do not prove statistical significance or causation."}

def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key.")
        result[key] = value
    return result

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON file containing a and b")
    parser.add_argument("--min-sample", type=int, default=5)
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.input.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
        if not isinstance(data, dict) or set(data) != {"a", "b"}:
            result = hold("HOLD_INPUT", "Top-level keys must be a and b.")
        else:
            result = compare(data["a"], data["b"], args.min_sample)
    except (OSError, ValueError, RecursionError):
        result = hold("HOLD_INPUT", "Unable to read valid input JSON.")
    print(json.dumps(result, allow_nan=False, indent=2))
    return 0 if result["status"] == "DESCRIPTIVE_ONLY" else 2

if __name__ == "__main__":
    raise SystemExit(main())
