#!/usr/bin/env python3
"""Render the English, six-page correction addendum from validated release inputs.

Usage (run after final analysis inputs have been copied into this release):
    python3 make_addendum.py --validate-only
    python3 make_addendum.py --output Local_Zoo_Corrections_Addendum_EN.pdf

Rendering requires Matplotlib (validated runtime: 3.10.7). Validation needs only
Python's standard library. No model inference, network access, or old report
generator is invoked. Original benchmark records and PDFs are never rewritten.
The work is O(P + G + B), where P is profile count, G is streaming-group count,
and B is the total bytes of the small JSON inputs read for validation/hashing.
"""

from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from datetime import date, datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import textwrap


INPUTS = {
    "changes": "changes.json",
    "sensitivity": "sensitivity.json",
    "rerun": "corrected_rerun_summary.json",
    "diagnostics": "failure_diagnostics.json",
    "history": "historical_timing_summary.json",
    "provenance": "historical_timing_provenance.json",
    "stream": "raw/streaming-20261209/summary.json",
    "stream_meta": "raw/streaming-20261209/metadata.json",
}
STATUSES = ("PASS", "FAIL", "ERROR", "SKIPPED", "NOT_RUN")
FIELDS = {status: "corrected_" + status.lower() for status in STATUSES}
NAVY, TEAL, INK = "#142C46", "#087E8B", "#21384C"
GRAY, LIGHT, GOLD = "#586B79", "#EAF1F5", "#B97A1A"
PAGE_COUNT = 6


def require(condition, message):
    if not condition:
        raise ValueError(message)


def integer(value, label):
    require(isinstance(value, int) and not isinstance(value, bool) and value >= 0,
            f"{label} must be a nonnegative integer")
    return value


def finite(value, label, allow_none=False):
    if value is None and allow_none:
        return
    require(isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and value >= 0, f"Invalid {label}: {value!r}")


def indexed(rows, label):
    require(isinstance(rows, list) and rows, f"Empty {label}")
    result = {}
    for row in rows:
        name = row.get("profile")
        require(isinstance(name, str) and name and name not in result,
                f"Missing/duplicate profile in {label}: {name!r}")
        result[name] = row
    return result


def load_inputs(directory):
    data, hashes = {}, {}
    for key, relative in INPUTS.items():
        path = directory / relative
        require(path.is_file(), f"Required final input is missing: {path}")
        raw = path.read_bytes()
        data[key] = json.loads(raw)
        hashes[relative] = hashlib.sha256(raw).hexdigest()
    data["input_hashes"] = hashes
    return data


