"""Regression checks for selection, provenance and missing-value semantics.

Run: python3 -B -m unittest -v test_extract_historical_timings.py
"""

import copy
import json
from pathlib import Path
import tempfile
import unittest

import extract_historical_timings as extractor


class ExtractionTests(unittest.TestCase):
    def fixture(self):
        trace = [
            {"wall_s": 2.25, "prompt_eval_count": 10,
             "prompt_eval_duration_ns": 250000000, "eval_count": 3,
             "eval_duration_ns": 1000000000, "load_duration_ns": 1000000},
            {"tool": "read_record", "args": {"key": "x"}, "result": "data"},
            {"wall_s": 4.0, "prompt_eval_count": 20,
             "prompt_eval_duration_ns": 500000000, "eval_count": 5,
             "eval_duration_ns": 2000000000, "load_duration_ns": 1000000},
        ]
        raw = {"type": "case", "model": "tag:tested", "id": "agent-01",
               "category": "agent", "status": "PASS", "final": "answer",
               "trace": trace, "wall_s": 9.5, "prompt_tokens": 30,
               "generated_tokens": 8, "prefill_tok_s": 40}
        selected = {k: copy.deepcopy(v) for k, v in raw.items()
                    if k not in ("type", "model")}
        selected.update(profile="P", source="run.jsonl",
                        trace=[copy.deepcopy(trace[1])])
        profiles = {"P": {"model_id": "tag:tested", "digest": "pinned"}}
        sources = {"run.jsonl": [(4, raw)]}
        provenance = {"run.jsonl": {"sha256": "source-hash", "bytes": 1}}
        return [(1, selected)], profiles, sources, provenance

    def test_requests_are_not_cases_or_tools_and_no_inferred_latency(self):
        requests, cases = extractor.extract(*self.fixture())
        self.assertEqual(len(requests), 2)
        self.assertEqual([r["request_index"] for r in requests], [1, 2])
        self.assertEqual([r["source_trace_index"] for r in requests], [0, 2])
        self.assertEqual(cases[0]["model_request_count"], 2)
        self.assertEqual(cases[0]["tool_trace_count"], 1)
        self.assertEqual(cases[0]["sum_client_request_wall_s"], 6.25)
        self.assertEqual(cases[0]["case_wall_s"], 9.5)
        self.assertEqual(cases[0]["sum_prompt_eval_count"], 30)
        self.assertEqual(cases[0]["sum_prompt_eval_duration_ns"], 750000000)
        self.assertTrue(all(r["ttft_s"] is None for r in requests))
        self.assertTrue(all(r["server_total_duration_ns"] is None for r in requests))
        self.assertTrue(all(r["cached_prompt_tokens"] is None for r in requests))
        summary = extractor.summarize(requests, cases)["profiles"][0]
        self.assertEqual(summary["request_metrics"]["prompt_eval_count"]["median"], 15)
        self.assertEqual(summary["request_metrics"]["ttft_s"]["missing"], 2)

    def test_recovery_source_and_exact_model_are_authoritative(self):
        final, profiles, sources, proof = self.fixture()
        final[0][1]["source"] = "repair.jsonl"
        recovered = copy.deepcopy(sources["run.jsonl"][0][1])
        old = sources["run.jsonl"][0][1]
        old.update(status="ERROR", final="discarded")
        recovered["initial_context_attempt"] = copy.deepcopy(old)
        wrong_model = copy.deepcopy(recovered)
        wrong_model["model"] = "other:model"
        sources["repair.jsonl"] = [(10, wrong_model), (11, recovered)]
        proof["repair.jsonl"] = {"sha256": "repair-hash", "bytes": 1}
        requests, cases = extractor.extract(final, profiles, sources, proof)
        self.assertEqual(len(requests), 2)
        self.assertEqual(requests[0]["source_line"], 11)
        self.assertEqual(requests[0]["source_sha256"], "repair-hash")
        self.assertTrue(cases[0]["has_excluded_initial_context_attempt"])

    def test_wrong_final_or_duplicate_source_match_fails_closed(self):
        for failure in ("wrong_final", "duplicate"):
            with self.subTest(failure=failure):
                args = self.fixture()
                if failure == "wrong_final":
                    args[2]["run.jsonl"][0][1]["final"] = "other answer"
                else:
                    args[2]["run.jsonl"].append((5, copy.deepcopy(args[2]["run.jsonl"][0][1])))
                with self.assertRaisesRegex(ValueError, "exactly one"):
                    extractor.extract(*args)

    def test_missing_metrics_remain_null_despite_rounded_throughput(self):
        args = self.fixture()
        del args[2]["run.jsonl"][0][1]["trace"][0]["prompt_eval_duration_ns"]
        requests, cases = extractor.extract(*args)
        self.assertIsNone(requests[0]["prompt_eval_duration_s"])
        self.assertIsNone(cases[0]["sum_prompt_eval_duration_ns"])
        metric = extractor.summarize(requests, cases)["profiles"][0]["request_metrics"]["prompt_eval_duration_s"]
        self.assertEqual(metric, {"recorded": 1, "missing": 1, "median": 0.5, "sum_recorded": 0.5})

    def test_not_applicable_has_no_fake_request_or_zero_timing(self):
        final, profiles, sources, proof = self.fixture()
        raw = {"type": "case", "model": "tag:tested", "id": "vision-01",
               "category": "vision", "status": "NOT_APPLICABLE"}
        sources["run.jsonl"] = [(4, raw)]
        final = [(1, {k: v for k, v in raw.items() if k not in ("type", "model")})]
        final[0][1].update(profile="P", source="run.jsonl")
        requests, cases = extractor.extract(final, profiles, sources, proof)
        self.assertEqual(requests, [])
        self.assertEqual(cases[0]["measurement_status"], "NOT_APPLICABLE")
        self.assertIsNone(cases[0]["sum_client_request_wall_s"])
        self.assertIsNone(cases[0]["case_wall_s"])
        self.assertEqual(extractor.summarize(requests, cases)["profiles"][0]["request_count"], 0)

    def test_explicit_optional_metrics_and_zero_are_retained(self):
        args = self.fixture()
        item = args[2]["run.jsonl"][0][1]["trace"][0]
        item.update(load_duration_ns=0, total_duration=2000000000,
                    cached_prompt_tokens=0, ttft_s=12345)
        requests, _ = extractor.extract(*args)
        self.assertEqual(requests[0]["load_duration_s"], 0)
        self.assertEqual(requests[0]["server_total_duration_s"], 2)
        self.assertEqual(requests[0]["server_total_duration_source_field"], "total_duration")
        self.assertEqual(requests[0]["cached_prompt_tokens"], 0)
        self.assertIsNone(requests[0]["ttft_s"])

    def test_aggregate_or_tool_trace_mismatch_fails(self):
        for failure in ("counts", "tool"):
            with self.subTest(failure=failure):
                args = self.fixture()
                if failure == "counts":
                    args[2]["run.jsonl"][0][1]["trace"][0]["prompt_eval_count"] = 99
                else:
                    args[2]["run.jsonl"][0][1]["trace"][1]["result"] = "changed"
                with self.assertRaises(ValueError):
                    extractor.extract(*args)

    def test_source_hash_mismatch_and_escape_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = json.dumps({"type": "metadata"}) + "\n"
            (root / "run.jsonl").write_text(data)
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                extractor.load_sources(root, {"run.jsonl"}, {"run.jsonl": {"sha256": "wrong"}})
            with self.assertRaisesRegex(ValueError, "Non-relative"):
                extractor.load_sources(root, {"../run.jsonl"}, {})


if __name__ == "__main__":
    unittest.main()
