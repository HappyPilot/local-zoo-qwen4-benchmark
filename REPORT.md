# Technical report: Local Zoo Qwen4 benchmark

**Frozen measurement period:** December 5–6, 2026  
**Hardware:** NVIDIA RTX 5090 Laptop GPU, 24 GiB nominal VRAM  
**Runtime:** Ollama 0.40.21  
**Portable edition:** [English PDF report](Qwen4_Benchmark_Report_EN.pdf)

**Evidence:** [four original JSONL logs](results/raw/), [exact fixtures](cases-v2.json), [generator and scorer](eval_v2.py), [replay verification](analyze.py)

## Executive summary

Qwen4-35B-A3B Q4_K_M is technically viable on the test machine: it completed all 200 synthetic cases without an infrastructure exception. It passed 167 (83.5%) with a median decode rate of 86.46 tokens/s and 1,822.993 seconds of summed case wall time. Gemma 4 26B retained the best complete strict score on the shared 185 text cases (174/185, 94.1%), while GPT-OSS 20B scored 167/185 (90.3%).

Qwen4's strongest observed categories were restricted arithmetic code repair, arithmetic reasoning, needle retrieval, and synthetic vision. Its most important weaknesses were protocol compliance and agent control: all 25 memory cases failed the normalized exact-output requirement even though the expected literal decision appeared in each answer and required reads were made. Nine memory cases also issued erroneous tool calls. Eight additional failures concerned actual required simulated actions or recorded results.

Recommendation: keep the existing general-purpose baseline. Treat Qwen4 as a promising vision/reasoning and code-repair challenger; improve output/tool handling and test on harder independent tasks before promoting it to a default autonomous agent. **No Looped-Qwen4 result is available in this measurement set.**

## 1. Full-suite results and coverage

<!-- GENERATED_TABLE_START -->
| Model | PASS / scored | Score | ERROR | N/A | Unrecorded | Decode tok/s | Case min |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Gemma 4 26B | 179/200 | 89.5% | 0 | 0 | 0 | 94.0 | 29.8 |
| GPT-OSS 20B | 167/185 | 90.3% | 0 | 15 | 0 | 81.1 | 19.5 |
| Qwen3.8 27B | 170/200 | 85.0% | 0 | 0 | 0 | 63.8 | 34.0 |
| Qwen4 35B A3B | 167/200 | 83.5% | 0 | 0 | 0 | 86.5 | 30.4 |
| Devstral 24B | 150/185 | 81.1% | 0 | 15 | 0 | 28.0 | 13.4 |
| Qwen3-Coder 30B | 63/185 | 34.1% | 0 | 15 | 0 | 143.1 | 9.7 |
| Nemotron 30B | 124/161 | 77.0% | 2 | 0 | 37 | 109.7 | 17.8 |
<!-- GENERATED_TABLE_END -->

The denominator is PASS+FAIL. Three complete text-only models skip 15 vision cases each. Nemotron recorded 163 cases (124 PASS, 37 FAIL, 2 ERROR); 37 planned cases were not reached, including 15 vision fixtures. Its 77.0% score describes only the 161 scored cases, not a complete run. The log contains 1,363 full-run case records (1,316 scored, 2 ERROR, 45 NOT_APPLICABLE). The final pipeline finished, but Nemotron coverage is incomplete.

![Common text comparison](figures/common-text.png)

On the same 185 text cases: Gemma 174, GPT-OSS 167, Qwen3.8 159, Qwen4 152, Devstral 150, Qwen3-Coder 63. No missing scores are imputed. Compare the same subset rather than treating the differing full-suite denominators as a universal leaderboard.

## 2. Results by category

