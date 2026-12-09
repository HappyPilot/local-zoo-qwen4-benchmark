#!/usr/bin/env python3
"""Run only the revised cases using the frozen release grader and request settings."""
import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import pathlib
import time

CASE_SHA256 = "c134a5190234a90e27ed33921a3b030f8675bedc84e2a3f1b10126184418b1c9"
GRADER_SHA256 = "613155c8f7db323b892413535e5f74db718126703c9088b992c6f7b974289b59"
PROFILES_SHA256 = "8bd72c9ca057604f230d6d05f5cb001f5600f15b056457e4cd15156e51fb7936"
CASE_IDS = ("reason-04", "reason-05", "reason-09", "reason-10",
            "reason-14", "reason-15", "reason-19", "reason-20")

def dump(path, row):
    with path.open("a") as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())

def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def sanitized(value):
    """Copy nested request/response data without publishing raw thinking text."""
    if isinstance(value, dict):
        result = {}
        for key, child in value.items():
            if key == "thinking":
                result["thinking_chars"] = len(child or "")
            else:
                result[key] = sanitized(child)
        return result
    if isinstance(value, list):
        return [sanitized(child) for child in value]
    return value

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--profiles", type=pathlib.Path, required=True)
    ap.add_argument("--cases", type=pathlib.Path, required=True)
    ap.add_argument("--grader", type=pathlib.Path, required=True)
    ap.add_argument("--out", type=pathlib.Path, required=True)
    a = ap.parse_args()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    if a.out.exists():
        raise SystemExit("Refusing to replace an existing run")

    # Pin before importing the grader or sending requests. A recorded hash alone
    # would not prevent an unrelated input from being mislabeled as this release.
    input_hashes = {}
    for label, path, expected in (
        ("cases", a.cases, CASE_SHA256),
        ("grader", a.grader, GRADER_SHA256),
        ("profiles", a.profiles, PROFILES_SHA256),
    ):
        observed = hashlib.sha256(path.read_bytes()).hexdigest()
        input_hashes[label] = observed
        if observed != expected:
            dump(a.out, {"type": "skipped", "profile": a.profile,
                         "reason": "Input pin mismatch", "input": label,
                         "expected_sha256": expected, "observed_sha256": observed,
                         "utc": utc()})
            return
    pins = json.loads(a.profiles.read_text())
    if a.profile not in pins:
        dump(a.out, {"type": "skipped", "profile": a.profile,
                     "reason": "Unknown original profile", "utc": utc()})
        return
    pin = pins[a.profile]
    cases = json.loads(a.cases.read_text())
    if tuple(c["id"] for c in cases) != CASE_IDS or any(c["category"] != "reason" for c in cases):
        raise ValueError("Pinned corrected subset has unexpected identities or categories")

    spec = importlib.util.spec_from_file_location("frozen_grader", a.grader)
    e = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(e)
    e.BASE = a.base
    preflight_start = time.perf_counter_ns()
    try:
        version = e.request("/api/version")
        tags = {x["name"]: x for x in e.request("/api/tags").get("models", [])}
    except Exception as exc:
        dump(a.out, {"type": "preflight_error", "profile": a.profile,
                     "error_type": type(exc).__name__, "error": str(exc),
                     "client_preflight_wall_s": (time.perf_counter_ns() - preflight_start) / 1e9,
                     "utc": utc()})
        dump(a.out, {"type": "finished", "status": "INCOMPLETE_INFRA_ERROR",
                     "planned": len(cases), "attempted": 0,
                     "unattempted_ids": list(CASE_IDS), "utc": utc()})
        return
    tag = tags.get(pin["model_id"])
    if (version.get("version") != pin["runtime"].get("version")
            or not tag or tag.get("digest") != pin["digest"]):
        dump(a.out, {"type": "skipped", "profile": a.profile,
                     "reason": "Runtime or exact model digest mismatch",
                     "runtime": version, "expected_runtime": pin["runtime"],
                     "expected_digest": pin["digest"],
                     "observed_digest": tag.get("digest") if tag else None,
                     "utc": utc()})
        return
    dump(a.out, {"type": "metadata", "profile": a.profile,
                 "model": pin["model_id"], "runtime": version, "digest": tag["digest"],
                 "utc": utc(), "case_sha256": input_hashes["cases"],
                 "grader_sha256": input_hashes["grader"],
                 "profiles_sha256": input_hashes["profiles"],
                 "planned": len(cases),
                 "scope": "corrected-eight-case-rerun; not a full-suite result",
                 "settings": {"temperature": 0, "seed": 42, "num_ctx": 8192,
                              "num_predict": 1536, "stream": False,
                              "keep_alive": "15s", "thinking": "native default"}})
    request = e.request
    captures = []

    def captured(path, payload=None, timeout=420):
        if path != "/api/chat":
            return request(path, payload, timeout)
        # The frozen grader may append assistant/tool messages after this call.
        # Snapshot now so the recorded request and its hash cannot change later.
        snapshot = json.loads(json.dumps(payload))
        record = {
            "payload": sanitized(snapshot),
            "payload_sha256": hashlib.sha256(
                json.dumps(snapshot, sort_keys=True).encode()).hexdigest(),
            "payload_hash_scope": "unsanitized_request_snapshot_before_send",
            "ttft_s": None, "ttft_status": "UNKNOWN_NON_STREAMING",
            "prompt_eval_count": None, "prompt_eval_cached_count": None,
            "prompt_eval_duration_ns": None, "server_total_duration_ns": None,
            "response": None,
        }
        start = time.perf_counter_ns()
        try:
            response = request(path, payload, timeout)
        except Exception as exc:
            record.update(client_request_wall_s=(time.perf_counter_ns() - start) / 1e9,
                          request_error_type=type(exc).__name__, request_error=str(exc))
            captures.append(record)
            raise
        record.update(
            client_request_wall_s=(time.perf_counter_ns() - start) / 1e9,
            response=sanitized(response),
            prompt_eval_count=response.get("prompt_eval_count"),
            prompt_eval_cached_count=response.get("prompt_eval_cached_count"),
            prompt_eval_duration_ns=response.get("prompt_eval_duration"),
            server_total_duration_ns=response.get("total_duration"),
        )
        captures.append(record)
        return response

    e.request = captured
    for index, case in enumerate(cases):
        captures.clear()
        row = e.run_case(pin["model_id"], case)
        row.update(type="case", profile=a.profile, model=pin["model_id"],
                   digest=pin["digest"], fixture_version="2.1", prompt=case["prompt"],
                   requests=list(captures), utc=utc())
        dump(a.out, row)
        print(json.dumps({k: row.get(k) for k in
                          ["profile", "id", "status", "final", "expected", "wall_s"]}),
              flush=True)
        if row["status"] == "ERROR":
            dump(a.out, {"type": "finished", "status": "INCOMPLETE_INFRA_ERROR",
                         "reason": "No automatic retry or silent replacement",
                         "planned": len(cases), "attempted": index + 1,
                         "unattempted_ids": [c["id"] for c in cases[index + 1:]],
                         "utc": utc()})
            return
    dump(a.out, {"type": "finished", "status": "COMPLETED",
                 "planned": len(cases), "attempted": len(cases),
                 "unattempted_ids": [], "utc": utc()})

if __name__ == "__main__":
    main()
