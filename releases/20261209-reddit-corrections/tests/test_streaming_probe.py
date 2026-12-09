import importlib.util
import io
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock


SPEC = importlib.util.spec_from_file_location("streaming_probe", Path(__file__).resolve().parents[1] / "streaming_probe.py")
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


class StreamTests(unittest.TestCase):
    def test_thinking_then_visible_content_and_empty_metadata(self):
        obs = probe.StreamObservations()
        obs.observe({"message": {"role": "assistant", "content": ""}, "done": False}, 10)
        obs.observe({"message": {"thinking": "PRIVATE_THINKING_FIXTURE"}, "done": False}, 20)
        obs.observe({"message": {"content": "READY"}, "done": False}, 30)
        obs.observe({"message": {"content": "!"}, "done": True, "prompt_eval_count": 9}, 40)
        result = obs.result()
        self.assertEqual(result["first_generated_chunk_ns"], 20)
        self.assertEqual(result["first_thinking_chunk_ns"], 20)
        self.assertEqual(result["first_visible_content_ns"], 30)
        self.assertEqual(result["thinking_chars"], len("PRIVATE_THINKING_FIXTURE"))
        self.assertNotIn("PRIVATE_THINKING_FIXTURE", json.dumps(result))

    def test_whitespace_is_output_and_first_time_is_not_overwritten(self):
        obs = probe.StreamObservations()
        obs.observe({"message": {"content": " "}}, 11)
        obs.observe({"message": {"content": "READY"}}, 22)
        self.assertEqual(obs.first_generated_chunk_ns, 11)
        self.assertEqual(obs.first_visible_content_ns, 11)

    def test_no_output_does_not_invent_ttft_or_cache_count(self):
        obs = probe.StreamObservations()
        obs.observe({"done": True, "message": {"content": ""}, "total_duration": 100}, 100)
        result = obs.result()
        self.assertIsNone(result["first_generated_chunk_ns"])
        self.assertIsNone(result["server_metrics"]["prompt_eval_cached_count"])
        obs.observe({"done": True, "prompt_eval_cached_count": 0}, 110)
        self.assertEqual(obs.result()["server_metrics"]["prompt_eval_cached_count"], 0)

    def test_response_sanitization_removes_thinking_and_private_metadata(self):
        response = {"thinking": "SECRET_A", "message": {"thinking": "SECRET_B", "content": "READY"},
                    "remote_host": "PRIVATE_HOST", "_debug_info": "PRIVATE_TEMPLATE",
                    "context": [1, 2], "prompt_eval_cached_count": 0}
        serialized = json.dumps(probe.sanitize_response(response))
        for secret in ("SECRET_A", "SECRET_B", "PRIVATE_HOST", "PRIVATE_TEMPLATE"):
            self.assertNotIn(secret, serialized)
        self.assertIn("READY", serialized)

    def test_ndjson_is_observed_before_server_sends_done(self):
        received = threading.Event()
        server_saw_first_event = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.end_headers()
                self.wfile.write(b'{"message":{"content":"A"},"done":false}\n')
                self.wfile.flush()
                # A buffering reader cannot see the first line until this times out.
                server_saw_first_event.append(received.wait(1))
                self.wfile.write(b'{"message":{"content":"B"},"done":true,"total_duration":100}\n')
                self.wfile.flush()

            def log_message(self, *args):
                pass

        original = probe.StreamObservations.observe

        def observe(instance, obj, offset_ns):
            original(instance, obj, offset_ns)
            if instance.first_generated_chunk_ns is not None:
                received.set()

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with mock.patch.object(probe.StreamObservations, "observe", observe):
                row, _ = probe.HTTPTransport(f"http://127.0.0.1:{server.server_port}", 3).request(
                    "POST", "/api/chat", {"model": "fixture", "stream": True}, True)
            self.assertEqual(server_saw_first_event, [True])
            self.assertEqual(row["status"], "COMPLETE")
            self.assertEqual(len(row["events"]), 2)
            self.assertLess(row["first_generated_chunk_ns"], row["client_request_wall_ns"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_missing_done_is_recorded_as_incomplete(self):
        class FakeResponse:
            status = 200
            def getheader(self, key):
                return "application/x-ndjson"
            def __init__(self):
                self.lines = iter([b'{"message":{"content":"READY"},"done":false}\n', b""])
            def readline(self):
                return next(self.lines)

        connection = mock.Mock()
        connection.getresponse.return_value = FakeResponse()
        with mock.patch.object(probe.http.client, "HTTPConnection", return_value=connection):
            row, _ = probe.HTTPTransport("http://127.0.0.1:12345").request("POST", "/api/chat", {}, True)
        self.assertEqual(row["status"], "ERROR")
        self.assertEqual(row["error"], "INCOMPLETE_STREAM_NO_DONE")
        self.assertIsNotNone(row["first_generated_chunk_ns"])
        self.assertIsNone(row["final_response"])


class ValidationTests(unittest.TestCase):
    def test_requires_matching_context_digest_and_gpu_allocation(self):
        valid = {"models": [{"digest": "pin", "context_length": 8192, "size_vram": 100}]}
        self.assertTrue(probe.check_loaded(valid, "pin", 8192, True))
        self.assertFalse(probe.check_loaded(valid, "pin", 8192, False))
        self.assertTrue(probe.check_loaded({"models": []}, "pin", 8192, False))
        for changes, reason in [({"digest": "other"}, "OTHER_MODEL"),
                                ({"context_length": 2048}, "CONTEXT_MISMATCH"),
                                ({"size_vram": 0}, "GPU_ALLOCATION")]:
            item = valid["models"][0] | changes
            with self.assertRaisesRegex(ValueError, reason):
                probe.check_loaded({"models": [item]}, "pin", 8192, True)

    def test_plan_has_eighteen_unique_trials_and_alternates_prompt_order(self):
        plan = probe.make_plan(3)
        self.assertEqual(len(plan), 18)
        self.assertEqual(len({row["trial_id"] for row in plan}), 18)
        self.assertEqual(plan[0]["prompt_length"], "short")
        self.assertEqual(plan[6]["prompt_length"], "long")

    def test_summary_excludes_errors_and_preserves_unknown_cache_counts(self):
        plan = probe.make_plan(2)
        rows = []
        for repeat, ns in [(1, 1_000_000_000), (2, 2_000_000_000)]:
            trial = next(p for p in plan if p["repeat"] == repeat and p["prompt_length"] == "short" and p["state"] == "model_cold")
            rows.append({**trial, "kind": "measurement", "status": "COMPLETE", "preconditions_verified": True,
                         "postconditions_verified": True, "first_generated_chunk_ns": ns,
                         "server_metrics": {"prompt_eval_duration": ns, "prompt_eval_cached_count": None}})
        bad = next(p for p in plan if p["prompt_length"] == "short" and p["state"] == "model_warm_fresh_prompt")
        rows.append({**bad, "kind": "measurement", "status": "ERROR", "first_generated_chunk_ns": 1,
                     "preconditions_verified": True, "postconditions_verified": True})
        summary = probe.summarize(rows, plan)
        cold = summary["groups"][0]
        self.assertEqual(cold["first_generated_chunk_s"], {"n": 2, "median": 1.5, "min": 1.0, "max": 2.0})
        self.assertEqual(cold["server_prompt_eval_duration_s"]["median"], 1.5)
        self.assertIsNone(cold["server_prompt_eval_cached_count"]["median"])
        self.assertEqual(summary["valid_measurements"], 2)
        self.assertFalse(summary["all_planned_trials_recorded_once"])
        self.assertEqual(summary["experiment_status"], "PARTIAL")

    def test_payloads_are_reproducible_and_long_input_contains_256_records(self):
        prompts = probe.build_prompts()
        self.assertEqual(prompts, probe.build_prompts())
        self.assertEqual(prompts["long"].count("Record "), 256)
        payload = probe.measured_payload("fixture", prompts["short"], probe.DEFAULT_OPTIONS)
        self.assertEqual(payload["options"], probe.DEFAULT_OPTIONS)
        self.assertEqual(probe.digest(payload), probe.digest(probe.measured_payload("fixture", prompts["short"], probe.DEFAULT_OPTIONS)))

    def test_existing_run_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "summary.json"
            path.write_text("ORIGINAL")
            with mock.patch("sys.stderr", new=io.StringIO()):
                with self.assertRaises(SystemExit):
                    probe.main(["--base", "http://127.0.0.1:12345", "--model", "fixture", "--out", folder])
            self.assertEqual(path.read_text(), "ORIGINAL")


class ProtocolTests(unittest.TestCase):
    class FakeClient:
        def __init__(self, other_model=False):
            self.loaded = other_model
            self.other_model = other_model
            self.calls = []
            self.previous_prompt = None

        def request(self, method, endpoint, payload=None, streaming=False):
            self.calls.append((method, endpoint, payload))
            obj = {}
            if endpoint == "/api/version":
                obj = {"version": "fixture"}
            elif endpoint == "/api/tags":
                obj = {"models": [{"name": "fixture:latest", "digest": "pin"}]}
            elif endpoint == "/api/show":
                obj = {"details": {}, "thinking": {"values": [False]}, "template": "", "parameters": ""}
            elif endpoint == "/api/ps":
                obj = {"models": [{"digest": "other" if self.other_model else "pin", "context_length": 8192,
                                    "size_vram": 100}] if self.loaded else []}
            elif endpoint == "/api/generate":
                self.loaded = payload["keep_alive"] != 0
                self.previous_prompt = None
                obj = {"done": True, "done_reason": "load" if self.loaded else "unload"}
            elif endpoint == "/api/chat":
                self.loaded = True
                obj = {"message": {"content": "READY"}, "done": True, "prompt_eval_count": 20,
                       "prompt_eval_cached_count": 19 if payload == self.previous_prompt else 0,
                       "prompt_eval_duration": 1000}
                self.previous_prompt = payload
            row = {"status": "COMPLETE", "payload": payload, "payload_sha256": probe.digest(payload),
                   "response": probe.sanitize_response(obj), "client_request_wall_ns": 10000,
                   "first_generated_chunk_ns": 2000 if streaming else None,
                   "server_metrics": {key: obj.get(key) for key in probe.METRICS}}
            return row, obj

    def test_full_protocol_records_preparations_and_same_payload_repetitions(self):
        client = self.FakeClient()
        with tempfile.TemporaryDirectory() as folder:
            instance = probe.Probe(client, Path(folder), "fixture", dict(probe.DEFAULT_OPTIONS), 1)
            with mock.patch("builtins.print"):
                summary = instance.run()
            self.assertEqual(summary["valid_measurements"], 6)
            self.assertTrue(summary["all_planned_trials_recorded_once"])
            measured = [r for r in instance.rows if r["kind"] == "measurement"]
            for offset in (0, 3):
                cold, fresh, repeated = measured[offset:offset + 3]
                self.assertEqual(cold["payload_sha256"], fresh["payload_sha256"])
                self.assertEqual(fresh["payload_sha256"], repeated["payload_sha256"])
                self.assertEqual(cold["ps_before"]["state"]["models"], [])
                self.assertTrue(fresh["ps_before"]["state"]["models"])
                self.assertEqual(repeated["seed_request_id"], fresh["request_id"])
                self.assertEqual(repeated["server_metrics"]["prompt_eval_cached_count"], 19)
            preparations = [p for method, endpoint, p in client.calls if endpoint == "/api/generate"]
            self.assertEqual(len(preparations), 6)
            self.assertTrue(all(p["options"] == probe.DEFAULT_OPTIONS for p in preparations))
            self.assertTrue((Path(folder) / "SHA256SUMS").exists())

    def test_unexpected_model_blocks_without_unloading_or_measuring(self):
        client = self.FakeClient(other_model=True)
        with tempfile.TemporaryDirectory() as folder:
            instance = probe.Probe(client, Path(folder), "fixture", dict(probe.DEFAULT_OPTIONS), 3)
            summary = instance.run()
            self.assertEqual(summary["valid_measurements"], 0)
            self.assertEqual(summary["recorded_measurements"], 18)
            self.assertTrue(summary["all_planned_trials_recorded_once"])
            self.assertFalse(any(endpoint in ("/api/generate", "/api/chat") for method, endpoint, p in client.calls))
            self.assertTrue(all(r["status"] == "SKIP" for r in instance.rows if r["kind"] == "measurement"))

    def test_digest_drift_is_explicitly_skipped_before_inference(self):
        client = self.FakeClient()
        with tempfile.TemporaryDirectory() as folder:
            instance = probe.Probe(client, Path(folder), "fixture", dict(probe.DEFAULT_OPTIONS), 1,
                                   expected_digest="expected-pin")
            summary = instance.run()
            self.assertEqual(summary["valid_measurements"], 0)
            self.assertEqual(summary["recorded_measurements"], 6)
            self.assertEqual(instance.metadata["selected_model"]["digest"], "pin")
            self.assertEqual(instance.metadata["preflight_error"], "EXPECTED_MODEL_DIGEST_MISMATCH")
            self.assertFalse(any(endpoint in ("/api/generate", "/api/chat") for method, endpoint, p in client.calls))


if __name__ == "__main__":
    unittest.main()