def validate(data):
    """Reject inconsistent summaries; retain real skipped/error/unrun outcomes."""
    changes, sensitivity, rerun = (data[k] for k in ("changes", "sensitivity", "rerun"))
    history, provenance = data["history"], data["provenance"]
    stream, meta = data["stream"], data["stream_meta"]
    hp = indexed(history["profiles"], "historical timings")
    sp = indexed(sensitivity["profiles"], "historical sensitivity")
    rp = indexed(rerun["profiles"], "corrected rerun")
    require(set(hp) == set(sp) == set(rp), "Profile sets differ between inputs")
    require(len(hp) == rerun["planned_configurations"], "Configuration count mismatch")
    require(changes["changed_cases"] == len(changes["changes"])
            == len(changes["rerun_required_ids"]), "Changed-case count mismatch")
    require(changes["total_cases"] == changes["changed_cases"] + changes["unchanged_cases"],
            "Dataset total mismatch")
    change_ids = {c["id"] for c in changes["changes"]}
    require(len(change_ids) == changes["changed_cases"], "Duplicate changed case")
    require(change_ids == set(changes["rerun_required_ids"]) == set(rerun["case_ids"]),
            "Rerun subset does not match changed dataset")
    require(changes["answer_keys_changed"] == 0 and changes["scoring_code_changed"] is False,
            "This report's unchanged-key/grader description no longer applies")
    require(all(c["expected_before"] == c["expected_after"] for c in changes["changes"]),
            "Changed answer key found")
    require(changes["changed_subset_sha256"] == rerun["corrected_subset_sha256"],
            "Corrected subset hash mismatch")
    require(changes["original_fixture_sha256"] == rerun["original_fixture_sha256"],
            "Original fixture hash mismatch")
    require(sensitivity["source_records_sha256"] == rerun["original_records_sha256"]
            == provenance["input_sha256"]["case_records.jsonl"],
            "Historical record hash mismatch")
    require(sensitivity["analysis_type"] == "sensitivity_only_no_new_inference",
            "Unexpected sensitivity analysis type")
    require(rerun["analysis_type"] == "corrected_eight_case_rerun_only"
            and rerun["no_full_suite_or_hybrid_score_computed"] is True,
            "Rerun input is not the bounded corrected-case analysis")
    excluded = sensitivity["additional_excluded_ids"]
    require(len(set(excluded)) == len(excluded) and set(excluded) <= change_ids,
            "Invalid sensitivity exclusion subset")
    stage_ids = sensitivity["additional_stage_wording_cases_are_not_excluded"]
    require(set(stage_ids).isdisjoint(excluded) and set(stage_ids) | set(excluded) == change_ids,
            "The two correction groups must cover the revised subset")
    planned = integer(rerun["planned_cases_per_configuration"], "Cases per configuration")
    require(planned == changes["changed_cases"], "Per-profile planned count mismatch")
    totals, run_statuses = Counter(), Counter()
    for name, row in rp.items():
        counts = {status: integer(row[FIELDS[status]], name + " " + status)
                  for status in STATUSES}
        require(sum(counts.values()) == row["corrected_planned"] == planned,
                f"Incorrect slot accounting: {name}")
        require(row["corrected_scored"] == counts["PASS"] + counts["FAIL"],
                f"Incorrect scored count: {name}")
        require(row["corrected_attempted"] == row["corrected_scored"] + counts["ERROR"],
                f"Incorrect attempted count: {name}")
        require(row["all_eight_retested_and_scored"] == (row["corrected_scored"] == planned),
                f"Incorrect complete-scoring flag: {name}")
        require(row["original_selected8_pass"] + row["original_selected8_fail"]
                == row["original_selected8_scored"] == planned,
                f"Incorrect historical selected-subset count: {name}")
        require(re.fullmatch(r"(?:sha256:)?[0-9a-f]{64}", row["expected_digest"]) is not None,
                f"Invalid model digest: {name}")
        require(isinstance(row["run_status"], str) and row["run_status"],
                f"Missing run status: {name}")
        if counts["SKIPPED"] or counts["NOT_RUN"]:
            require(bool(row["reason"]), f"Missing skip/unrun reason: {name}")
        totals.update(counts)
        run_statuses[row["run_status"]] += 1
        old = sp[name]
        require(old["sensitivity_common178_scored"] == sensitivity["denominator"],
                f"Sensitivity denominator mismatch: {name}")
        require(old["original_common182_scored"] - len(excluded)
                == old["sensitivity_common178_scored"], f"Sensitivity exclusions mismatch: {name}")
        require(old["original_common182_pass"] - old["excluded_four_pass"]
                == old["sensitivity_common178_pass"], f"Sensitivity numerator mismatch: {name}")
        require(0 <= old["sensitivity_common178_pass"] <= old["sensitivity_common178_scored"],
                f"Invalid sensitivity score: {name}")
        expected_pct = 100 * old["sensitivity_common178_pass"] / old["sensitivity_common178_scored"]
        require(abs(expected_pct - old["sensitivity_common178_pct"]) <= 0.00051,
                f"Sensitivity percentage mismatch: {name}")
    require(dict(totals) == rerun["outcome_counts"], "Corrected outcome totals mismatch")
    require(dict(run_statuses) == rerun["profile_run_status_counts"], "Run-status totals mismatch")
    require(sum(totals.values()) == rerun["planned_slots"] == len(rp) * planned,
            "Planned-slot total mismatch")
    diagnostics = data["diagnostics"]
    require(diagnostics["diagnostic_only"] is True and diagnostics["score_changes"] == 0,
            "Failure diagnostics must not alter strict scores")
    failure_keys = set()
    failure_counts, failure_profiles = Counter(), Counter()
    for case in diagnostics["cases"]:
        key = (case["profile"], case["case_id"])
        require(key not in failure_keys and key[0] in rp and key[1] in change_ids,
                "Invalid or duplicate failure diagnostic")
        require(case["recorded_status"] == "FAIL", "Diagnostic must describe a recorded FAIL")
        failure_keys.add(key)
        failure_counts[case["diagnostic"]] += 1
        failure_profiles[case["profile"]] += 1
    require(dict(failure_counts) == diagnostics["counts"], "Failure diagnostic totals mismatch")
    require(sum(failure_counts.values()) == totals["FAIL"], "Incomplete failure diagnostic coverage")
    require(all(failure_profiles[name] == row["corrected_fail"] for name, row in rp.items()),
            "Per-profile failure diagnostic coverage mismatch")
    require(sum(p["terminal_case_count"] for p in hp.values()) == history["case_count"],
            "Historical terminal total mismatch")
    require(sum(p["request_count"] for p in hp.values()) == history["request_count"],
            "Historical request total mismatch")
    require(sum(history["case_status_counts"].values()) == history["case_count"],
            "Historical status total mismatch")
    for name, row in hp.items():
        require(row["scored_case_count"] + row["not_applicable_case_count"]
                == row["terminal_case_count"], f"Historical case accounting: {name}")
        for metric, stats in row["request_metrics"].items():
            require(stats["recorded"] + stats["missing"] == row["request_count"],
                    f"Historical request coverage mismatch: {name}/{metric}")
            finite(stats["median"], f"{name}/{metric}", allow_none=stats["recorded"] == 0)
        for metric in ("server_total_duration_s", "cached_prompt_tokens", "ttft_s"):
            require(row["request_metrics"][metric]["recorded"] == 0,
                    f"Historical missing-metric description needs revision: {name}/{metric}")
    require(stream["experiment_status"] == "COMPLETE"
            and stream["all_planned_trials_recorded_once"] is True,
            "Streaming experiment is not finalized")
    require(meta["preflight_status"] == "PASS", "Streaming preflight did not pass")
    require(meta["selected_model"]["digest"] == meta["expected_model_digest"],
            "Streaming selected-model digest mismatch")
    group_keys = {(g["prompt_length"], g["state"]) for g in stream["groups"]}
    wanted_keys = {(length, state) for length in ("short", "long")
                   for state in ("model_cold", "model_warm_fresh_prompt", "model_warm_repeated_prompt")}
    require(group_keys == wanted_keys and len(stream["groups"]) == len(wanted_keys),
            "Streaming requires all six distinct groups")
    require(sum(g["recorded"] for g in stream["groups"]) == stream["recorded_measurements"]
            == stream["planned_measurements"] == len(meta["plan"]), "Streaming total mismatch")
    require(sum(g["valid"] for g in stream["groups"]) == stream["valid_measurements"],
            "Streaming valid total mismatch")
    for group in stream["groups"]:
        require(group["recorded"] == group["planned"]
                == group["valid"] + group["skipped"] + group["errors_or_invalid"],
                "Streaming group outcome mismatch")
        for key, stats in group.items():
            if isinstance(stats, dict) and "n" in stats:
                require(0 <= stats["n"] <= group["valid"], f"Invalid streaming coverage: {key}")
                for stat in ("median", "min", "max"):
                    finite(stats[stat], "stream " + key + " " + stat, allow_none=stats["n"] == 0)
                if stats["n"]:
                    require(stats["min"] <= stats["median"] <= stats["max"],
                            f"Invalid streaming range: {key}")
    return {"status": "PASS", "profiles": len(hp), "corrected_planned_slots": rerun["planned_slots"],
            "corrected_outcomes": dict(totals), "historical_requests": history["request_count"],
            "streaming_valid_measurements": stream["valid_measurements"],
            "input_sha256": data["input_hashes"], "source_sha256": {
                "original_fixture": changes["original_fixture_sha256"],
                "corrected_fixture": changes["corrected_fixture_sha256"],
                "corrected_subset": changes["changed_subset_sha256"],
                "original_records": rerun["original_records_sha256"],
                "frozen_grader": rerun["frozen_grader_sha256"],
                "profiles": rerun["profiles_sha256"]}}


