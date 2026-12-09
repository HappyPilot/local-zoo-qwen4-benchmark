#!/usr/bin/env python3
"""Extract recorded request timings for the frozen December 8 final selection.

No inference, throughput inversion, cache inference, or TTFT estimation occurs.
From this release directory:
  python3 -B extract_historical_timings.py --archive-root /path/to/original-archive --output-dir .
  python3 -B -m unittest -v test_extract_historical_timings.py

The archive must contain the original source-relative JSONL files with the
hashes in the December 8 source manifest. They are not all redistributed.
Use --help to override the frozen input paths. Python 3.10+, standard library
only. Runtime is linear in source bytes and trace entries; memory holds the
selected source records. No original archive or old release file is modified.
"""

import argparse
from collections import Counter, defaultdict
import csv
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
import statistics


SCHEMA_VERSION = 1
NUMERIC_TRACE_FIELDS = (
    "prompt_eval_count", "prompt_eval_duration_ns", "eval_count",
    "eval_duration_ns", "load_duration_ns", "wall_s",
)
OPTIONAL_RAW_KEYS = {
    "server_total_duration_ns": ("total_duration_ns", "total_duration"),
    "cached_prompt_tokens": ("cached_prompt_tokens", "prompt_cached_tokens"),
}
REQUEST_METRICS = (
    "prompt_eval_count", "prompt_eval_duration_s", "eval_count",
    "eval_duration_s", "client_request_wall_s", "load_duration_s",
    "server_total_duration_s", "cached_prompt_tokens", "ttft_s",
)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_jsonl(path):
    return [(number, json.loads(line))
            for number, line in enumerate(path.read_text().splitlines(), 1)
            if line.strip()]


