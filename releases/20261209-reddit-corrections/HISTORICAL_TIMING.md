# Historical request and case timings

This document adds timing detail for the **same final case selection** published in the [December 8 release](../20261208-p0-p2/README.md). The measurements were extracted from archived traces; **no new inference was performed for this extraction**, and the original scores and records were not changed.

## Coverage

- **17 configurations**, each with 200 terminal case records: **3,400 records** in total.
- **3,220 scored cases:** 2,699 PASS and 521 FAIL. Every scored case has a model-request trace.
- **180 NOT_APPLICABLE vision cases:** retained as case records, without fabricated requests or zero-duration observations.
- **10,897 model requests**, selected from **16 archived source files** whose bytes matched the frozen source-hash manifest.

A model request is one call to the inference endpoint. A case can include several model requests and simulated tool operations. Request count, case count and tool-call count are therefore different quantities.

## Data and provenance

| File | Contents |
|---|---|
| [historical_request_timings.jsonl](historical_request_timings.jsonl) | One row per recorded model request, including counts, durations and exact source/trace positions |
| [historical_case_timings.jsonl](historical_case_timings.jsonl) | All 3,400 terminal cases, request counts, independent case wall time and complete request sums where available |
| [historical_timing_summary.json](historical_timing_summary.json) | Per-profile request/case statistics with recorded and missing counts |
| [historical_timing_summary.csv](historical_timing_summary.csv) | Compact profile statistics for analysis |
| [historical_timing_provenance.json](historical_timing_provenance.json) | Frozen input hashes, all 16 source hashes and the matching policy |
| [extract_historical_timings.py](extract_historical_timings.py) | Standard-library-only extractor and summary implementation |
| [test_extract_historical_timings.py](test_extract_historical_timings.py) | Eight focused offline regression tests |
| [validation/historical-tests.log](validation/historical-tests.log) | Actual test output and hashes of the tested extractor/test file |

Each selected public record is matched by **source file, model ID, case ID, status and exact final answer**. Category, tool trace, case wall time and token-count aggregates are then reconciled. This retains the published recovery overlays rather than choosing whichever historical attempt looks fastest.

The extractor rejects unmatched or ambiguous records, changed source hashes, aggregate discrepancies and unknown non-tool trace shapes. It does not substitute a different run or manufacture missing measurements. All 3,400 records matched successfully in this extraction.

The output preserves the source file, one-based source line and public-record line. Request rows also contain a one-based request index and zero-based source-trace index. Original metadata, run summaries, separate READY probes, superseded ERROR attempts and nested failed initial-context attempts are excluded.

## Per-profile observations

These are **workload diagnostics**, not a matched-prompt latency ranking. Profiles may produce different answers, numbers of turns and context lengths; multimodal profiles include vision cases while text-only profiles exclude them. Request medians weight each model request once; case medians weight each scored case once. The table retains source profile order rather than ranking configurations by latency.

| Configuration | Scored cases | Model requests | Median reported prompt tokens | Median prompt duration (s) | Median client request wall (s) | Median case wall (s) |
|---|---:|---:|---:|---:|---:|---:|
| Qwen4 35B-A3B | 200 | 763 | 709 | 0.100470 | 1.28610 | 6.2100 |
| Gemma 4 26B | 200 | 650 | 670 | 0.115534 | 1.49415 | 5.8195 |
| Qwen3.8 27B | 200 | 793 | 871 | 0.163400 | 1.37010 | 6.2820 |
| GPT-OSS 20B | 185 | 684 | 546 | 0.038493 | 0.97470 | 4.2810 |
| Qwen3-Coder 30B | 185 | 813 | 744 | 0.033341 | 0.29890 | 1.5420 |
| Devstral Small 2 24B | 185 | 592 | 410 | 0.051400 | 0.46980 | 1.9910 |
| Nemotron Lightning 30B | 185 | 663 | 745 | 0.080532 | 0.95880 | 4.8480 |
| Inkling 2 Mini | 200 | 749 | 718 | 0.103276 | 0.96820 | 5.6110 |
| Nemotron Bolt 74B | 200 | 615 | 787 | 0.961646 | 7.84910 | 32.7005 |
| Dory 4B ×1 (CPU) | 185 | 552 | 724 | 0.613579 | 19.43390 | 75.7190 |
| Dory 4B ×2 (CPU) | 185 | 548 | 724 | 0.978332 | 26.97025 | 108.1080 |
| Dory 4B ×4 (CPU) | 185 | 544 | 724 | 1.571711 | 39.84025 | 163.1340 |
| VarLoop ×1 | 185 | 583 | 648 | 0.069463 | 1.55350 | 6.1560 |
| VarLoop ×2 | 185 | 582 | 648 | 0.105525 | 1.79555 | 6.7150 |
| VarLoop ×3 | 185 | 590 | 648 | 0.168224 | 2.61270 | 10.1550 |
| VarLoop ×4 | 185 | 586 | 648 | 0.187258 | 2.66510 | 10.6990 |
| VarLoop ×5 | 185 | 590 | 648 | 0.230564 | 3.39120 | 12.9780 |

All durations in the table are **seconds**. Prompt durations are displayed to six decimal places, request wall times to five and case wall times to four; the linked JSON preserves the extracted values and unrounded summary statistics. Reported prompt-token counts are backend metrics, not an independent tokenizer or cache-miss measurement.

## What each measurement means