def number(value, digits=3):
    return "n/a" if value is None else f"{value:,.{digits}f}"


def count(value):
    return "n/a" if value is None else f"{value:,g}"


def ratio(passed, scored):
    return f"{passed}/{scored}" if scored else "unscored"


def short_name(name):
    return name.replace("Nemotron ", "N. ").replace("Devstral Small 2 24B", "Devstral S2 24B")


def state_label(row):
    if row["all_eight_retested_and_scored"]:
        return "Scored"
    if row["corrected_skipped"] == row["corrected_planned"]:
        return "Skipped"
    if row["corrected_not_run"] == row["corrected_planned"]:
        return "Not run"
    return "Partial / error"


class Layout:
    """Small plotting helpers adapted from the frozen report's visual conventions."""

    def __init__(self, plt, report_date):
        self.plt, self.report_date = plt, report_date

    def page(self, title, subtitle, page_number, source):
        fig = self.plt.figure(figsize=(8.27, 11.69), facecolor="white")
        fig.text(.075, .958, "LOCAL ZOO / MODEL EVALUATION", color=TEAL, fontsize=9, weight="bold")
        fig.text(.925, .958, "CORRECTION ADDENDUM / EN", ha="right", color=GRAY, fontsize=8)
        fig.add_artist(self.plt.Line2D([.075, .925], [.943, .943], color=TEAL, linewidth=1.1))
        fig.text(.075, .907, title, va="top", color=NAVY, fontsize=20.5, weight="bold")
        fig.text(.075, .862, subtitle, va="top", color=GRAY, fontsize=9.6, linespacing=1.3)
        fig.add_artist(self.plt.Line2D([.075, .925], [.063, .063], color=LIGHT, linewidth=1))
        fig.text(.075, .047, source, color=GRAY, fontsize=6.8, va="top")
        fig.text(.075, .025, f"Release {self.report_date.isoformat()} | historical and new evidence separated",
                 color=GRAY, fontsize=7)
        fig.text(.925, .025, f"{page_number} / {PAGE_COUNT}", ha="right", color=GRAY, fontsize=8)
        return fig

    def paragraph(self, fig, y, text, size=9.8, width=100, color=INK, gap=.016):
        lines = []
        for paragraph in text.split("\n"):
            lines.extend(textwrap.wrap(paragraph, width=width, break_long_words=False,
                                       break_on_hyphens=False) or [""])
        fig.text(.075, y, "\n".join(lines), va="top", fontsize=size,
                 color=color, linespacing=1.36)
        return y - len(lines) * size * 1.36 / (72 * 11.69) - gap

    def heading(self, fig, y, title):
        fig.text(.075, y, title, va="top", fontsize=12, color=NAVY, weight="bold")
        return y - .030

    def table(self, fig, bounds, headers, rows, widths, size=8.2):
        ax = fig.add_axes(bounds)
        ax.axis("off")
        table = ax.table(cellText=rows, colLabels=headers, colWidths=widths,
                         cellLoc="left", colLoc="left", bbox=[0, 0, 1, 1])
        table.auto_set_font_size(False)
        table.set_fontsize(size)
        for (row, _), cell in table.get_celld().items():
            cell.set_edgecolor("white")
            cell.set_linewidth(.75)
            cell.PAD = .060
            cell.get_text().set_color(INK)
            if row == 0:
                cell.set_facecolor(NAVY)
                cell.get_text().set_color("white")
                cell.get_text().set_weight("bold")
            else:
                cell.set_facecolor(LIGHT if row % 2 else "#F7FAFB")
        return table


