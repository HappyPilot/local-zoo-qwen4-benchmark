"""Offline tests for corrected-case runner: no network, models or GPU calls.

Run: python3 -m unittest discover -s tests -p 'test_changed_runner.py' -v
Uses the real frozen run_case/grade functions with synthetic HTTP and telemetry.
"""
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
OLD = HERE.parent / "20261208-p0-p2"
sys.path.insert(0, str(HERE))
import run_changed_cases as runner

CASES = json.loads((HERE / "changed-cases.json").read_text())
PINS = json.loads((OLD / "profiles.json").read_text())
PROFILE = "Gemma 4 26B"
PIN = PINS[PROFILE]
SENTINEL = "DO_NOT_PUBLISH_RAW_PRIVATE_THINKING"

class FakeTelemetry:
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def summary(self):
        return {"samples": 1, "peak_vram_mib": 123.0, "test_telemetry": True}

class FakeAPI:
    def __init__(self, version="0.40.21", digest=None, missing=False,
                 chat_error=False, preflight_error=False, tool_turn=False,
                 include_cached=False):
        self.version = version
        self.digest = PIN["digest"] if digest is None else digest
        self.missing = missing
        self.chat_error = chat_error
        self.preflight_error = preflight_error
        self.tool_turn = tool_turn
        self.include_cached = include_cached
        self.calls = []
        self.chats = []
    def __call__(self, path, payload=None, timeout=420):
        self.calls.append(path)
        if path == "/api/version":
            if self.preflight_error:
                raise ConnectionError("synthetic preflight failure")
            return {"version": self.version}
        if path == "/api/tags":
            return {"models": [] if self.missing else
                    [{"name": PIN["model_id"], "digest": self.digest}]}
        if path != "/api/chat":
            raise AssertionError("Unexpected endpoint " + path)
        self.chats.append(copy.deepcopy(payload))
        if self.chat_error:
            raise TimeoutError("synthetic request timeout")
        case = next(c for c in CASES
                    if c["prompt"] == payload["messages"][1]["content"])
        if self.tool_turn and len(self.chats) == 1:
            message = {"role": "assistant", "content": "", "thinking": SENTINEL,
                       "tool_calls": [{"function": {"name": "read_record",
                                                   "arguments": {"key": "missing"}}}]}
        else:
            message = {"role": "assistant", "content": case["expected"],
                       "thinking": SENTINEL}
        data = {"message": message, "done": True, "done_reason": "stop",
                "eval_count": 2, "eval_duration": 50000000,
                "prompt_eval_count": 47, "prompt_eval_duration": 123000000,
                "load_duration": 30000000, "total_duration": 210000000}
        if self.include_cached:
            data["prompt_eval_cached_count"] = 0
        return data

