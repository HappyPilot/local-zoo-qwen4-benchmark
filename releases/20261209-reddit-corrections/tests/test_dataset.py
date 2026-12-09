"""Regression checks for the separately versioned v2.1 dataset.

Run: python3 -m unittest discover -s tests -p 'test_dataset.py' -v
These are offline checks. They do not call a model or turn sensitivity into inference.
"""
import collections
import contextlib
import copy
import importlib.util
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import build_dataset as build

SPEC = importlib.util.spec_from_file_location(
    "localzoo_original_evaluator", HERE.parent / "20261208-p0-p2" / "eval_v2.py")
evaluator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(evaluator)

class DatasetCorrectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = json.loads((build.ORIGINAL / "cases-v2.json").read_text())
        cls.revised = json.loads((HERE / "cases-v2.1.json").read_text())
        cls.by_old = {c["id"]: c for c in cls.original}
        cls.by_new = {c["id"]: c for c in cls.revised}
        cls.records = [json.loads(line) for line in
                       (build.ORIGINAL / "case_records.jsonl").read_text().splitlines()]
        cls.manifest = json.loads((HERE / "changes.json").read_text())
        cls.sensitivity = json.loads((HERE / "sensitivity.json").read_text())

    def test_original_fixture_and_records_are_pinned(self):
        self.assertEqual(build.sha256(build.ORIGINAL / "cases-v2.json"),
                         build.FIXTURE_SHA256)
        self.assertEqual(build.sha256(build.ORIGINAL / "case_records.jsonl"),
                         build.RECORDS_SHA256)

    def test_case_ids_order_and_category_counts_are_unchanged(self):
        self.assertEqual(len(self.revised), 200)
        self.assertEqual([c["id"] for c in self.original],
                         [c["id"] for c in self.revised])
        self.assertEqual(len(self.by_new), 200)
        self.assertEqual(collections.Counter(c["category"] for c in self.original),
                         collections.Counter(c["category"] for c in self.revised))

    def test_exactly_eight_prompt_fields_change_and_no_keys_change(self):
        changed = []
        for old, new in zip(self.original, self.revised):
            if old != new:
                changed.append(old["id"])
                self.assertEqual(set(old), set(new))
                self.assertEqual({k for k in old if old[k] != new[k]}, {"prompt"})
        self.assertEqual(tuple(changed), build.CHANGED_IDS)
        self.assertEqual(self.manifest["answer_keys_changed"], 0)
        self.assertFalse(self.manifest["scoring_code_changed"])
        self.assertEqual(self.manifest["unchanged_cases"], 192)

    def test_repetition_scope_and_independent_closed_form_keys(self):
        # Closed form is independent of the builder's four sequential state updates.
        checked = {
            "reason-05": (99, 5, 19, 2361, 457),
            "reason-10": (134, 4, 19, 2049, 498),
            "reason-15": (169, 6, 19, 5951, 976),
            "reason-20": (204, 5, 19, 4986, 982),
        }
        pattern = (
            r"Start with a current value of (\d+)\. Repeat the following two-step "
            r"operation twice: multiply the current value by (\d+), then subtract "
            r"(\d+)\. What is the final integer\? Reply with integer only\."
        )
        for cid, (start, factor, subtract, expected, alternative) in checked.items():
            with self.subTest(case=cid):
                case = self.by_new[cid]
                match = re.fullmatch(pattern, case["prompt"])
                self.assertIsNotNone(match)
                self.assertEqual(tuple(map(int, match.groups())), (start, factor, subtract))
                answer = start * factor ** 2 - subtract * (factor + 1)
                self.assertEqual(answer, expected)
                self.assertEqual(case["expected"], str(answer))
                self.assertEqual(start * factor - 2 * subtract, alternative)
                self.assertNotEqual(expected, alternative)
                self.assertTrue(evaluator.grade(case, [], str(expected))["task_success"])
                self.assertFalse(evaluator.grade(case, [], str(alternative))["task_success"])

    def test_stage_schedule_uses_independent_finish_event_oracle(self):
        checked = {
            "reason-04": (92, 18, 12, 104), "reason-09": (127, 18, 18, 145),
            "reason-14": (162, 18, 15, 177), "reason-19": (197, 18, 12, 209),
        }
        pattern = (
            r"Stages A, B, and C take (\d+), (\d+), and (\d+) time units, respectively\. "
            r"A and B start at time 0 and run simultaneously\. C starts only after "
            r"both A and B have finished\. What is the total elapsed time from "
            r"time 0 until C finishes\? Reply with integer only\."
        )
        for cid, (a, b, c, expected) in checked.items():
            with self.subTest(case=cid):
                case = self.by_new[cid]
                match = re.fullmatch(pattern, case["prompt"])
                self.assertIsNotNone(match)
                self.assertEqual(tuple(map(int, match.groups())), (a, b, c))
                # Enumerate the first integer time when both preceding stages finish.
                c_start = next(t for t in range(a + b + 1) if t >= a and t >= b)
                self.assertEqual(c_start + c, expected)
                self.assertEqual(case["expected"], str(expected))
                self.assertTrue(evaluator.grade(case, [], str(expected))["task_success"])
                self.assertFalse(evaluator.grade(case, [], str(a + b + c))["task_success"])

    def test_scope_phrase_scan_covers_entire_corrected_dataset(self):
        twice = [c["id"] for c in self.revised if re.search(r"\btwice\b", c["prompt"])]
        self.assertEqual(tuple(twice), build.REPEAT_IDS)
        for case in self.revised:
            self.assertNotIn("equal stages", case["prompt"])
            if case["id"] in build.REPEAT_IDS:
                self.assertIn("Repeat the following two-step operation twice:", case["prompt"])
                self.assertNotIn("twice in succession", case["prompt"])

    def test_remaining_twelve_reason_keys_from_their_actual_prompts(self):
        # Parse the unchanged numerical wording rather than trusting case generation.
        for case in self.revised:
            if case["category"] != "reason" or case["id"] in build.CHANGED_IDS:
                continue
            prompt = case["prompt"]
            with self.subTest(case=case["id"]):
                if prompt.startswith("Compute net total:"):
                    n, revenue, cost = map(int, re.fullmatch(
                        r"Compute net total: (\d+) batches, each with revenue (\d+) "
                        r"and cost (\d+)\. No other costs\. Reply with integer only\.",
                        prompt).groups())
                    answer = sum(revenue - cost for _ in range(n))
                elif prompt.startswith("A pool has"):
                    units, percent = map(int, re.fullmatch(
                        r"A pool has (\d+) units\. (\d+)% of the pool is reserved\. "
                        r"How many units remain\? Reply with integer only\.", prompt).groups())
                    answer, remainder = divmod(units * (100 - percent), 100)
                    self.assertEqual(remainder, 0)
                elif prompt.startswith("A job queue starts"):
                    items, workers, capacity = map(int, re.fullmatch(
                        r"A job queue starts with (\d+) items\. Each of (\d+) workers "
                        r"completes (\d+), without overlap\. Items remaining, floored "
                        r"at zero\? Reply with integer only\.", prompt).groups())
                    answer = items
                    for _ in range(workers):
                        answer -= min(answer, capacity)
                else:
                    self.fail("Unreviewed reasoning template: " + case["id"])
                self.assertEqual(case["expected"], str(answer))

    def test_builder_rejects_wrong_original_answer_key(self):
        corrupt = copy.deepcopy(self.original)
        next(c for c in corrupt if c["id"] == "reason-20")["expected"] = "982"
        with self.assertRaisesRegex(ValueError, "answer key"):
            build.correct_cases(corrupt)

    def test_builder_rejects_unrecognized_source_wording(self):
        corrupt = copy.deepcopy(self.original)
        next(c for c in corrupt if c["id"] == "reason-20")["prompt"] = "unrecognized source"
        with self.assertRaisesRegex(ValueError, "original repetition wording"):
            build.correct_cases(corrupt)

    def test_sensitivity_excludes_only_four_original_tasks(self):
        s = self.sensitivity
        self.assertEqual(s["analysis_type"], "sensitivity_only_no_new_inference")
        self.assertEqual(set(s["additional_excluded_ids"]), set(build.REPEAT_IDS))
        self.assertEqual(s["denominator"], 178)
        self.assertTrue(set(build.STAGE_IDS).isdisjoint(s["additional_excluded_ids"]))
        source_by_profile = collections.defaultdict(dict)
        for row in self.records:
            source_by_profile[row["profile"]][row["id"]] = row
        original_summaries = {x["profile"]: x for x in
                             json.loads((build.ORIGINAL / "summary.json").read_text())}
        self.assertEqual(len(s["profiles"]), 17)
        for row in s["profiles"]:
            name = row["profile"]
            self.assertEqual(row["original_common182_pass"],
                             original_summaries[name]["common182_pass"])
            removed = sum(source_by_profile[name][cid]["status"] == "PASS"
                          for cid in ("reason-05", "reason-10", "reason-15", "reason-20"))
            self.assertEqual(row["sensitivity_common178_pass"],
                             original_summaries[name]["common182_pass"] - removed)
        by_profile = {r["profile"]: r for r in s["profiles"]}
        for name, expected in (("VarLoop x4", 175), ("VarLoop x5", 175), ("VarLoop x3", 174)):
            self.assertEqual(by_profile[name]["sensitivity_common178_pass"], expected)
            self.assertEqual(by_profile[name]["sensitivity_common178_scored"], 178)

    def test_sensitivity_rejects_duplicate_or_nonterminal_records(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            build.sensitivity(self.original, self.records + [self.records[0]])
        corrupt = copy.deepcopy(self.records)
        next(row for row in corrupt if row["id"] == "reason-20")["status"] = "ERROR"
        with self.assertRaisesRegex(ValueError, "Nonterminal"):
            build.sensitivity(self.original, corrupt)

    def test_rebuild_is_exact_and_manifest_hashes_match(self):
        expected_names = ("cases-v2.1.json", "changed-cases.json", "changes.json",
                          "sensitivity.json", "sensitivity.csv")
        with tempfile.TemporaryDirectory(prefix="localzoo-v21-test-") as path:
            with contextlib.redirect_stdout(io.StringIO()):
                build.build(path)
            for name in expected_names:
                self.assertEqual((Path(path) / name).read_bytes(), (HERE / name).read_bytes())
        self.assertEqual(self.manifest["corrected_fixture_sha256"],
                         build.sha256(HERE / "cases-v2.1.json"))
        self.assertEqual(self.manifest["changed_subset_sha256"],
                         build.sha256(HERE / "changed-cases.json"))
        subset = json.loads((HERE / "changed-cases.json").read_text())
        self.assertEqual(subset, [c for c in self.revised if c["id"] in build.CHANGED_IDS])

if __name__ == "__main__":
    unittest.main()
