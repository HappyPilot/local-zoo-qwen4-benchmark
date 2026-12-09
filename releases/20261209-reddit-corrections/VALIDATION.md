# Validation and evidence boundaries

All checks below were performed for the separate December 9 correction. A software-test PASS does not imply that every model answer passed the frozen scorer.

## Deterministic software checks

| Check | Result | Evidence |
|---|---|---|
| Dataset wording, unchanged keys, all 20 reasoning oracles, exact eight-case scope and four-case sensitivity | **PASS — 12 tests** | [dataset-tests.log](dataset-tests.log), [tests](tests/test_dataset.py) |
| Changed-case runner: input/runtime/model pins, original settings/scorer, immutable captures, missing values, failure preservation | **PASS — 8 tests** | [changed-runner-tests.log](changed-runner-tests.log), [tests](tests/test_changed_runner.py) |
| Corrected-case aggregation: all 136 slots, old/new replay, missing/skipped/error states, duplicates and contradictory evidence | **PASS — 9 tests** | [correction-analysis-tests.log](correction-analysis-tests.log), [tests](tests/test_correction_analysis.py) |
| Historical extraction: exact source selection, request/tool distinction, missing versus zero, no inferred timings | **PASS — 8 tests** | [historical-tests.log](validation/historical-tests.log), [tests](test_extract_historical_timings.py) |
| Streaming measurement: real local NDJSON arrival before final response, options/state accounting, pin/cache checks, no overwrite | **PASS — 14 tests** | [streaming-probe-tests.log](streaming-probe-tests.log), [tests](tests/test_streaming_probe.py) |
| GPU admission controller: fake-service/subprocess normal completion, denial, heartbeat/SIGTERM preemption, detached-child cleanup, unrelated-process preservation | **PASS — 5 Linux tests** | [admission-tests.log](validation/admission-tests.log), [tests](tests/test_admitted_experiment.py) |

These are **56 distinct unittest cases**. The consolidated Mac run passed 43 discovery tests and skipped the five Linux-only lifecycle tests; the separate historical module passed eight more. The five lifecycle tests passed on Linux, using fake services and synthetic processes. They did not use a GPU. [Consolidated Mac output](validation/consolidated-offline-tests.log).

## Archived and live-result validation

| Evidence set | Result | What was actually established |
|---|---|---|
| Frozen December 8 replay | **PASS** | 17 profiles, 3,400 selected cases and 136 category rows reconcile with the frozen scorer; the script also checks its separate Sigma/Base records. [Log](validation/original-release-replay.log) |
| Historical timing extraction | **PASS** | All 3,400 final cases matched exact selected sources; 3,220 scored cases yielded 10,897 model requests across 16 source files. Counts and retained durations reconcile. [Provenance](historical_timing_provenance.json) |
| Corrected model responses | **COMPLETED, with model FAILs** | Eleven profiles × eight cases = 88 actual answers: 77 PASS, 11 FAIL, zero infrastructure ERROR. [Replayed analysis](validation/corrected-rerun-analysis.log) |
| Missing corrected-case profiles | **SKIPPED — 6 profiles / 48 slots** | Qwen3-Coder, Lightning, Bolt and Dory ×1/×2/×4 weights were absent locally after earlier retirement; no replacement/download was used. [Availability](availability.json) |
| Streaming experiment | **PASS — 18/18 valid measurements** | Two fixed prompts × three states × three repeats, one pinned Gemma model. Before/after model state, payload hashes, event order and every summary statistic reconcile independently. [Validator](validate_streaming_results.py), [log](validation/streaming-results-validation.log) |
| Manual failure diagnostics | **Reviewed; no score changes** | All 11 FAIL records are covered once: two cap endings, five correct-number format violations and four incorrect numeric results. Source hashes/finals/counters match. [Evidence](failure_diagnostics.json) |
| PDF inputs and rendering | **PASS** | Real-input validation plus six intentional corruption-rejection checks; six A4 pages rendered with existing Matplotlib, all inspected visually. Final page 5 explicitly separates prompt duration from TTFT/full request time. [Build](validation/pdf-build.log), [visual review](validation/pdf-visual-review.log) |
| Original release integrity | **PASS** | Every tracked file under the December 8 release remains byte-for-byte equal to the base commit. The root original fixture and grader are unchanged. Final file/link/hash checks are in [publication integrity](validation/publication-integrity.log). |
| Temporary model restoration cleanup | **PASS** | Four experiment-owned reconstructed weight files were removed after both experiment servers and their children exited. Original weights/base and evidence remain. [Receipt](temporary_storage_cleanup.json) |

The first corrected-run launch aborted at a port-bind preflight before claiming a GPU reservation or issuing any model request. It was retained as a separate operational attempt, followed by the successful attempt. It contributes no discarded model answer. [Execution provenance](execution_provenance.json).

The initial optional Jev controller review returned an escalation/test-gap signal before lifecycle tests existed. The concrete independent review findings were corrected and covered by the recorded five Linux tests. Jev is an uncalibrated second opinion, not a substitute for source review, deterministic tests or observed results. [Initial review](validation/jev-admission-initial-review.json).

The final [Jev review](validation/jev-final-review.json) did **not** auto-accept the release: it marked four claims verified, one sensitivity claim unsupported, and one streaming claim contradicted with low confidence, without an explanatory counterexample. The separate sensitivity data had not been included in that review bundle. A focused [source reconciliation](validation/jev-evidence-reconciliation.log) directly recomputed the three sensitivity counts and verified all 18 streaming trials, actual event timestamps, prompt counts and model/cache states. These deterministic observations support the report; no Jev PASS is claimed and the reviewer was not rerun to obtain a different verdict.

## Explicit limits

- **UNKNOWN:** TTFT of the historical scored non-streaming requests. Historical server total duration and cached-token counts were not recorded either; they remain null.
- **NOT_RUN:** a new full 17-configuration × 200-case v2.1 benchmark.
- **NOT_RUN:** fresh latency comparisons across all 17 configurations.
- **UNCONTROLLED:** OS/disk page cache, shared background GPU services, and original per-case placement/cache conditions that were not archived.
- The historical four-task exclusion is a sensitivity calculation only.
- The new corrected-eight scores are not mixed into the old full-suite scores.
- The streaming result is client receipt of the first generated fragment, not an internal GPU timestamp. A model-unloaded start is not an OS-cache-cold start.
- Standalone offline tests validate code/data invariants; they do not make the synthetic tasks representative of general coding, agents, vision or reasoning.

## Reproduction

From this release directory:

~~~sh
python3 -B -m unittest discover -s tests -v
python3 -B -m unittest -v test_extract_historical_timings.py
python3 analyze_corrections.py
python3 validate_streaming_results.py
python3 make_addendum.py --validate-only --require-no-not-run
python3 make_addendum.py --self-test
# Rendering preserves existing PDFs; choose a fresh output path.
python3 make_addendum.py --output /tmp/Local_Zoo_Corrections_Addendum_EN.pdf
~~~

Historical source re-extraction additionally needs the original archive paths identified by the provenance manifest. The published extracted records support independent recomputation of the summary without those private archive locations.
