#!/usr/bin/env python3
"""Aggregate only corrected-case reruns; never compute a hybrid/full-v2.1 score.

Usage: python3 analyze_corrections.py
Requires availability.json and raw/corrected-cases/*.jsonl.
All original sources are read-only; outputs are confined to this new release.
"""
import argparse
import collections
import csv
import hashlib
import importlib.util
import json
from pathlib import Path

import build_dataset as dataset
import run_changed_cases as runner

HERE = Path(__file__).resolve().parent
STATUSES = ("PASS", "FAIL", "ERROR", "SKIPPED", "NOT_RUN")
SETTINGS = {"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 1536,
            "stream": False, "keep_alive": "15s", "thinking": "native default"}

def require(condition, reason):
    if not condition:
        raise ValueError(reason)

def read_jsonl(path):
    rows = []
    for number, line in enumerate(Path(path).read_text().splitlines(), 1):
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSONL in {Path(path).name}:{number}") from exc
    return rows

def verify_case(row, case, grade):
    require(row["category"] == case["category"], "Case category mismatch")
    require(row["expected"] == case["expected"], "Case answer-key mismatch")
    require(row["status"] in ("PASS", "FAIL", "ERROR"), "Invalid attempted-case status")
    evaluated = grade(case, row["trace"], row["final"])
    for key, value in evaluated.items():
        require(row.get(key) == value, "Scorer outcome mismatch: " + key)
    if row["status"] == "ERROR":
        require(bool(row.get("error")), "ERROR without infrastructure error evidence")
    else:
        require(not row.get("error"), "Scored result has infrastructure error")
        expected = "PASS" if evaluated["task_success"] else "FAIL"
        require(row["status"] == expected, "Scorer PASS/FAIL status mismatch")

def parse_run(source, rows, pins, cases, grade):
    """Accept one preserved attempt, including a clearly incomplete attempt."""
    require(bool(rows), "Empty raw run file: " + source)
    names = {r["profile"] for r in rows if "profile" in r}
    require(len(names) == 1, "Raw file must identify exactly one profile: " + source)
    name = names.pop()
    require(name in pins, "Unknown profile in raw run: " + name)
    pin = pins[name]
    for row in rows:
        require(row.get("type") in ("metadata", "case", "finished", "skipped", "preflight_error"),
                "Unknown raw record type: " + source)
    metadata = [r for r in rows if r["type"] == "metadata"]
    skipped = [r for r in rows if r["type"] == "skipped"]
    preflight = [r for r in rows if r["type"] == "preflight_error"]
    finishes = [r for r in rows if r["type"] == "finished"]
    raw_cases = [r for r in rows if r["type"] == "case"]
    require(len(metadata) <= 1 and len(skipped) <= 1 and len(preflight) <= 1
            and len(finishes) <= 1, "Duplicate run-control record")
    require(not finishes or rows[-1] is finishes[0], "Finish marker must be last")
    if skipped:
        require(not metadata and not preflight and not raw_cases and not finishes
                and len(rows) == 1, "Skipped run contains attempted results")
        require(bool(skipped[0].get("reason")), "Skipped run is missing its reason")
        if "expected_digest" in skipped[0]:
            require(skipped[0]["expected_digest"] == pin["digest"],
                    "Skip record expected digest mismatch")
        return name, {"source": source, "status": "SKIPPED",
                      "reason": skipped[0]["reason"], "cases": {}}
    if preflight:
        require(not metadata and not raw_cases, "Preflight failure contains attempted results")
        require(bool(preflight[0].get("error")), "Preflight error is missing evidence")
    else:
        require(len(metadata) == 1 and rows[0] is metadata[0],
                "Attempted run is missing initial metadata")
        meta = metadata[0]
        require(meta.get("model") == pin["model_id"] and meta.get("digest") == pin["digest"],
                "Exact model digest or model identifier mismatch")
        require(all(meta.get("runtime", {}).get(k) == v for k, v in pin["runtime"].items()),
                "Pinned runtime mismatch")
        require(meta.get("case_sha256") == runner.CASE_SHA256, "Source fixture hash mismatch")
        require(meta.get("grader_sha256") == runner.GRADER_SHA256, "Frozen grader hash mismatch")
        require(meta.get("profiles_sha256") == runner.PROFILES_SHA256, "Profile-source hash mismatch")
        require(meta.get("planned") == len(cases), "Planned changed-case count mismatch")
        require(meta.get("settings") == SETTINGS, "Historical request-setting mismatch")
    indexed = {}
    for row in raw_cases:
        cid = row["id"]
        require(cid in cases, "Unexpected corrected case ID")
        require(cid not in indexed, "Duplicate corrected case")
        require(row.get("model") == pin["model_id"] and row.get("digest") == pin["digest"],
                "Per-case exact model digest mismatch")
        require(row.get("fixture_version") == "2.1" and row.get("prompt") == cases[cid]["prompt"],
                "Corrected prompt or dataset version mismatch")
        verify_case(row, cases[cid], grade)
        indexed[cid] = row
    observed_order = tuple(r["id"] for r in raw_cases)
    require(observed_order == runner.CASE_IDS[:len(raw_cases)], "Corrected-case sequence mismatch")
    errors = [r for r in raw_cases if r["status"] == "ERROR"]
    require(len(errors) <= 1 and (not errors or raw_cases[-1] is errors[0]),
            "Run continued after infrastructure error")
    absent = [cid for cid in runner.CASE_IDS if cid not in indexed]
    if finishes:
        end = finishes[0]
        require(end.get("planned") == len(cases) and end.get("attempted") == len(raw_cases),
                "Finish marker attempted/planned count mismatch")
        require(end.get("unattempted_ids") == absent, "Finish marker missing-case mismatch")
        if end.get("status") == "COMPLETED":
            require(not absent and not errors and not preflight,
                    "Completed run contains missing/error cases")
            status, reason = "COMPLETED", ""
        elif end.get("status") == "INCOMPLETE_INFRA_ERROR":
            require(bool(errors or preflight), "Infrastructure termination without error evidence")
            status = "INCOMPLETE_INFRA_ERROR"
            reason = (preflight[0]["error"] if preflight else errors[0]["error"])
        else:
            raise ValueError("Unrecognized run terminal status")
    else:
        status = "INCOMPLETE_NO_FINISH_MARKER"
        reason = "Raw run has no terminal marker; missing cases were not observed."
    return name, {"source": source, "status": status, "reason": reason, "cases": indexed}

