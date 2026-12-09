# Local Zoo — December 9 correction and timing addendum

**Dataset v2.1: eight prompt-only corrections. Eleven configurations rerun on those eight cases. Eighteen separate streaming measurements.**

This is a separate correction release based on the frozen [December 8 release](../20261208-p0-p2/README.md), commit `d7c50257ae45adedbb44a9532a581909fcaa7c70`. The old fixture, keys, scorer, 3,400 final case records and PDFs are preserved byte-for-byte. This release does not replace their numbers with a mixed old/new leaderboard.

## Reports and evidence

| Artifact | Purpose |
|---|---|
| [English PDF addendum](Local_Zoo_Corrections_Addendum_EN.pdf) | Dataset fixes, actual reruns, historical timing extraction and the separate streaming experiment |
| [Complete v2.1 dataset](cases-v2.1.json) / [eight changed cases](changed-cases.json) | 200 cases, with 192 unchanged and zero key changes |
| [Wording audit](DATASET_AUDIT.md) / [exact changes and arithmetic proofs](changes.json) | Before/after wording and bounded review of similar instructions |
| [Corrected-case summary CSV](corrected_rerun_summary.csv) / [JSON](corrected_rerun_summary.json) | All 17 configurations, actual outcomes and explicit skips |
| [Per-case old/new comparison](corrected_case_comparison.csv) / [raw reruns](raw/corrected-cases/) | All 136 configuration/case slots; 88 new model answers |
| [Historical four-case sensitivity](sensitivity.csv) / [JSON](sensitivity.json) | Existing records with four disputed IDs excluded; no new inference |
| [Historical timing report](HISTORICAL_TIMING.md) / [request JSONL](historical_request_timings.jsonl) / [case JSONL](historical_case_timings.jsonl) | Recorded prompt counts, prompt processing and full request/case wall times |
| [Streaming report](STREAMING_TTFT.md) / [raw HTTP and stream events](raw/streaming-20261209/requests.jsonl) / [summary](raw/streaming-20261209/summary.json) | One pinned Gemma model, two prompt lengths and three model/cache states |
| [Execution evidence](execution_provenance.json) / [availability](availability.json) | Runtime/environment, original pins, restoration scope and operational attempts |
| [Validation record](VALIDATION.md) / [checksums](SHA256SUMS) | Actual checks, their scope and integrity manifests |

## 1. What changed in the dataset

The repetition-scope defect is confirmed in `reason-05`, `reason-10`, `reason-15` and `reason-20`. In the old `reason-20`, applying “twice” only to subtraction gives **982**, while repeating the complete multiply/subtract pair gives **4986**. The key already expected the latter.

The corrected task is explicit:

> Start with a current value of 204. Repeat the following two-step operation twice: multiply the current value by 5, then subtract 19. What is the final integer? Reply with integer only.

The calculation is `204 → 1020 → 1001 → 5005 → 4986`; the key is unchanged.

The review also confirmed a separate wording defect in `reason-04`, `reason-09`, `reason-14` and `reason-19`: the tasks called stages “equal” despite different durations. Their new wording states that A and B start at time zero and C starts only after both finish. Their existing `max(A, B) + C` keys remain unchanged.

All 200 prompts were scanned for related repetition/sequencing wording; all 20 reasoning keys were independently checked. The audit does not claim to prove that every natural-language ambiguity has been eliminated. [Exact scope and tests](DATASET_AUDIT.md).

## 2. Actual rerun of the changed eight cases

**88 new scored answers: 77 PASS, 11 FAIL, zero ERROR. Eleven configurations completed all eight cases. Six configurations were explicitly skipped, accounting for 48 unattempted slots.**

The old and new columns below use the same eight IDs with their respective old/new wording. They are not full-suite scores.

| Configuration | Original wording, selected 8 | Corrected wording, actual rerun | Status |
|---|---:|---:|---|
| Qwen4 35B-A3B | 8/8 | 8/8 | COMPLETED |
| Gemma 4 26B | 1/8 | 5/8 | COMPLETED |
| Qwen3.8 27B | 8/8 | 8/8 | COMPLETED |
| GPT-OSS 20B | 4/8 | 8/8 | COMPLETED |
| Qwen3-Coder 30B | 0/8 | SKIPPED (8) | SKIPPED |
| Devstral Small 2 24B | 0/8 | 0/8 | COMPLETED |
| Nemotron Lightning 30B | 4/8 | SKIPPED (8) | SKIPPED |
| Inkling 2 Mini | 4/8 | 8/8 | COMPLETED |
| Nemotron Bolt 74B | 4/8 | SKIPPED (8) | SKIPPED |
| Dory 4B ×1 | 1/8 | SKIPPED (8) | SKIPPED |
| Dory 4B ×2 | 1/8 | SKIPPED (8) | SKIPPED |
| Dory 4B ×4 | 4/8 | SKIPPED (8) | SKIPPED |
| VarLoop ×1 | 4/8 | 8/8 | COMPLETED |
| VarLoop ×2 | 4/8 | 8/8 | COMPLETED |
| VarLoop ×3 | 5/8 | 8/8 | COMPLETED |
| VarLoop ×4 | 7/8 | 8/8 | COMPLETED |
| VarLoop ×5 | 7/8 | 8/8 | COMPLETED |

