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

Post identifiers must be unique within and across both groups. Unknown labels, incomparable fields, invalid values, and too few observations cause HOLD. Counts are integers; other values are finite nonnegative numbers bounded by 10^15. The configurable minimum sample defaults to five observations per group, which is a **screening threshold only**, not a statistically adequate sample guarantee. Use `--min-sample 10` to require ten.

## What this is not

- It does not fetch platform data, validate accounts, check source authenticity, or measure real-world performance automatically.
- It does not determine causal lift, statistical significance, audience equivalence, copyright permission, or a recommendation to publish.
- Matching labels are input assertions, not proof that cohorts were actually comparable. Verify native definitions, sampling windows, audience and traffic measures independently.
- The included example is synthetic and demonstrates behavior, not a real creator result.

MIT license. Feedback and reproducible bug reports are welcome.
