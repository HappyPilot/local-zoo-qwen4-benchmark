"""Offline aggregation tests. Synthetic rerun rows are never written as live results."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parents[1]
OLD = HERE.parent / "20261208-p0-p2"
sys.path.insert(0, str(HERE))
import analyze_corrections as analysis
import run_changed_cases as runner

spec = importlib.util.spec_from_file_location("frozen_analysis_test_grader", OLD / "eval_v2.py")
frozen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(frozen)
PINS = json.loads((OLD / "profiles.json").read_text())
OLD_CASES = json.loads((OLD / "cases-v2.json").read_text())
OLD_RECORDS = analysis.read_jsonl(OLD / "case_records.jsonl")
CASES = json.loads((HERE / "changed-cases.json").read_text())
SKIPPED = {"Dory 4B x1", "Dory 4B x2", "Dory 4B x4", "Qwen3-Coder 30B",
           "Nemotron Lightning 30B", "Nemotron Bolt 74B"}

def availability():
    return {"profiles": [
        {"profile": name, "model_id": pin["model_id"], "expected_digest": pin["digest"],
         "status": "SKIPPED" if name in SKIPPED else "STAGED_AWAITING_RUNTIME_DIGEST_CHECK",
         "reason": "Synthetic fixture: missing weight." if name in SKIPPED else None}
        for name, pin in PINS.items()]}

def completed(name):
    pin = PINS[name]
    rows = [{"type": "metadata", "profile": name, "model": pin["model_id"],
             "digest": pin["digest"], "runtime": pin["runtime"],
             "case_sha256": runner.CASE_SHA256, "grader_sha256": runner.GRADER_SHA256,
             "profiles_sha256": runner.PROFILES_SHA256, "planned": 8,
             "settings": dict(analysis.SETTINGS)}]
    for case in CASES:
        final = case["expected"]
        rows.append({"type": "case", "profile": name, "model": pin["model_id"],
                     "digest": pin["digest"], "fixture_version": "2.1",
                     "id": case["id"], "category": case["category"],
                     "expected": case["expected"], "prompt": case["prompt"],
                     "final": final, "trace": [], "error": None, "status": "PASS",
                     **frozen.grade(case, [], final)})
    rows.append({"type": "finished", "status": "COMPLETED", "planned": 8,
                 "attempted": 8, "unattempted_ids": []})
    return rows

def runs():
    return [("raw/corrected-cases/profile-%02d.jsonl" % i, completed(name))
            for i, name in enumerate(PINS, 1) if name not in SKIPPED]

def aggregate(run_inputs=None, avail=None, old_records=None):
    return analysis.analyze_data(
        PINS, OLD_CASES, OLD_RECORDS if old_records is None else old_records, CASES,
        availability() if avail is None else avail,
        runs() if run_inputs is None else run_inputs, frozen.grade)

class CorrectionAnalysisTests(unittest.TestCase):
    def test_all_136_slots_and_original_selected_scores_remain_separate(self):
        summary, comparison = aggregate()
        self.assertEqual(summary["outcome_counts"],
                         {"PASS": 88, "FAIL": 0, "ERROR": 0, "SKIPPED": 48, "NOT_RUN": 0})
        self.assertEqual(summary["profile_run_status_counts"], {"COMPLETED": 11, "SKIPPED": 6})
        self.assertEqual(len(comparison), 136)
        self.assertEqual(summary["planned_cases_per_configuration"], 8)
        self.assertTrue(summary["no_full_suite_or_hybrid_score_computed"])
        profiles = {r["profile"]: r for r in summary["profiles"]}
        self.assertEqual(profiles["VarLoop x4"]["original_selected8_pass"], 7)
        self.assertEqual(profiles["VarLoop x5"]["original_selected8_pass"], 7)
        self.assertEqual(profiles["VarLoop x3"]["original_selected8_pass"], 5)
        for name in SKIPPED:
            self.assertEqual(profiles[name]["corrected_scored"], 0)
            self.assertEqual(profiles[name]["corrected_skipped"], 8)
            self.assertEqual(profiles[name]["corrected_fail"], 0)
        for row in comparison:
            if row["profile"] in SKIPPED:
                self.assertEqual(row["corrected_status"], "SKIPPED")
                self.assertIn("missing weight", row["reason"])

    def test_missing_raw_file_is_not_run_not_model_failure(self):
        source = [x for x in runs() if x[1][0]["profile"] != "Gemma 4 26B"]
        summary, comparison = aggregate(source)
        self.assertEqual(summary["outcome_counts"],
                         {"PASS": 80, "FAIL": 0, "ERROR": 0, "SKIPPED": 48, "NOT_RUN": 8})
        selected = [r for r in comparison if r["profile"] == "Gemma 4 26B"]
        self.assertTrue(all(r["corrected_status"] == "NOT_RUN" for r in selected))

    def test_actual_fail_and_infrastructure_error_have_different_counts(self):
        source = runs()
        rows = source[0][1]
        # First record is a scored incorrect answer; second is an infrastructure error.
        rows[1].update(final="incorrect", status="FAIL",
                       **frozen.grade(CASES[0], [], "incorrect"))
        rows[2].update(final="", status="ERROR", error="synthetic timeout",
                       **frozen.grade(CASES[1], [], ""))
        del rows[3:]
        rows.append({"type": "finished", "status": "INCOMPLETE_INFRA_ERROR",
                     "planned": 8, "attempted": 2,
                     "unattempted_ids": list(runner.CASE_IDS[2:])})
        summary, comparison = aggregate(source)
        self.assertEqual(summary["outcome_counts"],
                         {"PASS": 80, "FAIL": 1, "ERROR": 1, "SKIPPED": 48, "NOT_RUN": 6})
        first = summary["profiles"][0]
        self.assertEqual(first["corrected_scored"], 1)
        self.assertEqual(first["corrected_attempted"], 2)
        self.assertFalse(first["all_eight_retested_and_scored"])
        self.assertEqual(first["run_status"], "INCOMPLETE_INFRA_ERROR")

    def test_preflight_error_attempts_zero_cases(self):
        source = runs()
        name = source[0][1][0]["profile"]
        source[0] = (source[0][0], [
            {"type": "preflight_error", "profile": name, "error": "synthetic offline"},
            {"type": "finished", "status": "INCOMPLETE_INFRA_ERROR",
             "planned": 8, "attempted": 0, "unattempted_ids": list(runner.CASE_IDS)}])
        summary, _ = aggregate(source)
        self.assertEqual(summary["outcome_counts"]["ERROR"], 0)
        self.assertEqual(summary["outcome_counts"]["NOT_RUN"], 8)
        self.assertEqual(summary["profiles"][0]["corrected_attempted"], 0)
        self.assertEqual(summary["profiles"][0]["run_status"], "INCOMPLETE_INFRA_ERROR")

    def test_rejects_corrupted_pin_fixture_key_settings_or_scorer_evidence(self):
        changes = [
            (0, "digest", "wrong", "digest"),
            (1, "digest", "wrong", "digest"),
            (0, "case_sha256", "wrong", "fixture hash"),
            (0, "grader_sha256", "wrong", "grader hash"),
            (0, "profiles_sha256", "wrong", "Profile-source hash"),
            (0, "runtime", {"version": "0.40.22"}, "runtime"),
            (0, "settings", {"temperature": 1}, "request-setting"),
            (1, "prompt", "unrelated prompt", "Corrected prompt"),
            (1, "expected", "wrong", "answer-key"),
            (1, "task_success", False, "Scorer outcome"),
            (1, "status", "FAIL", "Scorer PASS/FAIL"),
        ]
        for index, field, value, message in changes:
            with self.subTest(field=field, index=index):
                source = runs()
                source[0][1][index][field] = value
                with self.assertRaisesRegex(ValueError, message):
                    aggregate(source)

    def test_rejects_duplicate_cases_and_duplicate_profile_attempts(self):
        source = runs()
        source[0][1].insert(2, copy.deepcopy(source[0][1][1]))
        with self.assertRaisesRegex(ValueError, "Duplicate corrected case"):
            aggregate(source)
        source = runs()
        source.append(("second-attempt.jsonl", copy.deepcopy(source[0][1])))
        with self.assertRaisesRegex(ValueError, "Multiple raw attempts"):
            aggregate(source)

    def test_original_selected_eight_records_are_replayed_independently(self):
        original = copy.deepcopy(OLD_RECORDS)
        row = next(r for r in original if r["profile"] == "VarLoop x4"
                   and r["id"] == "reason-20")
        self.assertEqual(row["status"], "FAIL")
        row["final"] = row["expected"]
        with self.assertRaisesRegex(ValueError, "Scorer outcome"):
            aggregate(old_records=original)

    def test_missing_finish_marker_preserves_observations_without_claiming_completion(self):
        source = runs()
        source[0][1].pop()
        summary, _ = aggregate(source)
        self.assertEqual(summary["outcome_counts"]["PASS"], 88)
        self.assertEqual(summary["profiles"][0]["run_status"], "INCOMPLETE_NO_FINISH_MARKER")
        self.assertEqual(summary["profile_run_status_counts"]["COMPLETED"], 10)

    def test_explicit_runtime_skip_is_preserved_separately_from_weight_skips(self):
        source = runs()
        name = source[0][1][0]["profile"]
        source[0] = (source[0][0], [{
            "type": "skipped", "profile": name,
            "reason": "Runtime or exact model digest mismatch",
            "expected_digest": PINS[name]["digest"], "observed_digest": "wrong"}])
        summary, comparison = aggregate(source)
        self.assertEqual(summary["outcome_counts"],
                         {"PASS": 80, "FAIL": 0, "ERROR": 0, "SKIPPED": 56, "NOT_RUN": 0})
        self.assertEqual(summary["profiles"][0]["availability_status"],
                         "STAGED_AWAITING_RUNTIME_DIGEST_CHECK")
        self.assertEqual(summary["profiles"][0]["run_status"], "SKIPPED")
        self.assertTrue(all("Runtime" in r["reason"] for r in comparison if r["profile"] == name))

if __name__ == "__main__":
    unittest.main()
