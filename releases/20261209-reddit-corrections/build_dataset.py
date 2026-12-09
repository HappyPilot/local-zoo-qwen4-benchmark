#!/usr/bin/env python3
"""Build the separately versioned Local Zoo v2.1 correction and old-data sensitivity.

Usage: python3 build_dataset.py
No inference is performed. Original release files are read-only inputs.
"""
import argparse
import collections
import copy
import csv
import hashlib
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
ORIGINAL = HERE.parent / "20261208-p0-p2"
FIXTURE_SHA256 = "b3c68aadce5fae3ad4e76aa746b64db1ce24b6349f224bdadc0ecb7ff7562bef"
RECORDS_SHA256 = "f3cfc630e88c8008e1b4b87066fc0e1a8addbd9c5e666a1ec0b168f1a1b7e0c7"
BASE_COMMIT = "d7c50257ae45adedbb44a9532a581909fcaa7c70"
REPEAT_IDS = ("reason-05", "reason-10", "reason-15", "reason-20")
STAGE_IDS = ("reason-04", "reason-09", "reason-14", "reason-19")
CHANGED_IDS = tuple(sorted(REPEAT_IDS + STAGE_IDS))
CONTEXT_EXCLUSIONS = ("context-03", "context-08", "context-18")

def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def json_bytes(value):
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode()

def correct_cases(cases):
    """Correct eight prompts; retain IDs, answer keys and every other field."""
    revised = copy.deepcopy(cases)
    changes = []
    for case in revised:
        before = case["prompt"]
        if case["id"] in REPEAT_IDS:
            match = re.fullmatch(
                r"Starting at (\d+), apply multiply by (\d+) then subtract (\d+) "
                r"twice in succession\. What is the final integer\? Reply with integer only\.",
                before,
            )
            if match is None:
                raise ValueError("Unexpected original repetition wording: " + case["id"])
            start, factor, subtract = map(int, match.groups())
            values = [start]
            for _ in range(2):
                values.append(values[-1] * factor)
                values.append(values[-1] - subtract)
            expected = str(values[-1])
            alternative = start * factor - subtract - subtract
            case["prompt"] = (
                f"Start with a current value of {start}. Repeat the following two-step "
                f"operation twice: multiply the current value by {factor}, then subtract "
                f"{subtract}. What is the final integer? Reply with integer only."
            )
            issue = "ambiguous_repetition_scope"
            rationale = (
                "The original trailing 'twice' could modify subtraction alone or the "
                "entire multiply/subtract pair. The revised prompt explicitly repeats "
                "the complete two-step operation."
            )
            proof = {
                "start": start, "factor": factor, "subtract": subtract,
                "intended_operation_states": values,
                "subtraction_only_twice_alternative": alternative,
                "key_expression": f"(({start} * {factor} - {subtract}) * {factor}) - {subtract}",
            }
        elif case["id"] in STAGE_IDS:
            match = re.fullmatch(
                r"Three equal stages have durations (\d+), (\d+), and (\d+)\. "
                r"Find the total duration if the first two stages run concurrently, "
                r"followed by stage three\. Reply with integer only\.",
                before,
            )
            if match is None:
                raise ValueError("Unexpected original stage wording: " + case["id"])
            a, b, c = map(int, match.groups())
            expected = str(max(a, b) + c)
            case["prompt"] = (
                f"Stages A, B, and C take {a}, {b}, and {c} time units, respectively. "
                "A and B start at time 0 and run simultaneously. C starts only after "
                "both A and B have finished. What is the total elapsed time from "
                "time 0 until C finishes? Reply with integer only."
            )
            issue = "inconsistent_equal_stages_and_implicit_schedule"
            rationale = (
                "The original describes unequal numerical durations as 'equal stages'. "
                "The revised prompt removes that contradiction and explicitly fixes "
                "the simultaneous start and the wait-for-both dependency."
            )
            proof = {
                "durations": {"A": a, "B": b, "C": c},
                "start_times": {"A": 0, "B": 0, "C": max(a, b)},
                "finish_time": max(a, b) + c,
                "key_expression": f"max({a}, {b}) + {c}",
            }
        else:
            continue
        if case["expected"] != expected:
            raise ValueError("Original answer key failed independent arithmetic: " + case["id"])
        changes.append({
            "id": case["id"], "category": case["category"], "issue": issue,
            "original_prompt": before, "corrected_prompt": case["prompt"],
            "expected_before": case["expected"], "expected_after": expected,
            "answer_key_changed": False, "rationale": rationale, "arithmetic_check": proof,
        })
    if tuple(sorted(x["id"] for x in changes)) != CHANGED_IDS:
        raise ValueError("Incomplete or duplicate correction set")
    return revised, changes