<!-- GENERATED_CATEGORY_START -->
| Model | code | agent | executive | companion | reason | context | vision | recovery |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Gemma 4 26B | 40/40 | 37/40 | 30/30 | 25/25 | 12/20 | 20/20 | 5/15 | 10/10 |
| GPT-OSS 20B | 33/40 | 39/40 | 29/30 | 25/25 | 16/20 | 20/20 | N/A | 5/10 |
| Qwen3.8 27B | 40/40 | 39/40 | 30/30 | 0/25 | 20/20 | 20/20 | 11/15 | 10/10 |
| Qwen4 35B A3B | 40/40 | 38/40 | 27/30 | 0/25 | 20/20 | 20/20 | 15/15 | 7/10 |
| Devstral 24B | 40/40 | 32/40 | 30/30 | 25/25 | 0/20 | 19/20 | N/A | 4/10 |
| Qwen3-Coder 30B | 40/40 | 0/40 | 0/30 | 0/25 | 0/20 | 20/20 | N/A | 3/10 |
| Nemotron 30B | 40/40 | 34/40 | 24/30 | 4/25 | 16/20 | 6/6* | Not run | Not run |

* Partial coverage; excluded from directly matched category comparisons.
<!-- GENERATED_CATEGORY_END -->

![Category heatmap](figures/categories.png)

Qwen4 passed 40/40 restricted code-repair cases, 38/40 tool-ledger cases, 27/30 executive cases, 20/20 arithmetic cases, 20/20 retrieval cases, 15/15 color-grid cases, and 7/10 recovery cases. It scored 0/25 under the memory family's exact-output criterion. The results are **synthetic**: a one-line arithmetic repair is not general software engineering; a color-grid task is not real GUI understanding.

Gemma's lower reasoning and vision scores are partly associated with output truncation. In the original traces, seven of its eight reason failures and nine of its ten vision failures ended with the generation cap; the other reason failure returned an incorrect answer and the other vision failure gave the correct color in verbose format. An equal-wall/equal-compute follow-up is needed. Qwen3.8 also passed all 20 arithmetic cases; all six complete text models are not directly comparable on vision.

## 3. Qwen4 failure analysis

| Failure class | Cases | Evidence |
|---|---:|---|
| Memory normalized-output mismatch | 25 | Expected exact decision present, required reads completed; 9 also contain erroneous tools |
| Agent record/lookup failure | 2 | agent-18, agent-34 |
| Executive action selection | 3 | executive-13, executive-19, executive-28: REQUEST_APPROVAL instead of expected RETRY |
| Recovery action selection | 3 | recovery-01, recovery-04, recovery-07: failed to end with verified RECONCILE |
| Total | 33 | Original grades preserved |

The memory failure interpretation is diagnostic, not a retroactive change to scores. Qwen3.8 also contains the expected literal decision plus required reads in all 25 memory cases but fails the exact-output criterion. The diagnostic checks literal presence and required reads; it is not a full independent semantic adjudication. A full semantic rescoring of all families remains future work.

In the original Qwen4 logs, the final answers commonly explain the current and archived values and then give the correct release code. This is acceptable natural language but violates a strict machine-to-machine contract. For autonomous systems, the extra tool calls and failed decisions are still meaningful. Qwen4 recorded 212 ERROR-returning tool calls, vs 42 for Gemma and 88 for GPT-OSS. The original grader's narrow exact-PASS false-success detector found zero Qwen4 instances, not a general hallucination guarantee.

Inspect the [original Qwen4 JSONL](results/raw/qwen4-v0.40.21-full.jsonl) and [per-case CSV](results/cases.csv) for each case ID, expected answer, final answer, flags and telemetry. Full tool traces are available in the JSONL.

## 4. Performance

<!-- GENERATED_PERFORMANCE_START -->
| Model | Exact format | ERROR tool replies | Code false-PASS | Peak VRAM GiB | Peak °C | Peak W | Min free RAM GiB |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Gemma 4 26B | 113/200 | 42 | 0 | 23.04 | 73 | 196.2 | 14.57 |
| GPT-OSS 20B | 139/185 | 88 | 1 | 21.43 | 73 | 198.7 | 22.55 |
| Qwen3.8 27B | 61/200 | 239 | 0 | 21.76 | 78 | 142.0 | 13.42 |
| Qwen4 35B A3B | 89/200 | 212 | 0 | 23.05 | 77 | 193.7 | 14.40 |
| Devstral 24B | 120/185 | 1 | 0 | 21.53 | 75 | 148.1 | 23.53 |
| Qwen3-Coder 30B | 24/185 | 387 | 0 | 22.42 | 75 | 163.7 | 23.16 |
| Nemotron 30B | 60/161 | 36 | 0 | 21.47 | 74 | 150.5 | 16.45 |
<!-- GENERATED_PERFORMANCE_END -->

