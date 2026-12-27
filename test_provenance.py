import copy,hashlib,json,pathlib,subprocess,sys,tempfile,unittest
from cohort_check import compare,observation_fingerprint
from test_cohort_check import cohort
H=lambda s:hashlib.sha256(s.encode()).hexdigest()
def fixture():
    a=cohort("A","a");b=cohort("B","b",(2,4,6,8,10))
    for c in (a,b):
        for row in c["observations"]:
            row["revision_sha256"]=H("revision-"+row["id"])
            row["evidence_sha256"]=H("receipt-"+row["id"])
    manifest={row["id"]:observation_fingerprint(c,row) for c in (a,b) for row in c["observations"]}
    return a,b,manifest
class VersionProofTests(unittest.TestCase):
    def setUp(self):self.a,self.b,self.m=fixture()
    def r(self):return compare(self.a,self.b,provenance=self.m)
    def held(self):
        r=self.r();self.assertEqual(r["status"],"HOLD_PROVENANCE");self.assertNotIn("a",r);self.assertFalse(r["causal_claim_supported"])
    def test_exact_binding(self):
        r=self.r();self.assertEqual(r["status"],"DESCRIPTIVE_ONLY")
        self.assertEqual(r["evidence_binding"],"MATCH")
        self.assertFalse(r["provenance_authenticity_verified"])
        self.assertEqual(r["b"]["median"],6)
    def test_stale_revision(self):
        self.b["observations"][0]["revision_sha256"]=H("new-version")
        self.held()
    def test_changed_native_measurement(self):
        self.b["observations"][0]["value"]=999
        self.held()
    def test_changed_definition_both_cohorts(self):
        self.a["definition"]=self.b["definition"]="different but matched"
        self.held()
    def test_changed_age_both_cohorts(self):
        self.a["age_hours"]=self.b["age_hours"]=48
        self.held()
    def test_changed_evidence(self):
        self.b["observations"][0]["evidence_sha256"]=H("new-receipt")
        self.held()
    def test_duplicate_evidence_even_if_pinned(self):
        r=self.b["observations"][0];r["evidence_sha256"]=self.a["observations"][0]["evidence_sha256"]
        self.m[r["id"]]=observation_fingerprint(self.b,r)
        self.held()
    def test_missing_expected(self):
        del self.m["a0"];self.held()
    def test_extra_expected(self):
        self.m["extraneous"]=H("extra");self.held()
    def test_malformed_digest(self):
        self.b["observations"][0]["revision_sha256"]="bad"
        self.held()
    def test_nonlegacy_fields_require_manifest(self):
        self.assertNotEqual(compare(self.a,self.b)["status"],"DESCRIPTIVE_ONLY")
    def test_legacy_rows_with_manifest_held(self):
        self.a=cohort("A","a");self.b=cohort("B","b");self.held()
    def test_explicit_null_manifest_held(self):
        self.m=None;self.held()
    def cli(self,extra):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"input.json";m=pathlib.Path(d)/"manifest.json"
            p.write_text(json.dumps({"a":self.a,"b":self.b}))
            m.write_text(json.dumps(self.m))
            argv=[sys.executable,str(pathlib.Path(__file__).with_name("cohort_check.py")),str(p)]
            for item in extra:
                argv.append(str(m) if item=="MANIFEST" else hashlib.sha256(m.read_bytes()).hexdigest() if item=="DIGEST" else item)
            return subprocess.run(argv,capture_output=True,text=True)
    def test_cli_manifest_pinned(self):
        r=self.cli(["--provenance","MANIFEST","--provenance-sha256","DIGEST"])
        self.assertEqual(r.returncode,0);self.assertEqual(json.loads(r.stdout)["evidence_binding"],"MATCH")
    def test_cli_wrong_digest(self):
        r=self.cli(["--provenance","MANIFEST","--provenance-sha256","a"*64])
        self.assertEqual(r.returncode,2);self.assertTrue(r.stdout.strip());self.assertEqual(json.loads(r.stdout)["status"],"HOLD_PROVENANCE")
    def test_partial_cli_flags(self):
        r=self.cli(["--provenance","MANIFEST"])
        self.assertEqual(r.returncode,2)
    def test_paired_variant_relabeling(self):
        self.a["variant"]="new-a";self.b["variant"]="new-b";self.held()
    def test_bad_manifest_value(self):
        self.m["a0"]="bad";self.held()
    def test_empty_digest_flag_cannot_fall_back(self):
        self.a=cohort("A","a");self.b=cohort("B","b")
        r=self.cli(["--provenance-sha256",""])
        self.assertEqual(r.returncode,2)
        self.assertEqual(json.loads(r.stdout)["status"],"HOLD_PROVENANCE")
    def test_legacy_default_unchanged(self):
        r=compare(cohort("A","a"),cohort("B","b"))
        self.assertEqual(r["status"],"DESCRIPTIVE_ONLY")
        self.assertNotIn("evidence_binding",r)
if __name__=="__main__":unittest.main()