def render(data, output, report_date):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages

    matplotlib.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42,
        "font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    layout = Layout(plt, report_date)
    ch, se, rr = data["changes"], data["sensitivity"], data["rerun"]
    hi, pr, st, meta = (data[k] for k in ("history", "provenance", "stream", "stream_meta"))
    order = [p["profile"] for p in hi["profiles"]]
    sensitivity, rerun = indexed(se["profiles"], "sensitivity"), indexed(rr["profiles"], "rerun")
    issued = datetime.combine(report_date, datetime.min.time(), tzinfo=timezone.utc)
    metadata = {"Title": "Local Zoo - Benchmark Corrections and Timing Addendum",
                "Author": "Local Zoo", "Subject": "Dataset v2.1, bounded reruns, historical timings and streaming probe",
                "CreationDate": issued, "ModDate": issued,
                "Keywords": "benchmark, corrections, provenance, historical, streaming"}
    with PdfPages(output, metadata=metadata) as pdf:
        fig = layout.page("What changed in dataset v2.1", "Prompt clarification, preserved answer keys, bounded new measurements", 1,
                          "Sources: changes.json; changed-cases.json; DATASET_AUDIT.md")
        y = layout.paragraph(fig, .817,
            f"This addendum documents {ch['changed_cases']} revised prompts in the {ch['total_cases']}-case dataset. "
            f"The other {ch['unchanged_cases']} prompts, all answer keys and the scoring code remain unchanged. "
            "The original release remains historical evidence; the revised prompts require new inference.", size=10.3, width=96)
        y = layout.heading(fig, y, "Two wording problems")
        stage = se["additional_stage_wording_cases_are_not_excluded"]
        repeat = se["additional_excluded_ids"]
        y = layout.paragraph(fig, y,
            f"{len(stage)} scheduling cases ({', '.join(stage)}): the old text called unequal stages equal and left "
            "timing dependencies implicit. The revision states that A and B start together and C starts only after both finish.")
        y = layout.paragraph(fig, y,
            f"{len(repeat)} repetition cases ({', '.join(repeat)}): the revision explicitly repeats the full multiply-then-subtract "
            "operation twice. The original wording allowed a narrower reading in which only subtraction was repeated.")
        example = next(c for c in ch["changes"] if c["id"] == "reason-20")
        arithmetic = example["arithmetic_check"]
        y = layout.heading(fig, y, "Key example: reason-20")
        y = layout.paragraph(fig, y, 'Original prompt: "' + example["original_prompt"] + '"', width=98)
        y = layout.paragraph(fig, y, 'Revised prompt: "' + example["corrected_prompt"] + '"', width=98)
        y = layout.paragraph(fig, y,
            f"The preserved key is {example['expected_after']}: {arithmetic['key_expression']}. "
            f"The subtraction-only-twice reading produces {arithmetic['subtraction_only_twice_alternative']}. "
            "An answer to an ambiguous original prompt does not establish how a model responds to the clarified version.")
        y = layout.heading(fig, y, "Three distinct comparisons")
        y = layout.paragraph(fig, y,
            "Historical sensitivity removes the four disputed repetition tasks from old records. The corrected rerun tests "
            "all eight revised prompts. The separate streaming probe measures one model's response timing under explicit cache states. "
            "These evidence sets are not combined into a new full-suite score.")
        require(y >= .080, "Page 1 text overflows the content area")
        pdf.savefig(fig); plt.close(fig)

        fig = layout.page("Historical exclusion sensitivity", "Old answers recalculated after removing four disputed repetition tasks", 2,
                          "Sources: sensitivity.json; sensitivity.csv | no new inference on this page")
        old_denominator = next(iter(sensitivity.values()))["original_common182_scored"]
        layout.paragraph(fig, .817,
            f"From the historical common-{old_denominator} subset, remove {len(se['additional_excluded_ids'])} repetition cases "
            f"to obtain {se['denominator']} cases. Scheduling cases remain included. Rows follow the original profile order, not a new ranking.",
            size=9.7, width=100)
        rows = []
        for name in order:
            row = sensitivity[name]
            rows.append([short_name(name), ratio(row["original_common182_pass"], row["original_common182_scored"]),
                         str(row["excluded_four_pass"]),
                         ratio(row["sensitivity_common178_pass"], row["sensitivity_common178_scored"]),
                         f"{row['sensitivity_common178_pct']:.2f}%"])
        layout.table(fig, [.075, .241, .85, .493],
            ["Configuration", "Old pass / n", "Passes removed", "Remaining pass / n", "Sensitivity"],
            rows, [.34, .16, .16, .20, .14], size=8.0)
        y = layout.heading(fig, .212, "Interpretation")
        y = layout.paragraph(fig, y,
            "This measures sensitivity to a disputed part of the original dataset. It does not demonstrate success on the revised prompts "
            "and does not regrade historical answers. It is neither a replacement benchmark nor a corrected-dataset leaderboard.",
            size=9.3, width=106)
        require(y >= .080, "Page 2 text overflows the content area")
        pdf.savefig(fig); plt.close(fig)

        fig = layout.page("Corrected subset: actual reruns", "Every original configuration is accounted for; unavailable results stay unscored", 3,
                          "Sources: corrected_rerun_summary.json; corrected_case_comparison.csv; availability.json")
        counts = rr["outcome_counts"]
        layout.paragraph(fig, .817,
            f"{rr['planned_configurations']} configurations x {rr['planned_cases_per_configuration']} revised cases = "
            f"{rr['planned_slots']} planned slots. Recorded outcomes: "
            + "; ".join(f"{s.replace('_', ' ')} {counts[s]}" for s in STATUSES) + ".",
            size=9.5, width=101)
        rows = []
        for name in order:
            row = rerun[name]
            rows.append([short_name(name), ratio(row["original_selected8_pass"], row["original_selected8_scored"]),
                         ratio(row["corrected_pass"], row["corrected_scored"]), str(row["corrected_error"]),
                         str(row["corrected_skipped"]), str(row["corrected_not_run"]), state_label(row)])
        layout.table(fig, [.075, .330, .85, .420],
            ["Configuration", "Old subset\npass / n", "Revised\npass / n", "Error", "Skip", "Not run", "Coverage"],
            rows, [.30, .12, .13, .065, .065, .09, .23], size=7.8)
        complete = sum(p["all_eight_retested_and_scored"] for p in rr["profiles"])
        y = layout.paragraph(fig, .305,
            f"{complete}/{rr['planned_configurations']} configurations have all {rr['planned_cases_per_configuration']} revised cases scored. "
            "Fractions use scored cases only. FAIL means the frozen grader rejected the answer; ERROR means an execution failure. "
            "SKIPPED and NOT RUN are not model failures.", size=8.9, width=112, gap=.011)
        diagnostic_counts = data["diagnostics"]["counts"]
        devstral_format = sum(c["profile"] == "Devstral Small 2 24B"
            and c["diagnostic"] == "correct_arithmetic_but_integer_only_format_violation"
            for c in data["diagnostics"]["cases"])
        y = layout.paragraph(fig, y,
            f"Manual review of {counts['FAIL']} FAILs: {diagnostic_counts.get('generation_cap_without_final_answer', 0)} "
            f"ended at the generation cap without a final answer; {diagnostic_counts.get('correct_arithmetic_but_integer_only_format_violation', 0)} "
            f"reached correct arithmetic but violated integer-only output; {diagnostic_counts.get('incorrect_numeric_answer', 0)} "
            f"gave incorrect numbers. Devstral includes {devstral_format} correct-arithmetic format failures. "
            "Strict scores are unchanged; they measure answer and format compliance, not arithmetic ability alone.",
            size=8.9, width=112, gap=.011)
        y = layout.paragraph(fig, y,
            "The old column refers only to the selected original prompts. Per-profile reasons and case-level evidence are in the JSON/CSV and "
            "failure_diagnostics.json. No full-200 v2.1, replacement common-182 or hybrid score is computed.",
            size=8.9, width=112, gap=.011)
        require(y >= .080, "Page 3 text overflows the content area")
        pdf.savefig(fig); plt.close(fig)

        fig = layout.page("Historical request timings", "Recovered from the original selected traces; these are not streaming TTFT measurements", 4,
                          "Sources: historical_timing_summary.json/.csv; historical_request_timings.jsonl; HISTORICAL_TIMING.md")
        scored = sum(p["scored_case_count"] for p in hi["profiles"])
        na = sum(p["not_applicable_case_count"] for p in hi["profiles"])
        coverage = sum(p["cases_with_request_traces"] for p in hi["profiles"])
        layout.paragraph(fig, .817,
            f"{hi['request_count']:,} requests mapped to {coverage:,}/{scored:,} scored cases, plus {na} N/A cases with no requests. "
            "Multi-turn cases contribute multiple requests. Times are seconds; all columns below are medians except request count.",
            size=9.5, width=103)
        rows = []
        for row in hi["profiles"]:
            metrics = row["request_metrics"]
            rows.append([short_name(row["profile"]), f"{row['request_count']:,}",
                         count(metrics["prompt_eval_count"]["median"]),
                         number(metrics["prompt_eval_duration_s"]["median"]),
                         number(metrics["client_request_wall_s"]["median"]),
                         number(row["scored_case_metrics"]["case_wall_s"]["median"])])
        layout.table(fig, [.075, .295, .85, .459],
            ["Configuration", "Requests", "Prompt\ntokens", "Prompt\neval s", "Request\nwall s", "Case\nwall s"],
            rows, [.34, .12, .14, .13, .14, .13], size=7.8)
        y = layout.paragraph(fig, .272,
            "Request wall: client-observed complete non-streaming call. Case wall: full task boundary, potentially several calls and tools. "
            "Prompt eval: provider-reported processing duration. Server total duration, cached-token counts and historical TTFT were not recorded; "
            "they remain null and are not estimated from throughput.", size=8.9, width=112)
        y = layout.paragraph(fig, y,
            "Dory's adapter maps usage.prompt_tokens and timings.prompt_ms into common fields; those counts do not establish uncached tokens processed. "
            "Dory ran on CPU. Request medians weight requests rather than cases, and generated workloads differ across configurations. "
            "This is a historical workload diagnostic, not a matched-prompt latency ranking.", size=8.9, width=112)
        require(y >= .080, "Page 4 text overflows the content area")
        pdf.savefig(fig); plt.close(fig)

        fig = layout.page("Streaming probe: observed latency", "New, separate single-model experiment; first generated fragment and full request wall", 5,
                          "Sources: raw/streaming-20261209/{metadata,summary}.json; requests.jsonl; prompts.json")
        options = meta["options"]
        quant = meta["model_details"]["quantization_level"]
        y = layout.paragraph(fig, .817,
            f"Model: {meta['model_requested']} ({quant}); Ollama {meta['ollama_version']}; "
            f"think={str(meta['think']).lower()}; num_ctx={options['num_ctx']}; num_predict={options['num_predict']}; "
            f"num_batch={options['num_batch']}; temperature={options['temperature']}; seed={options['seed']}; keep_alive={meta['keep_alive']}. "
            f"Valid measurements: {st['valid_measurements']}/{st['planned_measurements']}.", size=9.2, width=104)
        rows = []
        labels = {"model_cold": "Model cold", "model_warm_fresh_prompt": "Warm / fresh", "model_warm_repeated_prompt": "Warm / repeat"}
        groups = {(g["prompt_length"], g["state"]): g for g in st["groups"]}
        for length in ("short", "long"):
            for state in labels:
                group = groups[length, state]
                first = group["first_generated_chunk_s"]
                wall = group["client_request_wall_s"]
                ranges = lambda m: f"{number(m['min'])}-{number(m['max'])}"
                rows.append([length.title() + " /\n" + labels[state], str(group["valid"]),
                    number(first["median"]) + "\n[" + ranges(first) + "]",
                    number(wall["median"]) + "\n[" + ranges(wall) + "]",
                    number(group["server_prompt_eval_duration_s"]["median"]),
                    count(group["server_prompt_eval_count"]["median"]),
                    count(group["server_prompt_eval_cached_count"]["median"])])
        layout.table(fig, [.075, .471, .85, .255],
            ["Prompt / state", "Valid\nn", "First fragment s\nmedian [min-max]", "Full request s\nmedian [min-max]", "Prompt eval\nmedian s", "Prompt\ntokens", "Cached\ntokens"],
            rows, [.21, .06, .22, .22, .11, .09, .09], size=8.0)
        y = layout.paragraph(fig, .446,
            "Prompt/cached columns show median server-reported counts; prompt eval shows median server processing seconds. "
            "For each length, the measured payload is identical across states. Model cold unloads the model. "
            "Warm/fresh unloads and then empty-preloads it, preparing a warm model with a fresh prompt cache; "
            "warm/repeat immediately repeats that identical payload while the model remains loaded. OS and disk caches are not flushed. "
            "Each call opens a fresh connection, so client timings include connection and transport overhead.",
            size=9.2, width=104)
        equal_visible = all(g["first_generated_chunk_s"] == g["first_visible_content_s"] for g in st["groups"])
        no_thinking = all(g["first_thinking_chunk_s"]["n"] == 0 for g in st["groups"])
        if equal_visible and no_thinking:
            y = layout.paragraph(fig, y,
                "In these recorded groups, first visible content and first generated fragment have identical summaries; no thinking fragment was recorded. "
                "The measurement observes a delivered stream fragment, not the internal timestamp of a single GPU token.", size=9.2, width=104)
        else:
            y = layout.paragraph(fig, y,
                "First generated fragment can differ from first visible content when thinking is streamed. Consult the raw summary for both boundaries. "
                "Neither boundary is the internal timestamp of a single GPU token.", size=9.2, width=104)
        y = layout.heading(fig, y, "Limits of this comparison")
        y = layout.paragraph(fig, y,
            f"Each group contains {meta['repeats']} planned repeats. The range is the observed minimum to maximum, not a confidence interval or tail estimate. "
            "This probe uses synthetic short/long prompts and explicit generation settings; it cannot fill missing TTFT fields in the historical benchmark "
            "or establish latency rankings for the other configurations. A separate endpoint alone does not prove exclusive GPU use.",
            size=9.2, width=104)
        require(y >= .080, "Page 5 text overflows the content area")
        pdf.savefig(fig); plt.close(fig)

        fig = layout.page("Limits, provenance and reproduction", "Keep evidence boundaries visible when interpreting this addendum", 6,
                          "Sources: historical_timing_provenance.json; release scripts, raw files and validation logs")
        y = layout.heading(fig, .817, "What the evidence supports")
        y = layout.paragraph(fig, y,
            "The revised dataset resolves two documented wording problems while preserving the intended arithmetic and scoring rules. "
            "The rerun supports conclusions only about the revised subset and the configurations actually scored. Original results remain historical; "
            "no new full-suite leaderboard is implied.", size=9.5, width=103)
        y = layout.heading(fig, y, "Historical source selection")
        y = layout.paragraph(fig, y,
            f"The timing extractor matched {hi['case_count']:,} terminal records against {len(pr['sources'])} archived source files, using exact source, "
            "model ID, case ID, status and final output, then reconciling category, tool trace, counts and wall time. "
            "Superseded errors, initial attempts, probes and metadata are excluded. Unmatched/missing evidence is not replaced with inferred values.",
            size=9.5, width=103)
        y = layout.paragraph(fig, y,
            "Full extraction requires the original archive identified by the provenance hashes. Published timing JSONLs support aggregate review "
            "without original answers. A hash identifies source bytes; it does not supply missing files or validate the measurement method.",
            size=9.2, width=106)
        y = layout.heading(fig, y, "Reproduce the addendum")
        y = layout.paragraph(fig, y,
            "Validate: python3 make_addendum.py --validate-only\n"
            "Render: python3 make_addendum.py --output Local_Zoo_Corrections_Addendum_EN.pdf\n"
            "Validation uses the standard library; rendering uses Matplotlib. Checks cover profile sets, hashes and outcome totals. "
            "The generator never invokes inference or the original report generator.",
            size=9.1, width=107)
        y = layout.heading(fig, y, "Release evidence")
        y = layout.paragraph(fig, y,
            "Dataset: DATASET_AUDIT.md, changes.json and changed-cases.json.\n"
            "Corrections: corrected_case_comparison.csv and corrected_rerun_summary.json.\n"
            "Historical timing: HISTORICAL_TIMING.md; request/case JSONLs; summary CSV; provenance JSON.\n"
            "Streaming: raw/streaming-20261209/ (requests, prompts, metadata and summary).\n"
            "Offline checks: validation/ and the release's test logs. Failure review: failure_diagnostics.json.",
            size=8.6, width=112)
        y = layout.heading(fig, y, "Input fingerprints (SHA-256 prefixes)")
        fingerprints = [("Original fixture", ch["original_fixture_sha256"]),
                        ("Corrected fixture", ch["corrected_fixture_sha256"]),
                        ("Corrected rerun summary", data["input_hashes"][INPUTS["rerun"]]),
                        ("Streaming summary", data["input_hashes"][INPUTS["stream"]])]
        rows = [[label, digest[:32]] for label, digest in fingerprints]
        height = .115
        layout.table(fig, [.075, y-height, .85, height], ["Evidence", "First 32 hex characters; --validate-only prints full hashes"],
                     rows, [.41, .59], size=7.5)
        require(y-height >= .080, "Page 6 text overflows the content area")
        pdf.savefig(fig); plt.close(fig)