def analyze_data(pins, original_cases, original_records, revised_cases, availability, runs, grade):
    """Pure deterministic validation/aggregation for offline tests and CLI."""
    require(len(pins) == 17, "Expected 17 original configurations")
    require(tuple(c["id"] for c in revised_cases) == runner.CASE_IDS,
            "Expected the exact ordered eight-case corrected subset")
    new = {c["id"]: c for c in revised_cases}
    old = {c["id"]: c for c in original_cases}
    require(len(old) == 200, "Expected 200 original cases")
    require(len(original_records) == 3400, "Expected 3400 original final records")
    historical = collections.defaultdict(dict)
    for row in original_records:
        require(row["profile"] in pins and row["id"] in old, "Unknown historical profile/case")
        require(row["id"] not in historical[row["profile"]], "Duplicate historical case")
        historical[row["profile"]][row["id"]] = row
    require(set(historical) == set(pins), "Missing original profile")
    for profile, records in historical.items():
        require(set(records) == set(old), "Incomplete original profile: " + profile)
        for cid in new:
            require(records[cid]["status"] in ("PASS", "FAIL"),
                    "Original selected case is not scored")
            verify_case(records[cid], old[cid], grade)

    availability_rows = availability.get("profiles", [])
    require(len(availability_rows) == 17, "Expected 17 availability records")
    avail = {}
    for record in availability_rows:
        profile = record["profile"]
        require(profile in pins and profile not in avail, "Unknown/duplicate availability profile")
        require(record.get("model_id") == pins[profile]["model_id"]
                and record.get("expected_digest") == pins[profile]["digest"],
                "Availability pin mismatch")
        require(record.get("status") in ("SKIPPED", "STAGED_AWAITING_RUNTIME_DIGEST_CHECK"),
                "Unknown availability status")
        if record["status"] == "SKIPPED":
            require(bool(record.get("reason")), "Unavailable profile needs a reason")
        avail[profile] = record

    accepted_runs = {}
    for source, rows in runs:
        name, run = parse_run(source, rows, pins, new, grade)
        require(name not in accepted_runs, "Multiple raw attempts for one profile; reconcile explicitly")
        require(avail[name]["status"] != "SKIPPED" or run["status"] == "SKIPPED",
                "Unavailable profile has attempted model results")
        accepted_runs[name] = run

    totals = collections.Counter()
    run_counts = collections.Counter()
    profiles, comparison = [], []
    for profile, pin in pins.items():
        run = accepted_runs.get(profile)
        counts = collections.Counter()
        for cid in runner.CASE_IDS:
            previous = historical[profile][cid]
            observed = run["cases"].get(cid) if run else None
            if observed:
                status = observed["status"]
                final = observed["final"]
                reason = observed.get("error") or ""
            elif avail[profile]["status"] == "SKIPPED":
                status, final, reason = "SKIPPED", "", avail[profile]["reason"]
            elif run and run["status"] == "SKIPPED":
                status, final, reason = "SKIPPED", "", run["reason"]
            else:
                status, final = "NOT_RUN", ""
                reason = run["reason"] if run else "No raw corrected-case run was recorded."
            counts[status] += 1
            comparison.append({
                "profile": profile, "case_id": cid,
                "original_status": previous["status"], "original_final": previous["final"],
                "original_expected": old[cid]["expected"],
                "corrected_status": status, "corrected_final": final,
                "corrected_expected": new[cid]["expected"], "reason": reason,
                "corrected_run_source": run["source"] if run else "",
            })
        run_status = (run["status"] if run else
                      "SKIPPED" if avail[profile]["status"] == "SKIPPED" else "NOT_RUN")
        old_pass = sum(historical[profile][cid]["status"] == "PASS" for cid in new)
        row = {
            "profile": profile, "model_id": pin["model_id"], "expected_digest": pin["digest"],
            "availability_status": avail[profile]["status"], "run_status": run_status,
            "run_source": run["source"] if run else None,
            "original_selected8_pass": old_pass, "original_selected8_fail": 8 - old_pass,
            "original_selected8_scored": 8,
            "corrected_planned": 8,
            "corrected_pass": counts["PASS"], "corrected_fail": counts["FAIL"],
            "corrected_error": counts["ERROR"], "corrected_skipped": counts["SKIPPED"],
            "corrected_not_run": counts["NOT_RUN"],
            "corrected_scored": counts["PASS"] + counts["FAIL"],
            "corrected_attempted": counts["PASS"] + counts["FAIL"] + counts["ERROR"],
            "all_eight_retested_and_scored": counts["PASS"] + counts["FAIL"] == 8,
            "reason": (avail[profile]["reason"] if avail[profile]["status"] == "SKIPPED"
                       else run["reason"] if run else "No raw corrected-case run was recorded."),
        }
        profiles.append(row)
        totals.update(counts)
        run_counts[run_status] += 1
    require(sum(totals.values()) == 136 and len(comparison) == 136, "Incorrect slot accounting")
    summary = {
        "analysis_type": "corrected_eight_case_rerun_only",
        "fixture_version": "2.1", "case_ids": list(runner.CASE_IDS),
        "planned_configurations": 17, "planned_cases_per_configuration": 8,
        "planned_slots": 136,
        "corrected_subset_sha256": runner.CASE_SHA256,
        "original_fixture_sha256": dataset.FIXTURE_SHA256,
        "original_records_sha256": dataset.RECORDS_SHA256,
        "frozen_grader_sha256": runner.GRADER_SHA256,
        "profiles_sha256": runner.PROFILES_SHA256,
        "outcome_counts": {key: totals[key] for key in STATUSES},
        "profile_run_status_counts": dict(sorted(run_counts.items())),
        "interpretation": (
            "Original selected-eight outcomes are preserved alongside actual reruns of "
            "the revised wording. Missing weights, pin mismatches and unattempted slots "
            "are not model failures. No full-200 v2.1 score, replacement common-182 score, "
            "hybrid score or new full-suite ranking is calculated."
        ),
        "no_full_suite_or_hybrid_score_computed": True,
        "profiles": profiles,
    }
    return summary, comparison

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--old-release", type=Path, default=HERE.parent / "20261208-p0-p2")
    ap.add_argument("--availability", type=Path, default=HERE / "availability.json")
    ap.add_argument("--raw-dir", type=Path, default=HERE / "raw" / "corrected-cases")
    ap.add_argument("--output", type=Path, default=HERE)
    a = ap.parse_args()
    for path, expected in (
        (a.old_release / "cases-v2.json", dataset.FIXTURE_SHA256),
        (a.old_release / "case_records.jsonl", dataset.RECORDS_SHA256),
        (a.old_release / "profiles.json", runner.PROFILES_SHA256),
        (a.old_release / "eval_v2.py", runner.GRADER_SHA256),
        (HERE / "changed-cases.json", runner.CASE_SHA256),
    ):
        require(dataset.sha256(path) == expected, "Input SHA-256 mismatch: " + path.name)
    spec = importlib.util.spec_from_file_location("frozen_analysis_grader", a.old_release / "eval_v2.py")
    frozen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(frozen)
    require(a.raw_dir.is_dir(), "Raw rerun directory is absent")
    files = sorted(a.raw_dir.glob("*.jsonl"))
    runs = [("raw/corrected-cases/" + p.name, read_jsonl(p)) for p in files]
    summary, comparison = analyze_data(
        json.loads((a.old_release / "profiles.json").read_text()),
        json.loads((a.old_release / "cases-v2.json").read_text()),
        read_jsonl(a.old_release / "case_records.jsonl"),
        json.loads((HERE / "changed-cases.json").read_text()),
        json.loads(a.availability.read_text()), runs, frozen.grade,
    )
    summary["raw_sources"] = [
        {"path": source, "sha256": dataset.sha256(path), "records": len(rows)}
        for (source, rows), path in zip(runs, files)
    ]
    summary["availability_sha256"] = dataset.sha256(a.availability)
    a.output.mkdir(parents=True, exist_ok=True)
    (a.output / "corrected_rerun_summary.json").write_bytes(dataset.json_bytes(summary))
    for name, rows in (("corrected_rerun_summary.csv", summary["profiles"]),
                       ("corrected_case_comparison.csv", comparison)):
        with (a.output / name).open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    print(json.dumps({"status": "PASS", "validated_profiles": len(summary["profiles"]),
                      "accounted_slots": summary["planned_slots"],
                      "outcome_counts": summary["outcome_counts"],
                      "profile_run_status_counts": summary["profile_run_status_counts"],
                      "full_suite_score_computed": False}))

if __name__ == "__main__":
    main()