def numeric(value, label):
    """Keep absent fields null; reject booleans, negative and nonfinite data."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Invalid numeric field {label}: {value!r}")
    if value < 0 or not math.isfinite(value):
        raise ValueError(f"Invalid numeric field {label}: {value!r}")
    return value


def ns_to_s(value):
    return None if value is None else value / 1_000_000_000


def recorded_optional(entry, names):
    present = [(name, numeric(entry[name], name))
               for name in names if name in entry]
    nonnull = [(name, value) for name, value in present if value is not None]
    if len({value for _, value in nonnull}) > 1:
        raise ValueError(f"Conflicting explicitly recorded fields: {present}")
    return nonnull[0] if nonnull else (None, None)


def complete_sum(values):
    """An unobserved or partially observed total is unknown, never zero."""
    values = list(values)
    if not values or any(value is None for value in values):
        return None
    if all(isinstance(value, int) for value in values):
        return sum(values)
    return float(sum((Decimal(str(v)) for v in values), Decimal(0)))


def stats(values):
    values = list(values)
    recorded = [value for value in values if value is not None]
    middle = statistics.median(Decimal(str(v)) for v in recorded) if recorded else None
    median = (int(middle) if middle == middle.to_integral_value() else float(middle)) if middle is not None else None
    return {
        "recorded": len(recorded),
        "missing": len(values) - len(recorded),
        "median": median,
        "sum_recorded": complete_sum(recorded),
    }


def load_sources(archive_root, sources, source_manifest):
    """Validate source bytes before reading; source names stay relative."""
    archive_root = archive_root.resolve()
    loaded, provenance = {}, {}
    for source in sorted(sources):
        relative = Path(source)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"Non-relative archive source: {source}")
        path = (archive_root / relative).resolve()
        if not path.is_relative_to(archive_root):
            raise ValueError(f"Archive source escapes root: {source}")
        data = path.read_bytes()
        digest = sha256(data)
        expected = source_manifest.get(source)
        if expected is None or digest != expected["sha256"]:
            raise ValueError(f"Frozen source hash mismatch: {source}")
        if expected.get("bytes", len(data)) != len(data):
            raise ValueError(f"Frozen source size mismatch: {source}")
        loaded[source] = read_jsonl(path)
        provenance[source] = {"sha256": digest, "bytes": len(data)}
    return loaded, provenance


def extract(final_rows, profiles, source_rows, provenance):
    """Match the published selection, including recovery and N/A records."""
    indexes = {}
    for source, numbered in source_rows.items():
        index = defaultdict(list)
        for line_number, row in numbered:
            if row.get("type") != "case":
                continue
            index[row.get("model"), row.get("id")].append((line_number, row))
        indexes[source] = index

    requests, cases, seen = [], [], set()
    for public_line, selected in final_rows:
        profile, case_id = selected["profile"], selected["id"]
        identity = profile, case_id
        if identity in seen:
            raise ValueError(f"Duplicate published case: {identity}")
        seen.add(identity)
        source = selected["source"]
        model = profiles[profile]["model_id"]
        digest = profiles[profile]["digest"]
        candidates = indexes[source].get((model, case_id), [])
        candidates = [(line, row) for line, row in candidates
                      if row.get("status") == selected["status"]
                      and row.get("final") == selected.get("final")]
        if len(candidates) != 1:
            raise ValueError(f"Expected exactly one selected source record: {identity}, {source}, found {len(candidates)}")
        source_line, raw = candidates[0]
        if raw.get("category") != selected["category"]:
            raise ValueError(f"Category mismatch: {identity}")
        raw_trace = raw.get("trace", [])
        if [x for x in raw_trace if "tool" in x] != selected.get("trace", []):
            raise ValueError(f"Tool trace mismatch: {identity}")
        for field in ("wall_s", "generated_tokens", "prompt_tokens"):
            if raw.get(field) != selected.get(field):
                raise ValueError(f"Published/source aggregate mismatch: {identity}, {field}")

        base = {
            "profile": profile, "id": case_id,
            "category": selected["category"], "status": selected["status"],
            "model_id": model, "model_digest": digest,
            "source": source, "source_line": source_line,
            "source_sha256": provenance[source]["sha256"],
            "public_record_line": public_line,
        }
        per_case = []
        for trace_index, entry in enumerate(raw_trace):
            if "tool" in entry:
                continue
            if not any(key in entry for key in NUMERIC_TRACE_FIELDS):
                raise ValueError(f"Unknown non-tool trace schema: {identity}, entry {trace_index}")
            if selected["status"] == "NOT_APPLICABLE":
                raise ValueError(f"Unexpected model request for N/A case: {identity}")
            values = {key: numeric(entry.get(key), key) for key in NUMERIC_TRACE_FIELDS}
            total_field, total_ns = recorded_optional(entry, OPTIONAL_RAW_KEYS["server_total_duration_ns"])
            cached_field, cached = recorded_optional(entry, OPTIONAL_RAW_KEYS["cached_prompt_tokens"])
            request = dict(base,
                request_index=len(per_case) + 1,
                source_trace_index=trace_index,
                prompt_eval_count=values["prompt_eval_count"],
                prompt_eval_duration_ns=values["prompt_eval_duration_ns"],
                prompt_eval_duration_s=ns_to_s(values["prompt_eval_duration_ns"]),
                eval_count=values["eval_count"],
                eval_duration_ns=values["eval_duration_ns"],
                eval_duration_s=ns_to_s(values["eval_duration_ns"]),
                client_request_wall_s=values["wall_s"],
                load_duration_ns=values["load_duration_ns"],
                load_duration_s=ns_to_s(values["load_duration_ns"]),
                server_total_duration_ns=total_ns,
                server_total_duration_s=ns_to_s(total_ns),
                server_total_duration_source_field=total_field,
                cached_prompt_tokens=cached,
                cached_prompt_tokens_source_field=cached_field,
                ttft_s=None,
                done_reason=entry.get("done_reason"),
            )
            requests.append(request)
            per_case.append(request)

        aggregate_fields = {
            "sum_prompt_eval_count": "prompt_eval_count",
            "sum_prompt_eval_duration_ns": "prompt_eval_duration_ns",
            "sum_eval_count": "eval_count",
            "sum_eval_duration_ns": "eval_duration_ns",
            "sum_client_request_wall_s": "client_request_wall_s",
            "sum_load_duration_ns": "load_duration_ns",
            "sum_server_total_duration_ns": "server_total_duration_ns",
            "sum_cached_prompt_tokens": "cached_prompt_tokens",
        }
        case = dict(base,
            case_wall_s=numeric(selected.get("wall_s"), "case_wall_s"),
            model_request_count=len(per_case),
            tool_trace_count=sum("tool" in item for item in raw_trace),
            measurement_status=("NOT_APPLICABLE" if selected["status"] == "NOT_APPLICABLE"
                                else "AVAILABLE" if per_case else "NO_REQUEST_TRACE"),
            context_override=bool(raw.get("context_override", False)),
            recorded_effective_context=raw.get("effective_context"),
            has_excluded_initial_context_attempt="initial_context_attempt" in raw,
            final_sha256=sha256(raw["final"].encode()) if isinstance(raw.get("final"), str) else None,
            ttft_s=None,
            **{out: complete_sum(request[field] for request in per_case)
               for out, field in aggregate_fields.items()},
        )
        for summed, original in (("sum_prompt_eval_count", "prompt_tokens"),
                                 ("sum_eval_count", "generated_tokens")):
            if case[summed] is not None and raw.get(original) != case[summed]:
                raise ValueError(f"Request/count reconciliation mismatch: {identity}, {original}")
        cases.append(case)
    return requests, cases


def summarize(requests, cases):
    by_request, by_case = defaultdict(list), defaultdict(list)
    for request in requests:
        by_request[request["profile"]].append(request)
    for case in cases:
        by_case[case["profile"]].append(case)
    results = []
    for profile, records in by_case.items():
        scored = [case for case in records if case["status"] in ("PASS", "FAIL")]
        reqs = by_request[profile]
        results.append({
            "profile": profile,
            "terminal_case_count": len(records),
            "scored_case_count": len(scored),
            "not_applicable_case_count": sum(case["status"] == "NOT_APPLICABLE" for case in records),
            "cases_with_request_traces": sum(case["model_request_count"] > 0 for case in records),
            "scored_cases_without_request_traces": sum(case["model_request_count"] == 0 for case in scored),
            "request_count": len(reqs),
            "request_metrics": {field: stats(row[field] for row in reqs) for field in REQUEST_METRICS},
            "scored_case_metrics": {
                "case_wall_s": stats(row["case_wall_s"] for row in scored),
                "model_request_count": stats(row["model_request_count"] for row in scored),
                "sum_client_request_wall_s": stats(row["sum_client_request_wall_s"] for row in scored),
                "sum_prompt_eval_count": stats(row["sum_prompt_eval_count"] for row in scored),
                "sum_prompt_eval_duration_ns": stats(row["sum_prompt_eval_duration_ns"] for row in scored),
            },
        })
    return {
        "schema_version": SCHEMA_VERSION,
        "scope": "Only the final records selected in the frozen December 8 release; no new inference.",
        "case_count": len(cases),
        "request_count": len(requests),
        "case_status_counts": dict(Counter(case["status"] for case in cases)),
        "notes": [
            "Requests are model calls, not cases or tool calls. Multi-turn cases contribute multiple requests.",
            "Prompt and generation counts/durations are copied from recorded trace fields; no throughput inversion is used.",
            "Dory adapter maps usage.prompt_tokens to prompt_eval_count and timings.prompt_ms to nanoseconds; these are provider-reported metrics, not independent tokenizer/cache measurements.",
            "Client request wall_s was recorded to 4 decimal places; case wall_s to 3. Neither is server total_duration or TTFT.",
            "Absent server total_duration and cached-token counts remain null. Missing metrics are not zero.",
            "Historical task requests were non-streaming. Per-request TTFT is null; separate READY probes are excluded.",
            "Superseded missing/error attempts, nested initial_context_attempt records, metadata, summary and probe rows are excluded.",
            "Case wall time is preserved independently from the sum of model-request wall times; their boundaries differ.",
            "Per-profile request medians weight model requests, not cases. They are workload diagnostics, not matched-prompt latency benchmarks.",
        ],
        "profiles": results,
    }


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n" for row in rows))


def main():
    default_release = Path(__file__).resolve().parent.parent / "20261208-p0-p2"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-root", type=Path, required=True, help="Read-only archive containing source-relative JSONL paths")
    parser.add_argument("--final-records", type=Path, default=default_release / "case_records.jsonl")
    parser.add_argument("--profiles", type=Path, default=default_release / "profiles.json")
    parser.add_argument("--source-manifest", type=Path, default=default_release / "source-manifest.json")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--expect-cases", type=int, default=3400)
    parser.add_argument("--expect-profiles", type=int, default=17)
    args = parser.parse_args()
    final_rows = read_jsonl(args.final_records)
    profiles = json.loads(args.profiles.read_text())
    manifest = json.loads(args.source_manifest.read_text())
    if len(final_rows) != args.expect_cases or len({row["profile"] for _, row in final_rows}) != args.expect_profiles:
        raise ValueError("Unexpected final-selection coverage")
    sources = {row["source"] for _, row in final_rows}
    loaded, provenance = load_sources(args.archive_root, sources, manifest)
    requests, cases = extract(final_rows, profiles, loaded, provenance)
    summary = summarize(requests, cases)
    proof = {
        "schema_version": SCHEMA_VERSION,
        "selection_policy": "Exact source + model_id + case_id + status + final; category/tool trace/count/wall reconciliation; no reselection or regrading.",
        "input_sha256": {
            "case_records.jsonl": sha256(args.final_records.read_bytes()),
            "profiles.json": sha256(args.profiles.read_bytes()),
            "source-manifest.json": sha256(args.source_manifest.read_bytes()),
        },
        "sources": provenance,
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_jsonl(args.output_dir / "historical_request_timings.jsonl", requests)
    write_jsonl(args.output_dir / "historical_case_timings.jsonl", cases)
    for name, obj in (("historical_timing_summary.json", summary), ("historical_timing_provenance.json", proof)):
        (args.output_dir / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    table = []
    for row in summary["profiles"]:
        record = {key: value for key, value in row.items() if not key.endswith("metrics")}
        for field, metric in row["request_metrics"].items():
            for statistic in ("recorded", "missing", "median"):
                record[field + "_" + statistic] = metric[statistic]
        record["median_scored_case_wall_s"] = row["scored_case_metrics"]["case_wall_s"]["median"]
        table.append(record)
    with (args.output_dir / "historical_timing_summary.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(table[0]))
        writer.writeheader()
        writer.writerows(table)
    print(json.dumps({"status": "HISTORICAL_EXTRACTION_PASS", "cases": len(cases), "requests": len(requests), "profiles": len(summary["profiles"]), "sources": len(provenance)}, sort_keys=True))


if __name__ == "__main__":
    main()