Skipped weights were previously retired during disk cleanup: Qwen3-Coder 30B, Nemotron Lightning 30B, Nemotron Bolt 74B, and Dory ×1/×2/×4. They were not downloaded again. This is a local availability limitation, not a claim that the models can never be reproduced. Their missing blob identities and reasons are retained in [availability.json](availability.json).

VarLoop ×1/×2/×3/×5 were reconstructed temporarily from the preserved base and archived metadata. Full restored weight SHA-256 values matched the original archived blob identities. VarLoop ×4 and the other available models reused installed weights. All 11 live reruns passed exact model-digest and Ollama-version checks before generation; no replacement model version was accepted.

### Interpreting the remaining failures

The unchanged scorer requires the final response to satisfy the integer-only contract as well as the answer key. **FAIL is not always an arithmetic error.**

- Gemma: two empty final answers reached the existing 1,536-token generation cap; one answer correctly calculated 177 but included explanatory prose.
- Devstral: four answers gave an incorrect numeric result; four reached the correct number but included explanations that violated the output contract.

These are diagnostic observations from all 11 failing responses, recorded with source hashes in [failure_diagnostics.json](failure_diagnostics.json). No score was changed by this manual review.

### Rerun configuration and limits of reproduction

The runs used the frozen December 8 grader and request settings: Ollama **0.40.21**, exact original model digests, temperature **0**, seed **42**, context **8192**, maximum **1536 generated tokens per request**, native thinking defaults, non-streaming replies, and `keep_alive=15s`. The new runner snapshots each request before later history mutation and records both server fields and client wall time. The raw captures omit separate thinking text while preserving its character count.

Execution used a dedicated loopback Ollama instance on the same RTX 5090 Laptop host, admitted through the existing process-bound GPU coordinator. The new server used flash attention, `q8_0` KV cache, one parallel request, one loaded model and the recorded 8 GiB GPU-overhead setting. Existing background GPU services remained running. OS/disk page caches were uncontrolled. The original run did not record every placement/cache setting per case, so identical weights and request settings do not establish identical physical execution conditions or causal attribution to wording alone.

The first correction-launch attempt stopped at a port-bind preflight before GPU admission or any model request. A separate retained attempt completed after the port was confirmed free. This is recorded as an operational abort, not a model failure or discarded answer. [Execution evidence](execution_provenance.json).

## 3. Sensitivity of the historical ranking

Excluding only `reason-05/-10/-15/-20` from the original common-182 records gives:

| Configuration | Original common-182 | Historical four-case exclusion |
|---|---:|---:|
| VarLoop ×4 | 178/182 | **175/178** |
| VarLoop ×5 | 178/182 | **175/178** |
| VarLoop ×3 | 175/182 | **174/178** |

This reproduces the supplied cross-check exactly. The other four corrected stage tasks remain included in this particular sensitivity calculation. It is a derivation from old answers, **not a corrected-dataset rerun result**. The complete [17-profile sensitivity table](sensitivity.csv) also shows that Qwen4 and Devstral exchange relative positions on this exclusion-only view.

## 4. Historical prompt tokens and request timing

The original final selection was matched to the preserved raw sources: **3,400 terminal cases, including 3,220 scored cases and 180 vision N/A records; 10,897 model requests across all 17 configurations.** Multi-turn cases contribute multiple requests.

Every extracted model request has its recorded prompt token count, prompt processing duration and full client request wall time. Values come from original fields, not inversions of rounded tokens/second. Per-case wall time is retained separately from the sum of request wall times. Dory's prompt count follows its recorded `usage.prompt_tokens` compatibility mapping.

**Historical scored-request TTFT is UNKNOWN.** Those requests used non-streaming responses. Historical server total duration and cached-token counts were also not retained; all remain null. The old standalone READY probes do not reconstruct benchmark-prompt TTFT. See the [17-profile timing table, definitions, field mapping and source matching](HISTORICAL_TIMING.md).

## 5. Separate streaming measurements on RTX 5090

