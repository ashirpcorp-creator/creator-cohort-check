"""Reject nonzero JSON numbers that would silently become floating zero."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from cohort_check import compare, observation_fingerprint
from test_cohort_check import cohort
from test_provenance import fixture

SCRIPT = Path(__file__).with_name("cohort_check.py")
MARKER = "SYNTHETIC_NUMERIC_TOKEN"

class NumericUnderflowTests(unittest.TestCase):
    def cli(self, a, b, token, *, strict=False, replace="value"):
        proof = None
        if strict:
            proof = {row["id"]: observation_fingerprint(c, row)
                     for c in (a, b) for row in c["observations"]}
        if replace == "value":
            a["observations"][0]["value"] = MARKER
        else:
            a["age_hours"] = b["age_hours"] = MARKER
        raw = json.dumps({"a": a, "b": b}).replace(json.dumps(MARKER), token)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "input.json"
            p.write_text(raw, encoding="utf-8")
            argv = [sys.executable, str(SCRIPT), str(p)]
            if strict:
                m = Path(d) / "proof.json"
                m.write_text(json.dumps(proof), encoding="utf-8")
                argv += ["--provenance", str(m), "--provenance-sha256",
                         hashlib.sha256(m.read_bytes()).hexdigest()]
            run = subprocess.run(argv, capture_output=True, text=True, timeout=5)
        self.assertEqual(run.stderr, "")
        return run.returncode, json.loads(run.stdout)

    def pair(self, value=0.0, strict=False):
        a, b = fixture()[:2] if strict else (cohort("A", "a"), cohort("B", "b"))
        a["unit"] = b["unit"] = "seconds"
        a["observations"][0]["value"] = value
        return a, b

    def assert_hold(self, result):
        code, out = result
        self.assertEqual(code, 2, out)
        self.assertEqual(out["status"], "HOLD_INPUT")
        self.assertFalse(out["causal_claim_supported"])
        self.assertNotIn("a", out)
        self.assertNotIn("evidence_binding", out)

    def test_negative_nonzero_measurement_does_not_become_valid_zero(self):
        self.assert_hold(self.cli(*self.pair(-0.0), "-1e-400"))

    def test_positive_nonzero_measurement_does_not_become_zero(self):
        for token in ("1e-400", "2e-324", "0.001E-400"):
            with self.subTest(token=token):
                self.assert_hold(self.cli(*self.pair(), token))

    def test_underflow_does_not_match_pinned_zero_fingerprint(self):
        for token, zero in (("-1e-400", -0.0), ("1e-400", 0.0)):
            with self.subTest(token=token):
                self.assert_hold(self.cli(*self.pair(zero, strict=True),
                                          token, strict=True))

    def test_negative_nonzero_age_does_not_become_equal_zero(self):
        a, b = self.pair()
        self.assert_hold(self.cli(a, b, "-1e-400", replace="age"))

    def test_exact_zero_and_signed_zero_preserve_existing_results(self):
        for token, zero in (("0.0", 0.0), ("-0.0", -0.0),
                            ("0e-999", 0.0), ("-0.000E-999", -0.0)):
            for strict in (False, True):
                with self.subTest(token=token, strict=strict):
                    a, b = self.pair(zero, strict)
                    code, out = self.cli(a, b, token, strict=strict)
                    self.assertEqual(code, 0, out)
                    self.assertEqual(out["a"]["min"], 0.0)
                    self.assertEqual(out.get("evidence_binding"),
                                     "MATCH" if strict else None)

    def test_smallest_positive_subnormal_remains_distinct_from_zero(self):
        for strict in (False, True):
            with self.subTest(strict=strict):
                a, b = self.pair(5e-324, strict)
                code, out = self.cli(a, b, "5e-324", strict=strict)
                self.assertEqual(code, 0, out)
                self.assertEqual(out["a"]["min"], 5e-324)
                self.assertGreater(out["a"]["min"], 0)
                self.assertEqual(out.get("evidence_binding"),
                                 "MATCH" if strict else None)

    def test_ordinary_numeric_types_and_direct_library_stay_unchanged(self):
        for value, token in ((0.125, "1.25e-1"), (1.5, "1.5"), (2, "2")):
            for strict in (False, True):
                with self.subTest(token=token, strict=strict):
                    a, b = self.pair(value, strict)
                    if strict:
                        proof = {row["id"]: observation_fingerprint(c, row)
                                 for c in (a, b) for row in c["observations"]}
                        expected = compare(a, b, provenance=proof)
                    else:
                        expected = compare(a, b)
                    code, out = self.cli(a, b, token, strict=strict)
                    self.assertEqual(code, 0, out)
                    self.assertEqual(out, expected)


if __name__ == "__main__":
    unittest.main()