| Measurement | Historical source | Meaning and boundary |
|---|---|---|
| Reported prompt tokens | Request trace `prompt_eval_count` | Backend-reported input count; not a reconstructed exact tokenizer length or inferred cache-miss count |
| Prompt evaluation duration | Request trace `prompt_eval_duration_ns` | Recorded backend prompt-processing duration; seconds are obtained only by dividing recorded nanoseconds by 1,000,000,000 |
| Generated tokens | Request trace `eval_count` | Backend-reported generation count for that request |
| Generation duration | Request trace `eval_duration_ns` | Recorded backend generation duration |
| Client request wall time | Request trace `wall_s` → `client_request_wall_s` | Client-observed complete non-streaming request, including observed endpoint/proxy/network/backend delays and response handling |
| Case wall time | Original case `wall_s` → `case_wall_s` | Entire selected case attempt, including its requests, simulated tool handling and other observed harness overhead |
| Load duration | Request trace `load_duration_ns` | Backend-reported load timing when recorded; unavailable for the Dory adapter |
| Server total duration | Explicit total-duration field, if recorded | **Not recorded in these historical traces; null** |
| Cached prompt tokens | Explicit cached-token field, if recorded | **Not recorded in these historical traces; null** |
| Task-request TTFT | First-token timing event | **Not recorded for these non-streaming task requests; null** |

The historical harness recorded client request wall time to **four decimal places** and case wall time to **three**. A median of an even number of observations can require one additional decimal place. More displayed digits do not imply a more precise original clock measurement.

**Client request wall time, case wall time, backend prompt duration, server total duration and TTFT are not interchangeable.** Summing model-request durations does not reproduce the case boundary. Summing prompt, generation and load durations does not establish a missing server total. Prompt-processing duration alone does not establish time to the first delivered token.

No duration or token count was reconstructed by dividing another aggregate by rounded throughput. Cached tokens were not inferred from prompt length. Separate READY-probe TTFT values from original run summaries were not assigned to task requests.

### Dory compatibility mapping

Dory ran on CPU through a llama.cpp compatibility adapter. The archived adapter maps:

- `usage.prompt_tokens` → `prompt_eval_count`;
- `usage.completion_tokens` → `eval_count`;
- `timings.prompt_ms` → `prompt_eval_duration_ns`, by multiplying milliseconds by 1,000,000 and rounding;
- `timings.predicted_ms` → `eval_duration_ns` using the same unit conversion.

The extraction preserves those recorded adapter fields. It does not reinterpret `usage.prompt_tokens` as the number of uncached tokens actually processed, and it does not claim finer timing precision than the original milliseconds. Dory’s **1,644 request rows** have no recorded load duration.

## Missing values and aggregation

| Field | Recorded requests | Missing requests |
|---|---:|---:|
| Prompt token count | 10,897 | 0 |
| Prompt evaluation duration | 10,897 | 0 |
| Generated token count | 10,897 | 0 |
| Generation duration | 10,897 | 0 |
| Client request wall time | 10,897 | 0 |
| Load duration | 9,253 | 1,644 |
| Server total duration | 0 | 10,897 |
| Cached prompt-token count | 0 | 10,897 |
| Task-request TTFT | 0 | 10,897 |

In JSON, **null means unrecorded or unavailable**, not zero. Explicitly recorded zero values remain zero. The CSV represents unavailable values as empty cells.

For a case, a summed measurement is present only when there is at least one request and all requests have that measurement. A partially observed total remains null. N/A cases have zero model requests but null timing/count aggregates, rather than pretending that an inference completed instantly.

The summary reports `recorded` and `missing` counts beside each metric. Its `sum_recorded` is the sum of available observations; it is not an assertion that missing observations cost no time. Decode performance and correctness remain separate: a fast unsuccessful response is still a failed task.

## Reproduction and verification

From this release directory, run the eight offline tests:

```bash
python3 -B -m unittest -v test_extract_historical_timings.py
```

The linked [test log](validation/historical-tests.log) records an actual successful run. The tests cover request/tool separation, recovery selection, exact-final and duplicate matching, missing values versus zero, N/A cases, aggregate reconciliation, source hash protection and rejection of archive path escapes.

To reproduce extraction, obtain the original archived JSONL files at their source-relative paths, with the hashes listed in the provenance and frozen December 8 source manifest:

```bash
python3 -B extract_historical_timings.py   --archive-root /path/to/original-archive   --output-dir /path/to/new-output
```

The default frozen inputs are the neighboring `../20261208-p0-p2/` files: `case_records.jsonl`, `profiles.json` and `source-manifest.json`. Use `--help` to override those paths. The extractor reads the original archive and old release without modifying them; choose a separate output directory to preserve an existing derived package.

**Not every original archive file is redistributed.** The source hashes identify inputs but do not supply their bytes. Full source-to-output regeneration therefore requires access to those archives. The published request/case files are sufficient to recompute the summary with the included `summarize` function:

```bash
python3 -B - <<'VERIFY'
from pathlib import Path
import json
from extract_historical_timings import read_jsonl, summarize

root = Path(".")
requests = [row for _, row in read_jsonl(root / "historical_request_timings.jsonl")]
cases = [row for _, row in read_jsonl(root / "historical_case_timings.jsonl")]
published = json.loads((root / "historical_timing_summary.json").read_text())
assert summarize(requests, cases) == published
print("HISTORICAL_TIMING_SUMMARY_PASS")
VERIFY
```

The implementation uses Python 3.10+ and only the standard library. Extraction cost is linear in source bytes and trace entries; memory holds the source records.

Validation performed for this package: all frozen input/source hashes checked during extraction; all selected records reconciled; repeat extraction produced byte-identical outputs; copied artifacts matched their source SHA-256 hashes; the public derived summary and final-selection coverage were reconciled; the eight offline tests passed. These checks establish internal consistency and traceability, not an independent repetition of inference or external attestation of hardware/cache behavior.