This experiment used only **Gemma 4 26B Q4_K_M**, with one pinned digest and consistent settings: `num_ctx=8192`, `num_predict=64`, `num_batch=512`, temperature 0, seed 42, `think=false`, `keep_alive=5m`. It is independent of the scored rerun, which retained native thinking defaults.

Each row has **three observations**. TTFT below measures elapsed time from immediately before sending the request to client receipt of the first nonempty generated stream fragment; it is not an internal GPU token timestamp. Prompt processing and full request wall time are separately measured. All times are seconds; TTFT shows median (minimum–maximum), and the other time columns show medians.

| Prompt | Model/cache state | Input tokens | Cached tokens | Client TTFT, s | Prompt processing, s | Full request, s |
|---|---|---:|---:|---:|---:|---:|
| Short | Model unloaded; fresh prompt | 18 | 0 | 4.649 (3.753–19.564) | 0.150 | 4.676 |
| Short | Model warm; fresh prompt | 18 | 0 | 0.152 (0.145–0.235) | 0.149 | 0.179 |
| Short | Model warm; repeated prompt | 18 | 13 | 0.022 (0.022–0.024) | 0.019 | 0.039 |
| Long | Model unloaded; fresh prompt | 4976 | 0 | 5.362 (5.189–5.858) | 1.528 | 5.384 |
| Long | Model warm; fresh prompt | 4976 | 0 | 1.536 (1.514–1.544) | 1.526 | 1.558 |
| Long | Model warm; repeated prompt | 4976 | 4975 | 0.039 (0.039–0.050) | 0.030 | 0.046 |

All 18 planned measurements completed and were independently reconciled against the raw events. “Cold” means the model was absent from `/api/ps` before the request. It does **not** mean the OS/disk cache was cold. The initial **19.564-second** first-fragment observation is retained; it included a reported 19.300-second model load. It was not removed as an outlier.

The repeated long prompt reused **4,975 of 4,976 input tokens**; its approximately 39 ms median cannot represent fresh-prompt latency. Ollama reported `size_vram == size == 17,270,738,777` bytes in all loaded snapshots; this is allocation evidence, not per-operation GPU profiling. The experiment supports no cross-model latency ranking and supplies no retroactive TTFT for the old benchmark. [Full protocol, ranges, raw payloads and cache evidence](STREAMING_TTFT.md).

## 6. What conclusions change

The old restricted text ranking is sensitive to these prompt defects. VarLoop ×4/×5 remain tied at the top in the requested four-case exclusion, but their lead over ×3 shrinks from three passed cases to one. On the newly corrected eight-case subset, **all five VarLoop depths now tie at 8/8**; these tasks do not support a depth advantage.

The corrected wording also produced higher strict scores for GPT-OSS, Inkling and Gemma in this rerun. Qwen4 and Qwen3.8 remained 8/8. Devstral remained 0/8 under the strict output contract, with the arithmetic-versus-format distinction above. A single before/after observation on a shared host does not establish a general model improvement or isolate wording as the sole cause.

The separate code/tool/memory/vision results were not rerun. They remain historical evidence rather than newly confirmed performance. This addendum therefore weakens strong claims based on the disputed arithmetic tasks, but does not establish a replacement full-suite model ranking or justify changing production routing on its own.

## 7. Reproduction and preservation

```sh
python3 build_dataset.py
python3 analyze_corrections.py
python3 -B -m unittest discover -s tests -v
python3 -B -m unittest -v test_extract_historical_timings.py
```

The GPU lifecycle tests require Linux and use fake services, not real inference. Historical extraction from source requires the separately preserved original archive; published extracted JSONL files permit summary recomputation without that archive. The actual GPU rerun and streaming commands, safety boundary and input pins are documented in their scripts and [execution evidence](execution_provenance.json). Do not point the unload/reload streaming protocol at a shared production endpoint.

A full 17-configuration, 200-case rerun of v2.1 was **NOT_RUN**. Six corrected-case profiles were **SKIPPED** for absent local weights. Historical per-request TTFT is **UNKNOWN**. These limits remain explicit rather than being filled with inferred or stitched scores.

This correction responds to owner-supplied reports from [r/LocalLLM](https://www.reddit.com/r/LocalLLM/comments/1yg3att/comment/19ttq8tvh1hxc/) and [r/ollama](https://www.reddit.com/r/ollama/comments/1yg3c4u/comment/19ttt9ctfxwkh/). The linked comments were not independently retrievable during this revision; the findings above were verified against the corpus and preserved/live evidence. Official API references: [chat metrics](https://docs.ollama.com/api/chat), [streaming](https://docs.ollama.com/api/streaming), and [model loading/unloading](https://docs.ollama.com/faq).
