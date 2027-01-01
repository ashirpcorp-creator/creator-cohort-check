# Creator Cohort Check

An offline, dependency-free Python tool for screening whether two groups of creator posts are sufficiently comparable for a **descriptive** metric summary. It refuses to compare known mismatches rather than interpreting unlike public view counts as evidence of better content.

## Quick start

Python 3.9+; no installation or credentials required.

```sh
python cohort_check.py example.json
python -m unittest -v
```

Exit status 0 means the supplied cohort descriptions passed the comparison gate; exit status 2 means HOLD. A passing result reports number of observations, mean, median, range, median difference (B minus A), and relative median change versus A when defined. For percentages, the raw difference is in percentage points; the relative change is a separate percentage. A zero baseline yields null for relative change.

## Input

Supply a JSON object with exactly two keys, `a` and `b`. Each cohort has the following required fields. They describe the actual sampling design, not a label to invent after seeing outcomes:

| Field | Meaning |
| --- | --- |
| source | `native` only: observations obtained from the native platform (asserted by the caller) |
| platform | Same platform for both |
| metric, definition | Same metric and measurement definition/version |
| unit | `count` (whole integer), `seconds`, `fraction` (0–1), or `percent` (0–100) |
| age_hours | Same elapsed observation age from publication, nonnegative |
| format | Same post format |
| traffic | Same traffic classification, e.g. organic or paid |
| audience | Same explicitly documented audience grouping |
| period | Same sampling-period definition |
| variant | Distinct variant labels |
| observations | Individual post observations, each with an exact `id` and numeric `value` |

Post identifiers must be unique within and across both groups. Exact unknown placeholders (the empty string, unknown, n/a, na, none, null, unverified, unspecified, and ?, case-insensitively), leading or trailing whitespace, incomparable fields, invalid values, and too few observations cause HOLD. Other strings are treated as supplied assertions, not interpreted for meaning: do not substitute phrases such as "not measured" or "unknown audience" for missing measurements. Record an unknown label as unknown and keep the comparison held until its evidence is verified. Counts are integers; other values are finite nonnegative numbers bounded by 10^15. The CLI rejects nonzero JSON decimal/exponent numbers that would underflow to floating-point zero, rather than fabricating a zero observation or age. Ordinary floating-point rounding still applies; library callers must validate raw numeric inputs before converting them to Python numbers. The configurable minimum sample defaults to five observations per group, which is a **screening threshold only**, not a statistically adequate sample guarantee. Use `--min-sample 10` to require ten.

## Optional pinned observation evidence

For version-sensitive cohorts, use both provenance flags and provide each observation with **four** fields: `id`, `value`, `revision_sha256` (exact independently reviewed media/packaging revision) and `evidence_sha256` (exact independently reviewed per-post metric receipt). Both digests are lowercase 64-digit SHA-256. Each evidence receipt must be unique across the cohorts; if multiple posts share an export, the reviewer can make separate per-post receipt records tied to their specific rows in that export.

An independent supervisor prepares a JSON object mapping each exact post ID to `cohort_check.observation_fingerprint(cohort, row)`, and retains its **exact file byte digest separately**. This fingerprint binds the whole row plus all cohort metadata (except the observations array), not simply the revision digest. Review underlying source/measurement attribution before accepting a fingerprint. Recomputing a fingerprint from an untrusted submission is not independent approval.

The following examples are synthetic and use fictional source hashes:

```sh
python cohort_check.py examples/versioned.json --provenance examples/versioned-proof.json --provenance-sha256 a68da362c64c375a586b344fd1b37fbd9fca1c788c4ce367358e9f269e0bc858
python cohort_check.py examples/stale-version.json --provenance examples/versioned-proof.json --provenance-sha256 a68da362c64c375a586b344fd1b37fbd9fca1c788c4ce367358e9f269e0bc858
```

The first returns descriptive metrics with `evidence_binding: MATCH` and `provenance_authenticity_verified: false`. The second returns HOLD_PROVENANCE because one post revision changed. A changed value, age, definition, variant, any other bound label, missing/extra fingerprint, duplicate receipt, malformed digest or unavailable independent proof fails closed. Partial flags never fall back to legacy mode. Both input and manifest file reads are bounded at 16 MB; strict manifests contain at most 100,000 observations. Legacy two-field rows still work without either provenance option.

The bindings do not authenticate a platform source, confirm actual media bytes, or prove that an audience saw a revision. Real human feedback and AI simulation are not interchangeable; a newly revised cut cannot inherit an old version's metrics merely by relabeling it. Preserve separate source receipts and independently verify exact revision and measurement before producing the trusted manifest. No network or model is called.

## What this is not

- It does not fetch platform data, validate accounts, check source authenticity, or measure real-world performance automatically.
- It does not determine causal lift, statistical significance, audience equivalence, copyright permission, or a recommendation to publish.
- Matching labels are input assertions, not proof that cohorts were actually comparable. Verify native definitions, sampling windows, audience and traffic measures independently.
- The included example is synthetic and demonstrates behavior, not a real creator result.

MIT license. Feedback and reproducible bug reports are welcome.
