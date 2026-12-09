# Local Zoo — local LLM benchmark

**17 full-suite configurations · 200 planned cases each · 3,400 finalized case records.**

Measured December 5–7, 2026; original combined results published December 8, 2026.

## December 9 correction: dataset v2.1 and measured timing

**[Read the correction report](releases/20261209-reddit-corrections/README.md)** · [English PDF addendum](releases/20261209-reddit-corrections/Local_Zoo_Corrections_Addendum_EN.pdf) · [raw corrected-case answers](releases/20261209-reddit-corrections/raw/corrected-cases/)

The wording audit confirmed four ambiguous repetition tasks and four inconsistent stage descriptions. Dataset v2.1 changes those eight prompts, preserves every answer key and leaves 192 cases unchanged. The original release and its full-suite figures below remain historical evidence.

The corrected eight-case subset was rerun on **11 exact pinned configurations: 88 answers, 77 PASS, 11 FAIL and zero infrastructure ERROR**. Six profiles had previously retired local weights and are explicitly skipped. All five VarLoop depths now score 8/8 on this subset; the original four-case exclusion sensitivity is separately **175/178 for ×4/×5 and 174/178 for ×3**. Neither result is a new full-suite leaderboard. [All old/new subset scores and limitations](releases/20261209-reddit-corrections/README.md#2-actual-rerun-of-the-changed-eight-cases).

Historical scored responses were non-streaming, so **their TTFT is unknown**. The addendum publishes actual recorded prompt tokens, prompt processing and full client request wall times for **10,897 historical requests**. A separate **18-measurement Gemma 4 streaming experiment** distinguishes model-unloaded, warm/fresh-prompt and warm/repeated-prompt states, with actual cache counts and client first-fragment timestamps. [Historical timing](releases/20261209-reddit-corrections/HISTORICAL_TIMING.md) · [Streaming results and raw evidence](releases/20261209-reddit-corrections/STREAMING_TTFT.md).

The complete benchmark combines seven original reference profiles with ten challenger profiles: Inkling 2 Mini, Nemotron Bolt, five VarLoop depths and three Dory depths. The main test system has an RTX 5090 Laptop GPU and 64 GB RAM; Dory used a pinned **CPU compatibility build**. These are 17 runtime/model configurations, not 17 distinct models.

This repository contains the frozen synthetic corpus, deterministic grader, final per-case evidence, exact runtime/model profiles, summary tables and English technical reports. The original December 5–6 snapshot is retained as historical evidence.

## Reports and data

| Resource | Contents |
|---|---|
| **[December 9 correction and timing addendum](releases/20261209-reddit-corrections/README.md)** / [PDF](releases/20261209-reddit-corrections/Local_Zoo_Corrections_Addendum_EN.pdf) | Separate corrected dataset, actual eight-case reruns, explicit skips, historical request timings and streaming TTFT |
| [Dataset v2.1](releases/20261209-reddit-corrections/cases-v2.1.json) / [exact changes](releases/20261209-reddit-corrections/changes.json) | Eight prompt-only corrections; unchanged keys and scorer |
| **[Combined benchmark report — English PDF](releases/20261208-p0-p2/Combined_Local_Model_Benchmark_Report_EN.pdf)** | Final reference and challenger results, plus the separate November comparison |
| [Detailed P0–P2 report — English PDF](releases/20261208-p0-p2/P0-P2_Detailed_Benchmark_Report_EN.pdf) | Challenger configurations, recovery work, Sigma experiments and limitations |
| [Complete release and methodology notes](releases/20261208-p0-p2/README.md) | Frozen December 8 evidence package |
| [Environment and model configuration](releases/20261208-p0-p2/ENVIRONMENT.md) | Hardware, runtimes, quantization, request settings and profile exceptions |
| [Final scores (CSV)](releases/20261208-p0-p2/summary.csv) / [JSON](releases/20261208-p0-p2/summary.json) | All 17 configurations, timing, coverage and tool-error aggregates |
| [Category results (CSV)](releases/20261208-p0-p2/categories.csv) | All 136 configuration/category rows |
| [Final case records (JSONL)](releases/20261208-p0-p2/case_records.jsonl) | All 3,400 terminal case records, including explicit vision exclusions |

## Test environment and configuration

| Component | Configuration |
|---|---|
| Host | MSI Stealth A16 AI+ A3XWJG |
| CPU | AMD Ryzen AI 9 HX 370; 12 cores / 24 logical CPUs |
| GPU | NVIDIA GeForce RTX 5090 **Laptop GPU**, 24,463 MiB reported VRAM |
| Memory | 64 GB installed RAM; approximately 60.91 GiB OS-visible; approximately 2 GiB swap |
| OS | Linux `7.0.0-44-generic`, x86_64; later inventory identifies Ubuntu 26.04.1 LTS |
| NVIDIA driver | `595.99.02` |
| Host Python / main engine | Python `3.14.4`; Ollama `0.40.21` |
| Execution conditions | Shared host, local SSD, existing GPU admission proxy, sequential cases |

GPU, driver, kernel, memory and Python values come from the [December 6 publication snapshot](evidence/hardware-snapshot.txt). Chassis, CPU and Ubuntu release were identified by **later inventory on December 8**; they were not logged per case.

**Scored Ollama requests:** temperature `0`, seed `42`, default context `8192`, retrieval contexts `8192/16384/32768`, maximum **1536 generated tokens per request**, up to **8 model/tool turns per case**, `keep_alive=15s`, non-streaming output. Native reasoning defaults were retained. A shared per-request token cap is not an equal-compute or whole-task budget.

| Configuration exception | Why it matters |
|---|---|
| VarLoop ×1–×5 | IQ4_NL weights with fixed loop counts 1–5; text-only profiles |
| Dory ×1/×2/×4 | **CPU**, pinned llama.cpp, Q5_K_M, fixed 32768 context, 6 threads, f16 KV cache |
| Bolt | IQ2_XXS, drafter disabled, `num_gpu=24` and `num_batch=128` |
| Bolt / Lightning recovery | Three retrieval IDs expanded from 8192 to 16384; excluded from every profile's common182 score |
| Sigma | Separate BF16/PyTorch experiment with a 128-token Instruct cap; excluded from the main ranking |

See the **[complete environment and per-model configuration](releases/20261208-p0-p2/ENVIRONMENT.md)** for all 17 weight formats, sampler/cache exceptions, exact source references and the Qwen4 tag/parameter-metadata discrepancy. [Selected configuration evidence](releases/20261208-p0-p2/config-evidence.json) and [exact model digests](releases/20261208-p0-p2/profiles.json) are provided alongside it. Unrecorded CUDA/toolchain and per-case placement settings are identified explicitly.

## Main findings — original December 8 release

- **VarLoop ×4 and ×5 lead the shared text comparison:** both passed **178/182 (97.80%)**, and 181/185 across all text cases. ×4 decoded at a median **54.51 tok/s**, versus 43.29 for ×5, with zero ERROR-returning tool replies versus four. This is one measured run per configuration.
- **Gemma 4 26B passed 171/182 shared text cases**, including 30/30 executive, 25/25 companion and 10/10 recovery cases. Its full multimodal score is 179/200.
- **Qwen3.8 27B and Qwen4 35B-A3B passed all 20 arithmetic cases.** Both scored 0/25 on the strict companion fixtures; output and tool-use requirements matter alongside answer content.
- **Inkling 2 Mini and Qwen4 passed all 15 synthetic vision cases.** Those cases use generated color grids; they do not establish camera or GUI performance.
- **Devstral Small 2 passed all 40 restricted code-repair cases**, but scored 0/20 on the separate arithmetic family. The code tasks exercise bounded arithmetic-function repairs, not general software engineering.
- **Lightning is now complete:** 141/185, with 15 vision exclusions. Bolt and Dory recovery runs are also complete. Every full-suite configuration has 200 terminal records and zero remaining infrastructure ERROR rows.

The tables below are derived from the [final summary](releases/20261208-p0-p2/summary.json) and [category data](releases/20261208-p0-p2/categories.json).

## Original December 8 results — all 17 configurations

The ranking uses the **same 182 text case IDs for every configuration**. It excludes all 15 vision cases and three retrieval cases (`context-03`, `context-08`, `context-18`) where Bolt and Lightning required expanded-context recoveries. Full-suite counts retain those three cases and include vision only for multimodal profiles.

| Configuration | Common text PASS | Common text score | Full-suite PASS / scored | Median decode tok/s |
|---|---:|---:|---:|---:|
| VarLoop ×4 | 178/182 | 97.80% | 181/185 | 54.51 |
| VarLoop ×5 | 178/182 | 97.80% | 181/185 | 43.29 |
| VarLoop ×3 | 175/182 | 96.15% | 178/185 | 55.97 |
| Gemma 4 26B | 171/182 | 93.96% | 179/200 | 94.00 |
| Nemotron Bolt 74B | 169/182 | 92.86% | 186/200 | 12.01 |
| VarLoop ×2 | 166/182 | 91.21% | 169/185 | 89.11 |
| GPT-OSS 20B | 164/182 | 90.11% | 167/185 | 81.14 |
| Inkling 2 Mini | 163/182 | 89.56% | 181/200 | 100.96 |
| VarLoop ×1 | 163/182 | 89.56% | 166/185 | 130.60 |
| Qwen3.8 27B | 156/182 | 85.71% | 170/200 | 63.78 |
| Qwen4 35B-A3B | 149/182 | 81.87% | 167/200 | 86.46 |
| Devstral Small 2 24B | 148/182 | 81.32% | 150/185 | 27.96 |
| Dory 4B ×1 (CPU) | 138/182 | 75.82% | 141/185 | 17.97 |
| Dory 4B ×4 (CPU) | 138/182 | 75.82% | 141/185 | 7.81 |
| Nemotron Lightning 30B | 138/182 | 75.82% | 141/185 | 111.34 |
| Dory 4B ×2 (CPU) | 135/182 | 74.18% | 138/185 | 12.40 |
| Qwen3-Coder 30B | 60/182 | 32.97% | 63/185 | 143.10 |

**How to read the table:** full-suite denominators are 185 for text-only profiles and 200 for multimodal profiles, so those raw percentages are not a common ranking. Common-text scores match task IDs, but **do not equalize compute, quantization, native reasoning, context settings or execution hardware**. Dory ran on CPU with a 32k context; its speed is not a GPU comparison. Median decode rate is measured per scored case, not end-to-end task throughput.

The final release replaces only originally missing or ERROR records with completed recovery attempts. Original PASS and FAIL outcomes are preserved. All scored wall times and rates refer to the final selected attempts; they do not represent total pipeline time including interruptions and retries. Exact model digests and recovery sources are in [profiles.json](releases/20261208-p0-p2/profiles.json).

## What was tested

| Case family | Cases per configuration | Task |
|---|---:|---|
| Restricted code repair | 40 | Repair a synthetic arithmetic function using a bounded AST and hidden checks; model-submitted Python is never executed |
| Agent/tool use | 40 | Read a synthetic ledger, select an item and record the required result |
| Executive decisions | 30 | Choose RETRY, WAIT or REQUEST_APPROVAL using state and receipt evidence |
| Companion/memory | 25 | Distinguish current from archived synthetic memory and return the required decision |
| Arithmetic reasoning | 20 | Arithmetic and multistep reasoning |
| Context retrieval | 20 | Retrieve generated needles at several context lengths |
| Synthetic vision | 15 | Read generated 3×3 color-grid images; excluded for text-only configurations |
| Recovery | 10 | Choose RECONCILE, RETRY or ESCALATE and verify receipts |

**Task success, exact output format and tool errors are separate measurements.** A recovered tool error can coexist with task success; a correct idea can still fail a required final-output contract. See [scoring methodology](METHODOLOGY.md), the [frozen grader](releases/20261208-p0-p2/eval_v2.py) and the recorded traces.

### Results by case family

| Configuration | Code | Agent | Executive | Companion | Reason | Context | Vision | Recovery |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| VarLoop ×4 | 40/40 | 40/40 | 27/30 | 25/25 | 19/20 | 20/20 | N/A | 10/10 |
| VarLoop ×5 | 40/40 | 40/40 | 27/30 | 25/25 | 19/20 | 20/20 | N/A | 10/10 |
| VarLoop ×3 | 40/40 | 40/40 | 27/30 | 25/25 | 17/20 | 19/20 | N/A | 10/10 |
| Gemma 4 26B | 40/40 | 37/40 | 30/30 | 25/25 | 12/20 | 20/20 | 5/15 | 10/10 |
| Nemotron Bolt 74B | 40/40 | 40/40 | 24/30 | 24/25 | 16/20 | 19/20 | 14/15 | 9/10 |
| VarLoop ×2 | 40/40 | 39/40 | 20/30 | 25/25 | 16/20 | 19/20 | N/A | 10/10 |
| GPT-OSS 20B | 33/40 | 39/40 | 29/30 | 25/25 | 16/20 | 20/20 | N/A | 5/10 |
| Inkling 2 Mini | 40/40 | 34/40 | 30/30 | 17/25 | 16/20 | 20/20 | 15/15 | 9/10 |
| VarLoop ×1 | 39/40 | 36/40 | 20/30 | 25/25 | 16/20 | 20/20 | N/A | 10/10 |
| Qwen3.8 27B | 40/40 | 39/40 | 30/30 | 0/25 | 20/20 | 20/20 | 11/15 | 10/10 |
| Qwen4 35B-A3B | 40/40 | 38/40 | 27/30 | 0/25 | 20/20 | 20/20 | 15/15 | 7/10 |
| Devstral Small 2 24B | 40/40 | 32/40 | 30/30 | 25/25 | 0/20 | 19/20 | N/A | 4/10 |
| Dory 4B ×1 (CPU) | 39/40 | 39/40 | 24/30 | 3/25 | 13/20 | 20/20 | N/A | 3/10 |
| Dory 4B ×4 (CPU) | 40/40 | 40/40 | 22/30 | 0/25 | 16/20 | 20/20 | N/A | 3/10 |
| Nemotron Lightning 30B | 40/40 | 34/40 | 24/30 | 4/25 | 16/20 | 19/20 | N/A | 4/10 |
| Dory 4B ×2 (CPU) | 40/40 | 37/40 | 21/30 | 2/25 | 13/20 | 20/20 | N/A | 5/10 |
| Qwen3-Coder 30B | 40/40 | 0/40 | 0/30 | 0/25 | 0/20 | 20/20 | N/A | 3/10 |

## Working model shortlist

These are role choices informed by this dataset and intended for further real-task validation. They are not a claim that a production router or an independently held-out workload achieved these scores.

| Intended role | Working choice | Evidence and limits |
|---|---|---|
| General assistance, executive, companion and recovery tasks | **Gemma 4 26B** | 30/30 executive, 25/25 companion, 10/10 recovery; weaker arithmetic and synthetic vision |
| Agent and multi-step tool workflows | **VarLoop ×4** | 40/40 agent, 40/40 code, 10/10 recovery; highest shared-text score, zero recorded ERROR tool replies |
| Restricted code repairs | **Devstral Small 2 24B** | 40/40 code; keep the role narrow because separate reasoning was 0/20 |
| Arithmetic reasoning | **Qwen3.8 27B** | 20/20 arithmetic; Qwen4 also passed 20/20 |
| Vision candidate | **Inkling 2 Mini or Qwen4 35B-A3B** | Both 15/15 on generated grids; real images and GUI tasks still need validation |
| General reserve | **GPT-OSS 20B** | 164/182 shared text; tool-error and recovery results limit broader conclusions |

VarLoop ×5 did not improve the aggregate score over ×4 in this run and was slower. Dory's CPU depths ×1/×2/×4 scored 141/185, 138/185 and 141/185, with no aggregate accuracy improvement from extra depth. Bolt passed 186/200 but decoded at 12.01 tok/s in its tested configuration.

Any category-based routing analysis on this same corpus is **posthoc**. It does not measure independent router quality, model-switching costs or production success rates.

## Separate experiments and historical results

### Sigma Base and Instruct

Sigma was evaluated separately and is **excluded from the 17-configuration ranking**. Instruct has two 40-case experiments; 12 cases in each exceeded the supported context budget.

| Sigma experiment | PASS | FAIL | CONTEXT_UNSUPPORTED |
|---|---:|---:|---:|
| Instruct v3 | 0 | 28 | 12 |
| Instruct v4, corrected stop handling | 11 | 17 | 12 |

For v4, arithmetic was 3/20 and supported retrieval was 8/8. The corrected adapter preserves the full first assistant turn, rather than extracting an answer from later generated dialogue. Base has **three ungraded technical probes** at 8, 16 and 32 steps; these are not quality passes. See [Sigma evidence](releases/20261208-p0-p2/sigma.json) and the detailed English PDF.

### November Maya comparison

The combined PDF also covers a separate 40-case November comparison involving Inkling, Gemma 4 12B/26B, Qwen3.5 9B CPU and Ornith 1.5 35B. Inkling at medium reasoning scored **36/40 under the original strict rules**, or 40/40 under a posthoc, narrowly defined project-name alias correction.

These runs use a different corpus and runtime; the alias-tolerant figures are a separate diagnostic. They must not be merged into the December ranking. See [historical regrading data](releases/20261208-p0-p2/historical_maya.json) and the combined report. Other older archives not included in this evidence package are outside its scope.

## Verify the evidence without a GPU

From the repository root, using Python 3.10+:

```bash
# Replay all 3,400 final records, reconcile scores and check Sigma evidence.
python3 -B releases/20261208-p0-p2/verify.py

# Replay the retained original snapshot with its own verifier.
python3 -B analyze.py --verify-only
python3 -B eval_v2.py --self-test

# Check the original-root files and the complete-release files.
sha256sum -c SHA256SUMS
(cd releases/20261208-p0-p2 && sha256sum -c SHA256SUMS)
```

On macOS, use `shasum -a 256 -c` in place of `sha256sum -c`. The verification scripts require only the Python standard library.

Offline replay checks corpus hashes, case coverage, grading and aggregate consistency. **It does not repeat inference, attest hardware provenance or establish performance on unseen tasks.** The final public JSONL contains selected, sanitized evidence; the [source manifest](releases/20261208-p0-p2/source-manifest.json) identifies archived inputs, and not every original raw file is redistributed.

## Reproducing inference and reports

Use the [exact runtime/model profiles](releases/20261208-p0-p2/profiles.json) and [detailed PDF](releases/20261208-p0-p2/P0-P2_Detailed_Benchmark_Report_EN.pdf) for configuration-specific setup. Ollama profiles used version 0.40.21; Dory and Sigma used separate compatibility paths. Mutable model tags alone are insufficient to reproduce a pinned run.

The original [harness](eval_v2.py) supports smoke and full Ollama runs, with simulated tools and unique run IDs:

```bash
export EVAL_OLLAMA_URL=http://127.0.0.1:11434
python3 -B eval_v2.py --phase smoke --run-id reproduce-smoke \
  --models qwen4:35b-a3b-q4_K_M gemma4:26b
python3 -B eval_v2.py --phase full --run-id reproduce-qwen4 \
  --models qwen4:35b-a3b-q4_K_M
```

Use an isolated endpoint and adequate free memory. These example commands reproduce selected Ollama runs, not the complete recovered 17-profile experiment. New logs do not overwrite the published originals.

Rebuild the two English extension PDFs with `python3 -B releases/20261208-p0-p2/make_reports.py` after installing matplotlib and NumPy. The root `render_report.py` rebuilds the **historical** report tables and figures; it does not overwrite this combined homepage.

## Historical December 5–6 snapshot

The original seven-profile experiment remains available for provenance. Its Lightning run was incomplete at that time; the final recovered result is in the current table above.

- [Original English report](REPORT.md) and [original PDF](Qwen4_Benchmark_Report_EN.pdf)
- [Original summaries](results/summary.json), [case CSV](results/cases.csv) and [raw full/smoke JSONL](results/raw/)
- [Original model/run metadata](evidence/runs.json) and [hardware snapshot](evidence/hardware-snapshot.txt)
- [Original scoring methodology](METHODOLOGY.md) and [root file checksums](SHA256SUMS)

## Scope and next validation

This is a local synthetic regression benchmark. Case families reuse templates, smoke cases overlap with the full corpus, and each configuration has one main run with targeted infrastructure recovery. The machine was shared, generation caps are per request, native reasoning behavior differs, and inference was not independently replicated.

The results support bounded comparisons within this corpus. They do not establish general intelligence, broad coding or camera performance, equal-compute architectural superiority, long-duration reliability or automatic production-route promotion. Hardware telemetry is system-wide, including unrelated services.

Next useful validation: independent real agent tasks, a blinded holdout, matched resource budgets, end-to-end latency including model loading/switching, and real-image vision tasks.

## License

The original benchmark code, synthetic test fixtures, documentation, figures, and compilation of benchmark results are licensed under the [Apache License 2.0](LICENSE), to the extent that the repository contributors hold the relevant rights. See [NOTICE](NOTICE).

Third-party model names, registry metadata, model-generated responses and any other third-party material remain subject to their applicable rights and upstream terms. This license does not grant rights in third-party model weights or trademarks. Model weights are not distributed in this repository.

When reusing the benchmark, please cite this repository and identify the exact benchmark revision and model versions. The results are an experimental snapshot, not a warranty of performance.
