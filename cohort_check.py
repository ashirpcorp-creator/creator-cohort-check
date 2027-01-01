"""Offline, conservative screening of two explicitly described post cohorts."""
import argparse
import hashlib
import re
import json
import math
import statistics
from pathlib import Path

FIELDS = {"source", "platform", "metric", "definition", "unit", "age_hours",
          "format", "traffic", "audience", "period", "variant", "observations"}
UNITS = {"count", "seconds", "fraction", "percent"}
UNKNOWN = {"", "unknown", "n/a", "na", "none", "null", "unverified", "unspecified", "?"}
MAX_VALUE = 1e15
MAX_BYTES = 16_000_000
MAX_PROOFS = 100_000
SHA = re.compile(r'[a-f0-9]{64}\Z')
UNSET = object()
PROOF_ROW = {'id','value','revision_sha256','evidence_sha256'}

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

def digest(value):
    return isinstance(value,str) and SHA.fullmatch(value) is not None

def observation_fingerprint(cohort,row):
    """Bind exact measurement values and all cohort metadata to source/version labels."""
    doc={'cohort':{k:v for k,v in cohort.items() if k!='observations'},'observation':row}
    raw=json.dumps(doc,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')
    return hashlib.sha256(raw).hexdigest()

def compare(a, b, min_sample=5, *, provenance=UNSET):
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
    strict = provenance is not UNSET
    if strict and (not isinstance(provenance,dict) or len(provenance)>MAX_PROOFS
                   or any(not known(k) or not digest(v) for k,v in provenance.items())):
        return hold("HOLD_PROVENANCE","Invalid independent observation manifest.")
    ids, values, evidence = set(), [], set()
    for c in (a, b):
        records = c["observations"]
        if not isinstance(records, list) or len(records) < min_sample:
            return hold("HOLD_SAMPLE", "Not enough individual post observations.")
        group = []
        for row in records:
            if not isinstance(row, dict) or set(row) != (PROOF_ROW if strict else {"id", "value"}):
                return hold("HOLD_PROVENANCE" if strict else "HOLD_INPUT",
                            "Each observation must match the selected mode\u0027s fields.")
            if not known(row["id"]):
                return hold("HOLD_INPUT", "Observation identity must be known.")
            if row["id"] in ids:
                return hold("HOLD_DUPLICATE", "An observation ID occurs more than once.")
            ids.add(row["id"])
            if not valid_value(row["value"], c["unit"]):
                return hold("HOLD_VALUE", "Observation value invalid for the declared unit.")
            if strict:
                if (not digest(row["revision_sha256"]) or not digest(row["evidence_sha256"])
                    or row["evidence_sha256"] in evidence
                    or len(ids)>MAX_PROOFS
                    or provenance.get(row["id"])!=observation_fingerprint(c,row)):
                    return hold("HOLD_PROVENANCE","Observation version/receipt/value binding did not match.")
                evidence.add(row["evidence_sha256"])
            group.append(row["value"])
        values.append(group)
    if strict and set(provenance)!=ids:
        return hold('HOLD_PROVENANCE','Independent observation manifest coverage mismatch.')
    first, second = map(summarize, values)
    delta = second["median"] - first["median"]
    relative = delta / first["median"] * 100 if first["median"] else None
    if relative is not None and not math.isfinite(relative):
        relative = None
    out = {"status": "DESCRIPTIVE_ONLY", "a": first, "b": second,
            "unit": a["unit"], "median_difference": delta,
            "median_relative_change_percent": relative, "causal_claim_supported": False,
            "limitations": "Input metadata and source provenance are asserted, not verified. "
                           "Matching and minimum sample count do not prove statistical significance or causation."}
    if strict:
        out["evidence_binding"]="MATCH"
        out["provenance_authenticity_verified"]=False
    return out

def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key.")
        result[key] = value
    return result

def input_float(text):
    value = float(text)
    # A nonzero mantissa must not silently become an admissible zero
    # measurement or match the fingerprint of an independently pinned zero.
    if value == 0.0 and any(c in "123456789" for c in re.split("[eE]", text, maxsplit=1)[0]):
        raise ValueError("Nonzero JSON number underflows to zero.")
    return value

def bounded(path):
    with path.open('rb') as f: raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError('Input too large')
    return raw

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON file containing a and b")
    parser.add_argument("--min-sample", type=int, default=5)
    parser.add_argument("--provenance",type=Path,help="Independent observation fingerprint manifest")
    parser.add_argument("--provenance-sha256",help="Independently retained manifest byte SHA-256")
    args = parser.parse_args(argv)
    provenance=UNSET
    if (args.provenance is None) != (args.provenance_sha256 is None):
        print(json.dumps(hold("HOLD_PROVENANCE","Both provenance options are required.")))
        return 2
    if args.provenance is not None:
        try:
            raw=bounded(args.provenance)
            if not digest(args.provenance_sha256) or hashlib.sha256(raw).hexdigest()!=args.provenance_sha256:
                raise ValueError("Manifest digest mismatch")
            provenance=json.loads(raw.decode("utf-8"),object_pairs_hook=unique_object)
        except (OSError,ValueError,RecursionError):
            print(json.dumps(hold("HOLD_PROVENANCE","Unable to verify independent manifest bytes.")))
            return 2
    try:
        data = json.loads(bounded(args.input).decode("utf-8"), object_pairs_hook=unique_object,
                          parse_float=input_float)
        if not isinstance(data, dict) or set(data) != {"a", "b"}:
            result = hold("HOLD_INPUT", "Top-level keys must be a and b.")
        else:
            result = compare(data["a"], data["b"], args.min_sample,provenance=provenance)
    except (OSError, ValueError, RecursionError):
        result = hold("HOLD_INPUT", "Unable to read valid input JSON.")
    print(json.dumps(result, allow_nan=False, indent=2))
    return 0 if result["status"] == "DESCRIPTIVE_ONLY" else 2

if __name__ == "__main__":
    raise SystemExit(main())
