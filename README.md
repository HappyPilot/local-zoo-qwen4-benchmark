# Local Zoo — Qwen4 & local LLM benchmark

**Seven local models, 200 synthetic tasks, one RTX 5090 Laptop GPU.**  
Measured on December 5–6, 2026; published results are a frozen experimental snapshot.

This repository publishes the benchmark generator, exact test fixtures, original JSONL run records, per-task outcomes and tool traces, model digests, independently recomputable tables, and an English technical report. No model weights, private memory, production credentials, or live infrastructure configuration are included.

## December 8, 2026 — complete P0–P2 extension

The [new combined benchmark](releases/20261208-p0-p2/README.md) includes all 17 full-suite configurations, 3,400 terminal case records, and completed recovery of the earlier Lightning run. The two new technical PDFs and offline-verifiable tables are available here:

- [Detailed P0–P2 report (PDF)](releases/20261208-p0-p2/P0-P2_Detailed_Benchmark_Report_EN.pdf)
- [Combined reference and challenger report (PDF)](releases/20261208-p0-p2/Combined_Local_Model_Benchmark_Report_EN.pdf)
- [Подробный отчёт P0–P2 (PDF, русский)](releases/20261208-p0-p2/P0-P2_Detailed_Benchmark_Report_RU.pdf)
- [Объединённый отчёт (PDF, русский)](releases/20261208-p0-p2/Combined_Local_Model_Benchmark_Report_RU.pdf)
- [Final scores](releases/20261208-p0-p2/summary.csv) and [category breakdown](releases/20261208-p0-p2/categories.csv)

The original Qwen4 snapshot below remains the historical December 5–6 result, including the originally incomplete Lightning run. Consult the new extension for recovered final scores.

## Findings

- **Qwen4-35B-A3B Q4_K_M completed 200/200 cases without an infrastructure error:** 167 passed (83.5%), median decoding 86.46 tokens/s.
- **Gemma 4 26B remains the strongest completed strict benchmark on the common 185 text cases** (174/185). GPT-OSS 20B is next (167/185).
- Qwen4 passed all 40 restricted code-repair, 20 arithmetic, 20 retrieval and 15 synthetic vision cases. This is encouraging, not proof of general coding or vision superiority.
- All 25 Qwen4 memory/decision fixtures were marked FAIL, although the expected answer was present in every response and required reads were performed. The scorer required normalized exact output. Nine of these cases also contained erroneous tool calls.
- Nemotron's full run stopped early after two HTTP 400 errors. Its evaluated subset is not directly comparable to complete runs.

![Common text benchmark](figures/common-text.png)

## Results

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

Full-suite percentages exclude NOT_APPLICABLE and ERROR; unrecorded cases are not counted as failed or passed. See the common text comparison and coverage caveats in the report. Reported speed is the median per-case decoding rate from Ollama, not end-to-end throughput. The common text benchmark excludes Vision and does not rank the incomplete Nemotron run.

## Read the evidence

- [English technical report](REPORT.md)
- [Download the English PDF report](Qwen4_Benchmark_Report_EN.pdf)
- [Test methodology and scoring](METHODOLOGY.md)
- [Per-category scores](results/categories.csv)
- [All full-run case records (CSV)](results/cases.csv)
- [Model summaries](results/summary.json)
- [Original full-run and smoke JSONL evidence](results/raw/)
- [Run metadata and exact model digests](evidence/runs.json)
- [Hardware snapshot](evidence/hardware-snapshot.txt)
- [Qwen4 registry manifest and import receipt](evidence/)
- [SHA-256 manifest](SHA256SUMS)

## Verify the published snapshot without a GPU

Requires Python 3.10+ (original hardware snapshot used Python 3.14.4). No external Python dependencies for the original harness or verification.

```bash
sha256sum -c SHA256SUMS
python3 -B analyze.py --verify-only
python3 -B eval_v2.py --self-test
```

The verifier regenerates the fixture objects, checks corpus hashes and case coverage, replays the original deterministic grader on recorded traces, and reconciles the published aggregate JSON tables. This checks internal consistency; it does not independently prove the measurements were produced on the stated hardware or predict results on other systems.

## Reproduce the inference experiment

Use an isolated Ollama v0.40.21 instance, compatible model versions, and sufficient free GPU/RAM. Check the published model digests; mutable tags may have changed. Do not run resource-heavy tests on a busy production server. The harness defaults to a localhost endpoint, and all tool operations are simulated. It does not execute model-submitted Python.

```bash
# Optional: choose your local test endpoint.
export EVAL_OLLAMA_URL=http://127.0.0.1:11434

# Short screening run
python3 -B eval_v2.py --phase smoke --run-id reproduce-smoke \
  --models qwen4:35b-a3b-q4_K_M gemma4:26b

# Full challenger run (use a unique run ID)
python3 -B eval_v2.py --phase full --run-id reproduce-qwen4 \
  --models qwen4:35b-a3b-q4_K_M

# All six original reference models
python3 -B eval_v2.py --phase full --run-id reproduce-reference
```

New run logs are written to the repository root; the published originals under `results/raw/` are unchanged. The harness uses the pinned fixture generator and refuses to overwrite an existing run ID. For new experimental analyses, operate on copies. The published summary verifier is intended for the frozen evidence.

## Scope and limitations

This is a **local synthetic regression benchmark**, not an independent standard leaderboard or a general measure of intelligence. Case families contain repeated templates; smoke cases overlap with the full corpus. Each configuration received one main run using native reasoning defaults, temperature 0, seed 42, and a shared per-request generation cap. The runs were on a shared machine, not a dedicated lab. Tool accuracy, format compliance, and semantic correctness are distinct. No statistically independent holdout, 24-hour soak test, equal-compute comparison, or Looped-Qwen4 result is claimed.

**Next:** a blinded harder benchmark and controlled comparison of stock vs recurrent-depth Qwen4 with matched runtime and computation budgets.

## License

The original benchmark code, synthetic test fixtures, documentation, figures, and compilation of benchmark results are licensed under the [Apache License 2.0](LICENSE), to the extent that the repository contributors hold the relevant rights. See [NOTICE](NOTICE).

Third-party model names, registry metadata, model-generated responses and any other third-party material remain subject to their applicable rights and upstream terms. This license does not grant rights in third-party model weights or trademarks. Model weights are not distributed in this repository.

When reusing the benchmark, please cite this repository and identify the exact benchmark revision and model versions. The results are an experimental snapshot, not a warranty of performance.
