import copy
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from cohort_check import compare

def cohort(variant, prefix, values=(1,2,3,4,5)):
    return dict(source="native", platform="example", metric="views",
        definition="displayed view count v1", unit="count", age_hours=72,
        format="short", traffic="organic", audience="same audience segment",
        period="same collection window", variant=variant,
        observations=[dict(id=f"{prefix}{i}", value=v) for i,v in enumerate(values)])

class GateTests(unittest.TestCase):
    def setUp(self):
        self.a=cohort("A","a")
        self.b=cohort("B","b", (2,4,6,8,10))

    def test_matched(self):
        r=compare(self.a,self.b)
        self.assertEqual(r["status"],"DESCRIPTIVE_ONLY")
        self.assertEqual(r["a"]["median"],3)
        self.assertEqual(r["b"]["median"],6)
        self.assertEqual(r["median_difference"],3)
        self.assertFalse(r["causal_claim_supported"])

    def test_source(self):
        self.b["source"]="vendor"
        self.assertEqual(compare(self.a,self.b)["status"],"HOLD_SOURCE")

    def test_cross_platform(self):
        self.b["platform"]="different"
        self.assertEqual(compare(self.a,self.b)["status"],"HOLD_METRIC")

    def test_metric(self):
        self.b["metric"]="reach"
        self.assertEqual(compare(self.a,self.b)["status"],"HOLD_METRIC")

    def test_definition(self):
        self.b["definition"]="changed count definition"
        self.assertEqual(compare(self.a,self.b)["status"],"HOLD_METRIC")

    def test_unit(self):
        self.b["unit"]="seconds"
        self.assertEqual(compare(self.a,self.b)["status"],"HOLD_METRIC")

    def test_age(self):
        self.b["age_hours"]=24
        self.assertEqual(compare(self.a,self.b)["status"],"HOLD_AGE")

    def test_unknown_age(self):
        self.b["age_hours"]=None
        self.assertEqual(compare(self.a,self.b)["status"],"HOLD_AGE")

    def test_cohort_fields(self):
        for key in ("format","traffic","audience","period"):
            with self.subTest(key=key):
                b=copy.deepcopy(self.b)
                b[key]="different"
                self.assertEqual(compare(self.a,b)["status"],"HOLD_COHORT")

    def test_same_variant(self):
        self.b["variant"]="A"
        self.assertEqual(compare(self.a,self.b)["status"],"HOLD_VARIANT")

    def test_insufficient_observations(self):
        self.b["observations"]=self.b["observations"][:1]
        self.assertEqual(compare(self.a,self.b)["status"],"HOLD_SAMPLE")

    def test_duplicate_within_group(self):
        self.b["observations"][1]["id"]="b0"
        self.assertEqual(compare(self.a,self.b)["status"],"HOLD_DUPLICATE")

    def test_overlap_between_groups(self):
        self.b["observations"][1]["id"]="a0"
        self.assertEqual(compare(self.a,self.b)["status"],"HOLD_DUPLICATE")

    def test_unknown_labels(self):
        for key in ("audience","period","definition","metric","variant"):
            with self.subTest(key=key):
                b=copy.deepcopy(self.b)
                b[key]=" unknown "
                self.assertNotEqual(compare(self.a,b)["status"],"DESCRIPTIVE_ONLY")

    def test_invalid_values(self):
        for v in (-1,True,float("nan"),float("inf"),"1",1.5):
            with self.subTest(v=v):
                b=copy.deepcopy(self.b)
                b["observations"][0]["value"]=v
                self.assertEqual(compare(self.a,b)["status"],"HOLD_VALUE")

    def test_ratio_bounds(self):
        for a,b in ((self.a,self.b),(self.b,self.a)):
            a["unit"]=b["unit"]="fraction"
        self.assertEqual(compare(self.a,self.b)["status"],"HOLD_VALUE")

    def test_zero_baseline(self):
        r=compare(cohort("A","a",(0,0,0,0,0)),self.b)
        self.assertEqual(r["status"],"DESCRIPTIVE_ONLY")
        self.assertIsNone(r["median_relative_change_percent"])

    def test_negative_effect(self):
        r=compare(self.b,self.a)
        self.assertEqual(r["median_relative_change_percent"],-50)

    def test_malformed(self):
        self.assertEqual(compare(None,self.b)["status"],"HOLD_INPUT")
        del self.b["metric"]
        self.assertEqual(compare(self.a,self.b)["status"],"HOLD_INPUT")

    def test_invalid_minimum(self):
        self.assertEqual(compare(self.a,self.b,min_sample=0)["status"],"HOLD_INPUT")

    def test_unknown_traffic_even_if_matching(self):
        self.a["traffic"]=self.b["traffic"]="unknown"
        self.assertEqual(compare(self.a,self.b)["status"],"HOLD_COHORT")

    def test_cli(self):
        with tempfile.TemporaryDirectory() as t:
            p=pathlib.Path(t)/"data.json"
            p.write_text(json.dumps(dict(a=self.a,b=self.b)))
            script=pathlib.Path(__file__).resolve().with_name("cohort_check.py")
            command=[sys.executable,str(script),str(p)]
            r=subprocess.run(command,capture_output=True,text=True)
            self.assertEqual(r.returncode,0)
            self.assertEqual(json.loads(r.stdout)["status"],"DESCRIPTIVE_ONLY")
            self.b["age_hours"]=24
            p.write_text(json.dumps(dict(a=self.a,b=self.b)))
            r=subprocess.run(command,capture_output=True,text=True)
            self.assertEqual(r.returncode,2)
            self.assertEqual(json.loads(r.stdout)["status"],"HOLD_AGE")
            p.write_text("{invalid")
            r=subprocess.run(command,capture_output=True,text=True)
            self.assertEqual(r.returncode,2)

if __name__=="__main__":
    unittest.main()