def sensitivity(cases, records):
    """Exclude only the four repetition cases from the original common-182 set."""
    common = {c["id"] for c in cases
              if c["category"] != "vision" and c["id"] not in CONTEXT_EXCLUSIONS}
    kept = common - set(REPEAT_IDS)
    if (len(common), len(kept)) != (182, 178):
        raise ValueError("Unexpected common-subset denominator")
    by_profile = collections.defaultdict(dict)
    for row in records:
        profile = row["profile"]
        if row["id"] in by_profile[profile]:
            raise ValueError("Duplicate original record")
        by_profile[profile][row["id"]] = row
    if len(records) != 3400 or len(by_profile) != 17:
        raise ValueError("Expected 17 original configurations and 3400 final records")
    rows = []
    for profile, indexed in by_profile.items():
        if set(indexed) != {c["id"] for c in cases}:
            raise ValueError("Incomplete original profile: " + profile)
        if any(indexed[cid]["status"] not in ("PASS", "FAIL") for cid in common):
            raise ValueError("Nonterminal result in common text subset")
        before = sum(indexed[cid]["status"] == "PASS" for cid in common)
        after = sum(indexed[cid]["status"] == "PASS" for cid in kept)
        rows.append({
            "profile": profile,
            "original_common182_pass": before,
            "original_common182_scored": 182,
            "excluded_four_pass": before - after,
            "sensitivity_common178_pass": after,
            "sensitivity_common178_scored": 178,
            "sensitivity_common178_pct": round(100 * after / 178, 3),
            "excluded_statuses": {cid: indexed[cid]["status"] for cid in REPEAT_IDS},
        })
    rows.sort(key=lambda r: (-r["sensitivity_common178_pass"], r["profile"]))
    return {
        "analysis_type": "sensitivity_only_no_new_inference",
        "dataset_version": "v2 original",
        "source_records_sha256": RECORDS_SHA256,
        "original_common_excluded_context_ids": list(CONTEXT_EXCLUSIONS),
        "additional_excluded_ids": list(REPEAT_IDS),
        "additional_stage_wording_cases_are_not_excluded": list(STAGE_IDS),
        "denominator": 178,
        "interpretation": (
            "Recalculation of unchanged original records after removing four disputed "
            "tasks. These are not corrected-dataset rerun results, not a new leaderboard, "
            "and not evidence that any model now answers the revised prompts correctly."
        ),
        "profiles": rows,
    }

def build(output=HERE):
    source = ORIGINAL / "cases-v2.json"
    original_records = ORIGINAL / "case_records.jsonl"
    if sha256(source) != FIXTURE_SHA256:
        raise ValueError("Original fixture hash mismatch; refusing to rewrite artifacts")
    if sha256(original_records) != RECORDS_SHA256:
        raise ValueError("Original case-record hash mismatch")
    cases = json.loads(source.read_text())
    revised, changes = correct_cases(cases)
    records = [json.loads(line) for line in original_records.read_text().splitlines() if line]
    sens = sensitivity(cases, records)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    dataset_bytes = json_bytes(revised)
    subset_bytes = json_bytes([c for c in revised if c["id"] in CHANGED_IDS])
    manifest = {
        "dataset_version": "v2.1",
        "original_release": "20261208-p0-p2",
        "original_release_commit": BASE_COMMIT,
        "original_fixture_sha256": FIXTURE_SHA256,
        "corrected_fixture_sha256": hashlib.sha256(dataset_bytes).hexdigest(),
        "changed_subset_sha256": hashlib.sha256(subset_bytes).hexdigest(),
        "total_cases": len(cases), "changed_cases": len(changes),
        "unchanged_cases": len(cases) - len(changes),
        "answer_keys_changed": 0,
        "scoring_code_changed": False,
        "rerun_required_ids": list(CHANGED_IDS),
        "changes": changes,
    }
    files = {
        "cases-v2.1.json": dataset_bytes,
        "changed-cases.json": subset_bytes,
        "changes.json": json_bytes(manifest),
        "sensitivity.json": json_bytes(sens),
    }
    for name, data in files.items():
        (output / name).write_bytes(data)
    columns = ["profile", "original_common182_pass", "original_common182_scored",
               "excluded_four_pass", "sensitivity_common178_pass",
               "sensitivity_common178_scored", "sensitivity_common178_pct"]
    with (output / "sensitivity.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(sens["profiles"])
    print(json.dumps({
        "status": "PASS", "dataset_version": "v2.1",
        "changed_ids": list(CHANGED_IDS),
        "corrected_fixture_sha256": manifest["corrected_fixture_sha256"],
        "changed_subset_sha256": manifest["changed_subset_sha256"],
        "sensitivity_profiles": len(sens["profiles"]),
        "new_inference_performed": False,
    }))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE)
    build(parser.parse_args().output)