def self_test(directory):
    """Check that critical provenance/accounting corruptions fail closed, offline."""
    original = load_inputs(directory)
    validate(original)
    mutations = (
        ("profile mismatch", lambda d: d["rerun"]["profiles"].pop()),
        ("subset provenance", lambda d: d["rerun"].update(corrected_subset_sha256="0" * 64)),
        ("outcome accounting", lambda d: d["rerun"]["outcome_counts"].update(
            PASS=d["rerun"]["outcome_counts"]["PASS"] + 1)),
        ("failure diagnostic coverage", lambda d: d["diagnostics"]["cases"].pop()),
        ("incomplete streaming", lambda d: d["stream"].update(experiment_status="INCOMPLETE")),
        ("model pin mismatch", lambda d: d["stream_meta"]["selected_model"].update(digest="0" * 64)),
    )
    for label, mutate in mutations:
        candidate = deepcopy(original)
        mutate(candidate)
        try:
            validate(candidate)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid input accepted: " + label)
    print(f"PASS: real-input baseline plus {len(mutations)} rejection checks; no PDF or inference produced")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input-dir", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--report-date", type=date.fromisoformat, default=date(2026, 12, 9))
    parser.add_argument("--validate-only", action="store_true", help="Validate final inputs without importing Matplotlib")
    parser.add_argument("--self-test", action="store_true", help="Run offline input-corruption rejection checks only")
    parser.add_argument("--require-no-not-run", action="store_true", help="Fail if any corrected slot is NOT_RUN")
    args = parser.parse_args(argv)
    try:
        if args.self_test:
            self_test(args.input_dir)
            return 0
        data = load_inputs(args.input_dir)
        audit = validate(data)
        if args.require_no_not_run:
            require(data["rerun"]["outcome_counts"]["NOT_RUN"] == 0, "Corrected slots remain NOT_RUN")
        if args.validate_only:
            print(json.dumps(audit, indent=2))
            return 0
        output = args.output or args.input_dir / "Local_Zoo_Corrections_Addendum_EN.pdf"
        output = output.resolve()
        require(output.suffix.lower() == ".pdf", "Output must have a .pdf suffix")
        require(not output.exists(), f"Refusing to overwrite an existing PDF: {output}")
        output.parent.mkdir(parents=True, exist_ok=True)
        # Atomic publication prevents a partially rendered PDF from appearing final.
        temporary = output.with_name(output.name + ".partial")
        require(not temporary.exists(), f"Temporary render path already exists: {temporary}")
        try:
            render(data, temporary, args.report_date)
            temporary.replace(output)
        finally:
            if temporary.exists():
                temporary.unlink()
        print(json.dumps({"status": "PASS", "pages": PAGE_COUNT, "output": str(output),
                          "input_sha256": data["input_hashes"]}, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError, ImportError, StopIteration) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
