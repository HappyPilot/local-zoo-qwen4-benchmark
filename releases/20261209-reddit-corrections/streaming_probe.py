#!/usr/bin/env python3
"""Measure client-observed streaming latency on an explicitly selected Ollama endpoint.

No production service, GPU reservation, OS cache, or model-store management is done
here. Run only against the dedicated endpoint admitted by the experiment owner.
The protocol unloads/reloads the selected model on that endpoint.

Usage: python3 streaming_probe.py --base http://127.0.0.1:PORT \
    --model gemma4:26b --out raw/streaming --repeats 3
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import http.client
import json
import statistics
import time
from pathlib import Path
from urllib.parse import urlsplit


PROTOCOL_VERSION = "localzoo-streaming-ttft-v1"
STATES = ("model_cold", "model_warm_fresh_prompt", "model_warm_repeated_prompt")
METRICS = (
    "total_duration", "load_duration", "prompt_eval_count",
    "prompt_eval_cached_count", "prompt_eval_duration", "eval_count", "eval_duration",
)
DEFAULT_OPTIONS = {
    "num_ctx": 8192, "num_predict": 64, "num_batch": 512,
    "temperature": 0, "seed": 42,
}


def utc_now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def sanitize_response(obj):
    """Keep output and metrics, never publish model thinking text or private metadata."""
    allowed = ("model", "created_at", "done", "done_reason", "response", "error") + METRICS
    clean = {key: obj[key] for key in allowed if key in obj}
    if isinstance(obj.get("thinking"), str):
        clean["thinking_chars"] = len(obj["thinking"])
    if isinstance(obj.get("message"), dict):
        message = obj["message"]
        clean["message"] = {key: message[key] for key in ("role", "content") if key in message}
        if isinstance(message.get("thinking"), str):
            clean["message"]["thinking_chars"] = len(message["thinking"])
    return clean


class StreamObservations:
    """Observe arrival times without confusing headers/empty events with generation."""

    def __init__(self):
        self.first_generated_chunk_ns = None
        self.first_visible_content_ns = None
        self.first_thinking_chunk_ns = None
        self.thinking_chars = 0
        self.content_chars = 0
        self.events = []
        self.final = None
        self.error = None

    def observe(self, obj, offset_ns):
        message = obj.get("message") or {}
        content = message.get("content", obj.get("response", ""))
        thinking = message.get("thinking", obj.get("thinking", ""))
        content = content if isinstance(content, str) else ""
        thinking = thinking if isinstance(thinking, str) else ""
        # A whitespace fragment is still generated output. Do not use strip().
        if content and self.first_visible_content_ns is None:
            self.first_visible_content_ns = offset_ns
        if thinking and self.first_thinking_chunk_ns is None:
            self.first_thinking_chunk_ns = offset_ns
        if (content or thinking) and self.first_generated_chunk_ns is None:
            self.first_generated_chunk_ns = offset_ns
        self.content_chars += len(content)
        self.thinking_chars += len(thinking)
        self.events.append({"arrival_offset_ns": offset_ns, "response": sanitize_response(obj)})
        if obj.get("error") is not None:
            self.error = str(obj["error"])
        if obj.get("done") is True:
            self.final = sanitize_response(obj)

    def result(self):
        return {
            "first_generated_chunk_ns": self.first_generated_chunk_ns,
            "first_visible_content_ns": self.first_visible_content_ns,
            "first_thinking_chunk_ns": self.first_thinking_chunk_ns,
            "thinking_chars": self.thinking_chars,
            "content_chars": self.content_chars,
            "events": self.events,
            "final_response": self.final,
            "server_metrics": {key: (self.final or {}).get(key) for key in METRICS},
        }


class HTTPTransport:
    def __init__(self, base, timeout=420.0):
        parsed = urlsplit(base)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError("--base must be an http(s) URL")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("--base must not contain credentials, query, or fragment")
        self.parsed = parsed
        self.timeout = timeout

    def request(self, method, endpoint, payload=None, streaming=False):
        """Fresh HTTP connection each time; includes connect/send/receive in wall time."""
        body = encoded(payload) if payload is not None else None
        cls = http.client.HTTPSConnection if self.parsed.scheme == "https" else http.client.HTTPConnection
        connection = cls(self.parsed.hostname, self.parsed.port, timeout=self.timeout)
        record = {
            "started_at_utc": utc_now(), "method": method, "endpoint": endpoint,
            "streaming": streaming, "payload": payload,
            "payload_sha256": digest(payload) if payload is not None else None,
            "status": "ERROR", "http_status": None, "response_headers_ns": None,
        }
        observations = StreamObservations()
        response_obj = None
        start = time.perf_counter_ns()
        try:
            connection.request(method, self.parsed.path.rstrip("/") + endpoint,
                               body=body, headers={"Content-Type": "application/json"})
            response = connection.getresponse()
            record["response_headers_ns"] = time.perf_counter_ns() - start
            record["http_status"] = response.status
            record["content_type"] = response.getheader("Content-Type")
            if response.status < 200 or response.status >= 300:
                raw = response.read()
                record["error"] = "HTTP_STATUS_" + str(response.status)
                try:
                    parsed_error = json.loads(raw)
                    record["error_response"] = sanitize_response(parsed_error) if isinstance(parsed_error, dict) else None
                except (ValueError, UnicodeDecodeError):
                    record["error_body_sha256"] = hashlib.sha256(raw).hexdigest()
                    record["error_body_bytes"] = len(raw)
            elif streaming:
                while True:
                    # readline returns each flushed NDJSON line; no 512-byte iter_lines buffer.
                    raw_line = response.readline()
                    arrival_ns = time.perf_counter_ns() - start
                    if not raw_line:
                        break
                    if not raw_line.strip():
                        continue
                    obj = json.loads(raw_line)
                    if not isinstance(obj, dict):
                        raise ValueError("Stream event is not a JSON object")
                    observations.observe(obj, arrival_ns)
                    if observations.error is not None or observations.final is not None:
                        break
                if observations.error is not None:
                    record["error"] = "STREAM_API_ERROR"
                elif observations.final is None:
                    record["error"] = "INCOMPLETE_STREAM_NO_DONE"
                elif observations.first_generated_chunk_ns is None:
                    record["status"] = "INVALID"
                    record["error"] = "NO_GENERATED_CHUNK"
                else:
                    record["status"] = "COMPLETE"
            else:
                raw = response.read()
                response_obj = json.loads(raw)
                if not isinstance(response_obj, dict):
                    raise ValueError("Response is not a JSON object")
                if response_obj.get("error") is not None:
                    record["error"] = "API_ERROR"
                else:
                    record["status"] = "COMPLETE"
                record["response"] = sanitize_response(response_obj)
        except (OSError, ValueError, http.client.HTTPException) as exc:
            record["status"] = "ERROR"
            record["error"] = type(exc).__name__
        finally:
            record["client_request_wall_ns"] = time.perf_counter_ns() - start
            connection.close()
        if streaming:
            record.update(observations.result())
        elif response_obj is not None:
            record["server_metrics"] = {key: response_obj.get(key) for key in METRICS}
        return record, response_obj


def build_prompts():
    short = "Reply with exactly READY."
    records = [f"Record {i:03d}: item {i % 17}, count {(i * 7) % 101}, status stored."
               for i in range(256)]
    long = ("The following is synthetic benchmark input. Do not summarize it.\n" +
            "\n".join(records) + "\nReply with exactly READY.")
    return {"short": short, "long": long}


def measured_payload(model, prompt, options):
    return {"model": model, "messages": [{"role": "user", "content": prompt}],
            "options": dict(options), "think": False, "stream": True, "keep_alive": "5m"}


def selected_tag(tags, model):
    aliases = {model, model + ":latest"} if ":" not in model else {model}
    for item in tags.get("models", []):
        if item.get("name") in aliases or item.get("model") in aliases:
            return {key: item.get(key) for key in ("name", "model", "digest", "size", "details")}
    raise ValueError("SELECTED_MODEL_NOT_INSTALLED")


def sanitized_ps(obj):
    return {"models": [{key: item.get(key) for key in
                        ("name", "model", "digest", "size", "size_vram", "context_length", "expires_at")}
                       for item in obj.get("models", [])]}


def check_loaded(ps, expected_digest, context_length, should_be_loaded):
    models = ps.get("models", [])
    if any(m.get("digest") != expected_digest for m in models):
        raise ValueError("OTHER_MODEL_ON_DEDICATED_ENDPOINT")
    matching = [m for m in models if m.get("digest") == expected_digest]
    if not should_be_loaded:
        return not matching
    if len(matching) != 1:
        return False
    item = matching[0]
    if item.get("context_length") != context_length:
        raise ValueError("LOADED_CONTEXT_MISMATCH")
    if not isinstance(item.get("size_vram"), (int, float)) or item["size_vram"] <= 0:
        raise ValueError("GPU_ALLOCATION_NOT_CONFIRMED")
    return True


def make_plan(repeats):
    plan = []
    for repeat in range(1, repeats + 1):
        order = ("short", "long") if repeat % 2 else ("long", "short")
        for prompt in order:
            for state in STATES:
                plan.append({"trial_id": f"r{repeat}-{prompt}-{state}", "repeat": repeat,
                             "prompt_length": prompt, "state": state})
    return plan


def stats(values):
    values = [x for x in values if isinstance(x, (int, float)) and not isinstance(x, bool)]
    return {"n": len(values), "median": statistics.median(values) if values else None,
            "min": min(values) if values else None, "max": max(values) if values else None}


def summarize(rows, plan):
    measurements = [row for row in rows if row.get("kind") == "measurement"]
    groups = []
    for prompt in ("short", "long"):
        for state in STATES:
            selected = [row for row in measurements if row["prompt_length"] == prompt and row["state"] == state]
            valid = [row for row in selected if row.get("status") == "COMPLETE" and row.get("preconditions_verified")
                     and row.get("postconditions_verified") and row.get("first_generated_chunk_ns") is not None]
            group = {"prompt_length": prompt, "state": state, "recorded": len(selected),
                     "planned": sum(p["prompt_length"] == prompt and p["state"] == state for p in plan),
                     "valid": len(valid), "skipped": sum(r.get("status") == "SKIP" for r in selected),
                     "errors_or_invalid": len(selected) - len(valid) - sum(r.get("status") == "SKIP" for r in selected)}
            for field in ("first_generated_chunk_ns", "first_visible_content_ns", "first_thinking_chunk_ns", "client_request_wall_ns"):
                group[field.removesuffix("_ns") + "_s"] = stats(
                    [row[field] / 1_000_000_000 for row in valid if row.get(field) is not None])
            for field in METRICS:
                values = [row.get("server_metrics", {}).get(field) for row in valid]
                name = "server_" + field
                if field.endswith("duration"):
                    name += "_s"
                    values = [x / 1_000_000_000 if isinstance(x, (int, float)) else None for x in values]
                group[name] = stats(values)
            groups.append(group)
    trial_ids = [row.get("trial_id") for row in measurements]
    valid_count = sum(group["valid"] for group in groups)
    all_once = len(trial_ids) == len(set(trial_ids)) and set(trial_ids) == {p["trial_id"] for p in plan}
    return {"protocol_version": PROTOCOL_VERSION, "planned_measurements": len(plan),
            "recorded_measurements": len(measurements), "valid_measurements": valid_count,
            "all_planned_trials_recorded_once": all_once,
            "experiment_status": "COMPLETE" if valid_count == len(plan) and all_once else "PARTIAL",
            "groups": groups,
            "limitations": ["Client-observed first generated stream fragment; not an internal GPU token timestamp.",
                            "Model-cold does not mean OS page cache or disk-cold; OS cache was not flushed.",
                            "An isolated endpoint does not establish exclusive GPU use; see external reservation/telemetry evidence.",
                            "Missing cache token counts remain null; repeated prompt alone does not prove a cache hit.",
                            "A small repeated sample is descriptive, not a stable tail-latency estimate."]}


class Probe:
    def __init__(self, client, out, model, options, repeats, prep_timeout=30, expected_digest=None):
        self.client, self.out, self.model, self.options = client, out, model, options
        self.prep_timeout = prep_timeout
        self.plan = make_plan(repeats)
        self.rows = []
        self.request_number = 0
        self.expected_digest = None
        self.required_digest = expected_digest
        self.metadata = {"protocol_version": PROTOCOL_VERSION, "created_at_utc": utc_now(),
                         "model_requested": model, "expected_model_digest": expected_digest,
                         "options": options, "think": False,
                         "keep_alive": "5m", "repeats": repeats, "plan": self.plan,
                         "long_prompt_synthetic_records": 256,
                         "client_timing": "perf_counter_ns, immediately before HTTP request through final done event",
                         "cold_definition": "model unloaded; OS/disk cache uncontrolled",
                         "network": "fresh connection for every call; includes connect/send/receive",
                         "cache_metric_missing": None}

    def save_row(self, row):
        self.rows.append(row)
        with (self.out / "requests.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            handle.flush()

    def call(self, kind, purpose, method, endpoint, payload=None, streaming=False, save=True):
        self.request_number += 1
        request_id = f"request-{self.request_number:04d}"
        row, obj = self.client.request(method, endpoint, payload, streaming)
        row.update({"request_id": request_id, "kind": kind, "purpose": purpose})
        if endpoint == "/api/ps" and isinstance(obj, dict):
            row["response"] = sanitized_ps(obj)
        if save:
            self.save_row(row)
        return row, obj

    def require_json(self, purpose, method, endpoint, payload=None):
        row, obj = self.call("inspection", purpose, method, endpoint, payload)
        if row["status"] != "COMPLETE" or not isinstance(obj, dict):
            raise ValueError("INSPECTION_FAILED:" + purpose)
        return row, obj

    def inspect_state(self, purpose, loaded):
        deadline = time.monotonic() + self.prep_timeout
        while True:
            row, obj = self.require_json(purpose, "GET", "/api/ps")
            if check_loaded(obj, self.expected_digest, self.options["num_ctx"], loaded):
                return {"request_id": row["request_id"], "state": sanitized_ps(obj)}
            if time.monotonic() >= deadline:
                raise ValueError("MODEL_STATE_TIMEOUT:" + purpose)
            time.sleep(0.2)

    def prepare_call(self, purpose, keep_alive):
        payload = {"model": self.model, "stream": False, "keep_alive": keep_alive,
                   "options": dict(self.options), "think": False}
        row, obj = self.call("preparation", purpose, "POST", "/api/generate", payload)
        if row["status"] != "COMPLETE" or not obj or obj.get("done") is not True:
            raise ValueError("PREPARATION_FAILED:" + purpose)

    def preflight(self):
        _, version = self.require_json("runtime_version", "GET", "/api/version")
        self.metadata["ollama_version"] = version.get("version")
        _, tags = self.require_json("selected_model_inventory", "GET", "/api/tags")
        tag = selected_tag(tags, self.model)
        self.metadata["selected_model"] = tag
        if not tag.get("digest"):
            raise ValueError("MODEL_DIGEST_MISSING")
        if self.required_digest is not None and tag["digest"] != self.required_digest:
            raise ValueError("EXPECTED_MODEL_DIGEST_MISMATCH")
        self.expected_digest = tag["digest"]
        _, show = self.require_json("selected_model_metadata", "POST", "/api/show", {"model": self.model})
        self.metadata.update({"ollama_version": version.get("version"), "selected_model": tag,
                              "model_details": show.get("details"), "capabilities": show.get("capabilities"),
                              "thinking_metadata": show.get("thinking"),
                              "template_sha256": hashlib.sha256(show.get("template", "").encode()).hexdigest(),
                              "parameters_sha256": hashlib.sha256(show.get("parameters", "").encode()).hexdigest()})
        # Do not unload another caller's model, even on an accidentally wrong endpoint.
        _, current = self.require_json("initial_endpoint_state", "GET", "/api/ps")
        if any(m.get("digest") != self.expected_digest for m in current.get("models", [])):
            raise ValueError("OTHER_MODEL_ON_DEDICATED_ENDPOINT")

    def execute_trial(self, trial, payload, seed_row):
        before = None
        try:
            state = trial["state"]
            if state in ("model_cold", "model_warm_fresh_prompt"):
                self.prepare_call(trial["trial_id"] + ":unload", 0)
                before = self.inspect_state(trial["trial_id"] + ":unloaded", False)
                if state == "model_warm_fresh_prompt":
                    self.prepare_call(trial["trial_id"] + ":empty_preload", "5m")
                    before = self.inspect_state(trial["trial_id"] + ":preloaded", True)
            else:
                if not seed_row or seed_row.get("status") != "COMPLETE" or not seed_row.get("postconditions_verified"):
                    raise ValueError("REPEATED_PROMPT_SEED_FAILED")
                if seed_row["payload_sha256"] != digest(payload):
                    raise ValueError("REPEATED_PROMPT_PAYLOAD_MISMATCH")
                before = self.inspect_state(trial["trial_id"] + ":still_loaded", True)
            row, _ = self.call("measurement", trial["trial_id"], "POST", "/api/chat", payload, True, save=False)
            row.update(trial)
            row["preconditions_verified"] = True
            row["ps_before"] = before
            row["model_digest"] = self.expected_digest
            row["seed_request_id"] = seed_row["request_id"] if state == "model_warm_repeated_prompt" else None
            row["postconditions_verified"] = False
            try:
                row["ps_after"] = self.inspect_state(trial["trial_id"] + ":after", True)
                row["postconditions_verified"] = True
            except ValueError as exc:
                row["postcondition_error"] = str(exc)
                if row["status"] == "COMPLETE":
                    row["status"] = "INVALID"
            self.save_row(row)
            return row
        except ValueError as exc:
            row = {**trial, "kind": "measurement", "status": "SKIP", "reason": str(exc),
                   "preconditions_verified": False, "postconditions_verified": False,
                   "payload": payload, "payload_sha256": digest(payload), "ps_before": before}
            self.save_row(row)
            return row

    def run(self):
        prompts = build_prompts()
        payloads = {label: measured_payload(self.model, prompt, self.options) for label, prompt in prompts.items()}
        (self.out / "prompts.json").write_text(json.dumps(payloads, indent=2, ensure_ascii=False) + "\n")
        preflight_error = None
        try:
            self.preflight()
        except ValueError as exc:
            preflight_error = str(exc)
        self.metadata["preflight_status"] = "FAIL" if preflight_error else "PASS"
        self.metadata["preflight_error"] = preflight_error
        (self.out / "metadata.json").write_text(json.dumps(self.metadata, indent=2, ensure_ascii=False) + "\n")
        seed_row = None
        for trial in self.plan:
            if preflight_error:
                self.save_row({**trial, "kind": "measurement", "status": "SKIP",
                               "reason": preflight_error, "preconditions_verified": False,
                               "postconditions_verified": False})
                continue
            if trial["state"] == "model_cold":
                seed_row = None
            row = self.execute_trial(trial, payloads[trial["prompt_length"]], seed_row)
            if trial["state"] == "model_warm_fresh_prompt":
                seed_row = row
            print(json.dumps({"trial": trial["trial_id"], "status": row["status"],
                              "first_generated_chunk_ns": row.get("first_generated_chunk_ns"),
                              "prompt_eval_count": row.get("server_metrics", {}).get("prompt_eval_count"),
                              "prompt_eval_cached_count": row.get("server_metrics", {}).get("prompt_eval_cached_count")}), flush=True)
        summary = summarize(self.rows, self.plan)
        (self.out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
        files = ("metadata.json", "prompts.json", "requests.jsonl", "summary.json")
        (self.out / "SHA256SUMS").write_text("".join(
            hashlib.sha256((self.out / name).read_bytes()).hexdigest() + "  " + name + "\n" for name in files))
        return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="Dedicated Ollama base URL; never inferred")
    parser.add_argument("--model", required=True)
    parser.add_argument("--expected-digest", help="Optional immutable model digest; mismatches are skipped before inference")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--options-json", default="{}", help="JSON object of exact option overrides, recorded in every payload")
    parser.add_argument("--timeout", type=float, default=420, help="Per-HTTP-call timeout in seconds")
    args = parser.parse_args(argv)
    if args.repeats < 1 or args.timeout <= 0:
        parser.error("repeats and timeout must be positive")
    if args.expected_digest is not None and (len(args.expected_digest) != 64 or
            any(c not in "0123456789abcdef" for c in args.expected_digest)):
        parser.error("--expected-digest must be a lowercase 64-character SHA-256")
    overrides = json.loads(args.options_json)
    if not isinstance(overrides, dict):
        parser.error("--options-json must be a JSON object")
    options = DEFAULT_OPTIONS | overrides
    if not isinstance(options["num_ctx"], int) or options["num_ctx"] < 1:
        parser.error("num_ctx must be a positive integer")
    if not isinstance(options["num_predict"], int) or options["num_predict"] < 1:
        parser.error("num_predict must be a positive integer")
    args.out.mkdir(parents=True, exist_ok=True)
    if any((args.out / name).exists() for name in ("metadata.json", "prompts.json", "requests.jsonl", "summary.json", "SHA256SUMS")):
        parser.error("output artifacts already exist; use a new directory to preserve the prior run")
    client = HTTPTransport(args.base, args.timeout)
    probe = Probe(client, args.out, args.model, options, args.repeats, expected_digest=args.expected_digest)
    probe.metadata["endpoint_base"] = args.base
    probe.metadata["http_timeout_s"] = args.timeout
    summary = probe.run()
    print(json.dumps({"experiment_status": summary["experiment_status"],
                      "valid_measurements": summary["valid_measurements"],
                      "planned_measurements": summary["planned_measurements"]}), flush=True)
    return 0 if summary["experiment_status"] == "COMPLETE" else 2


if __name__ == "__main__":
    raise SystemExit(main())