def original_grader():
    spec = importlib.util.spec_from_file_location("real_frozen_test_grader", OLD / "eval_v2.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.Telemetry = FakeTelemetry
    return module

class ChangedRunnerTests(unittest.TestCase):
    def invoke(self, api, input_override=None, existing=False):
        # Load actual frozen code before mocking the loader in runner.main.
        grader = original_grader()
        grader.request = api
        with tempfile.TemporaryDirectory(prefix="localzoo-runner-test-") as td:
            td = Path(td)
            paths = {"cases": HERE / "changed-cases.json",
                     "grader": OLD / "eval_v2.py", "profiles": OLD / "profiles.json"}
            if input_override:
                key = input_override
                altered = td / paths[key].name
                altered.write_bytes(paths[key].read_bytes() + b"\n")
                paths[key] = altered
            out = td / "results.jsonl"
            if existing:
                out.write_text("do not overwrite\n")
            argv = ["run_changed_cases.py", "--base", "http://synthetic.invalid",
                    "--profile", PROFILE, "--profiles", str(paths["profiles"]),
                    "--cases", str(paths["cases"]), "--grader", str(paths["grader"]),
                    "--out", str(out)]
            fake_spec = types.SimpleNamespace(
                loader=types.SimpleNamespace(exec_module=lambda module: None))
            with mock.patch.object(sys, "argv", argv), \
                 mock.patch.object(runner.importlib.util, "spec_from_file_location",
                                   return_value=fake_spec), \
                 mock.patch.object(runner.importlib.util, "module_from_spec",
                                   return_value=grader), \
                 contextlib.redirect_stdout(io.StringIO()):
                if existing:
                    with self.assertRaisesRegex(SystemExit, "existing run"):
                        runner.main()
                    self.assertEqual(out.read_text(), "do not overwrite\n")
                    return [], grader
                runner.main()
            rows = [json.loads(line) for line in out.read_text().splitlines()]
            return rows, grader

    def test_actual_frozen_grader_parity_and_exact_request_settings(self):
        api = FakeAPI(include_cached=True)
        rows, grader = self.invoke(api)
        records = [r for r in rows if r["type"] == "case"]
        self.assertEqual(len(records), 8)
        self.assertEqual(tuple(r["id"] for r in records), runner.CASE_IDS)
        self.assertEqual(rows[-1]["status"], "COMPLETED")
        self.assertEqual(rows[-1]["attempted"], 8)
        self.assertEqual(rows[-1]["unattempted_ids"], [])
        for case, row, payload in zip(CASES, records, api.chats):
            self.assertEqual(row["status"], "PASS")
            grade = grader.grade(case, row["trace"], row["final"])
            for key, value in grade.items():
                self.assertEqual(row[key], value)
            self.assertEqual(payload["model"], PIN["model_id"])
            self.assertFalse(payload["stream"])
            self.assertEqual(payload["keep_alive"], "15s")
            self.assertEqual(payload["options"], {
                "temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 1536})
            self.assertNotIn("think", payload)
            self.assertNotIn("tools", payload)
            self.assertEqual(row["telemetry"]["peak_vram_mib"], 123.0)
            request = row["requests"][0]
            self.assertEqual(request["prompt_eval_count"], 47)
            self.assertEqual(request["prompt_eval_cached_count"], 0)
            self.assertEqual(request["prompt_eval_duration_ns"], 123000000)
            self.assertEqual(request["server_total_duration_ns"], 210000000)
            self.assertGreaterEqual(request["client_request_wall_s"], 0)
            self.assertIsNone(request["ttft_s"])
            self.assertEqual(request["ttft_status"], "UNKNOWN_NON_STREAMING")
        self.assertNotIn(SENTINEL, json.dumps(rows))

    def test_runtime_digest_and_missing_model_reject_without_chat_calls(self):
        for kwargs in ({"version": "0.40.22"}, {"digest": "wrong"}, {"missing": True}):
            with self.subTest(kwargs=kwargs):
                api = FakeAPI(**kwargs)
                rows, _ = self.invoke(api)
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["type"], "skipped")
                self.assertEqual(rows[0]["reason"], "Runtime or exact model digest mismatch")
                self.assertEqual(api.chats, [])

    def test_wrong_fixture_grader_or_profiles_hash_reject_before_http(self):
        for label in ("cases", "grader", "profiles"):
            with self.subTest(label=label):
                api = FakeAPI()
                rows, _ = self.invoke(api, input_override=label)
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["type"], "skipped")
                self.assertEqual(rows[0]["input"], label)
                self.assertEqual(rows[0]["reason"], "Input pin mismatch")
                self.assertEqual(api.calls, [])

    def test_missing_cached_metric_is_unknown_instead_of_zero(self):
        rows, _ = self.invoke(FakeAPI(include_cached=False))
        for row in rows:
            if row["type"] == "case":
                self.assertIsNone(row["requests"][0]["prompt_eval_cached_count"])
                self.assertNotIn("prompt_eval_cached_count", row["requests"][0]["response"])

    def test_payload_snapshot_survives_real_grader_tool_history_mutation(self):
        api = FakeAPI(tool_turn=True)
        rows, _ = self.invoke(api)
        row = next(r for r in rows if r["type"] == "case")
        self.assertEqual(len(row["requests"]), 2)
        first, second = row["requests"]
        self.assertEqual(len(first["payload"]["messages"]), 2)
        self.assertEqual(len(second["payload"]["messages"]), 4)
        self.assertEqual(second["payload"]["messages"][2]["thinking_chars"], len(SENTINEL))
        self.assertNotIn("thinking", second["payload"]["messages"][2])
        # Actual transmitted payload is unchanged; only public evidence is sanitized.
        self.assertEqual(api.chats[1]["messages"][2]["thinking"], SENTINEL)
        for request, raw in zip(row["requests"], api.chats[:2]):
            self.assertEqual(request["payload_sha256"],
                             hashlib.sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest())
        self.assertNotIn(SENTINEL, json.dumps(rows))

    def test_request_exception_is_an_error_with_elapsed_capture_and_explicit_unattempted(self):
        api = FakeAPI(chat_error=True)
        rows, _ = self.invoke(api)
        records = [r for r in rows if r["type"] == "case"]
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["status"], "ERROR")
        request = records[0]["requests"][0]
        self.assertEqual(request["request_error_type"], "TimeoutError")
        self.assertIsNone(request["response"])
        self.assertGreaterEqual(request["client_request_wall_s"], 0)
        self.assertIsNone(request["ttft_s"])
        self.assertEqual(rows[-1]["status"], "INCOMPLETE_INFRA_ERROR")
        self.assertEqual(rows[-1]["attempted"], 1)
        self.assertEqual(rows[-1]["unattempted_ids"], list(runner.CASE_IDS[1:]))
        self.assertEqual(len(api.chats), 1)

    def test_preflight_failure_is_infrastructure_not_model_failure(self):
        api = FakeAPI(preflight_error=True)
        rows, _ = self.invoke(api)
        self.assertEqual(rows[0]["type"], "preflight_error")
        self.assertEqual(rows[0]["error_type"], "ConnectionError")
        self.assertEqual(rows[-1]["status"], "INCOMPLETE_INFRA_ERROR")
        self.assertEqual(rows[-1]["attempted"], 0)
        self.assertEqual(rows[-1]["unattempted_ids"], list(runner.CASE_IDS))
        self.assertEqual(api.chats, [])

    def test_existing_run_is_preserved(self):
        api = FakeAPI()
        self.invoke(api, existing=True)
        self.assertEqual(api.calls, [])

if __name__ == "__main__":
    unittest.main()