![Decoding rates](figures/decode-speed.png)

The median decode rate and end-to-end case time measure different things. Qwen4 decoded at 86.46 tok/s and generated 105,246 tokens across the full run. It took 30.38 minutes of summed case time, versus Gemma's 29.84 minutes and GPT-OSS's 19.51 minutes. Do not infer that the fastest decoder is the best agent. For example, Qwen3-Coder is a fast decoder but has a low strict task success rate. Tasks per hour must be considered alongside correctness and coverage.

Qwen4 peak sampled system GPU memory was 23,599 MiB (23.05 GiB); peak temperature 77 C; peak power 193.71 W; minimum available system RAM 14,747 MiB (14.40 GiB). Power peaks are not total energy. A single post-run streaming READY probe gave 126 ms to the first nonempty thinking/answer chunk and 273 ms to the first answer chunk. These are not cold-start or latency-distribution estimates.

The Qwen4 imported blob total was 36,981,026,341 bytes (34.44 GiB), so the model package is larger than the laptop GPU's nominal VRAM. Exact device placement and per-tensor offload were not measured by the published benchmark. The original import validated six blob digests; the public sanitized receipt and original registry manifest are included. No model weights are redistributed.

## 5. Deployment interpretation

| Use case | Current evidence-based recommendation |
|---|---|
| General-purpose local assistant | Retain Gemma as the benchmark baseline; compare with GPT-OSS for text-only workloads |
| Vision and arithmetic | Evaluate Qwen4 on harder independent real-world tasks; simple test performance is strong |
| Coding | Compare Qwen4 on actual code defects and external test suites; restricted arithmetic code is only a smoke signal |
| Autonomous Executive/Companion | Do not promote Qwen4 as the default solely from these results; address format/tool and decision failures |
| Recurrent Intelligence (CRI) | Keep Qwen4 as a measured candidate for controlled recurrence research |

## 6. Threats to validity

The task corpus is synthetic and repetitive, test answers are now public, and the smoke screen overlaps the full run. Single fixed seed and native reasoning modes do not isolate architecture or quantify variability. The fixed 1,536-token generation budget affected some failures, and the tool schemas/format requirements can favor certain templates. Runs share GPU and system resources, and TTFT is one short probe. No independent holdout, general coding or complex planning benchmark, equal-FLOP study, multi-seed variance estimate, production deployment test, or 24-hour soak test is claimed. The original strict grades are preserved; diagnostic observations are clearly distinguished from them.

## 7. Next experiments

1. Freeze the current corpus as a regression set. Build a separate, unpublished holdout of difficult incident replay, genuine repository bugs, visual tasks, planning and reasoning.
2. Separate verified task outcome, semantic correctness, output-format compliance and tool discipline. Regrade old answers with a frozen policy for all models, not only the challenger.
3. Compare reasoning effort levels and generation caps on all eligible models, with matched wall-clock and compute budgets and multiple seeds.
4. Reproduce Looped-Qwen4 in an isolated compatible runtime. Establish stock/converted T=1 parity, then test adapter-only and T=2/T=3. Keep quantization, token budgets, prompts and evaluation constant; test additional optimizations separately.
5. Measure transfer, skill retention, resource cost and actual action accuracy before any CRI or production admission.

## 8. Evidence and reproducibility

See [methodology](METHODOLOGY.md) for exact protocol, metric definitions and limitations. [Run metadata](evidence/runs.json) preserves runtime, UTC timestamps, corpus hash, raw-file hashes and model digests. [SHA256SUMS](SHA256SUMS) protects the published snapshot. [analyze.py](analyze.py) regenerates tables and replays the original grades without executing model code. [hardware-snapshot.txt](evidence/hardware-snapshot.txt) records a later hardware/software snapshot; historical resource evidence is per case in the raw logs.

The original results are self-reported local experiment records, not third-party attestation. Integrity and consistency checks cannot prove where the observations were physically produced. The public data are intentionally limited to the synthetic benchmark and non-sensitive verification artifacts.
