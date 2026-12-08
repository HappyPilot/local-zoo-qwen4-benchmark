# Local Zoo: December 5-7, 2026 — complete benchmark extension

This is a new, additive frozen snapshot. The original December 5 baseline remains unchanged.

## Reports

- [Detailed P0–P2 technical report (PDF, English)](P0-P2_Detailed_Benchmark_Report_EN.pdf)
- [Combined reference and challenger report (PDF, English)](Combined_Local_Model_Benchmark_Report_EN.pdf)

## Environment and configuration

See [ENVIRONMENT.md](ENVIRONMENT.md) for the hardware/software snapshot, request settings and all 17 model configurations, including CPU Dory and separate Sigma settings. [config-evidence.json](config-evidence.json) contains selected archived configuration fields and distinguishes them from the later host inventory.

## Coverage

17 full-suite configurations, 3,400 terminal records, 200 planned cases per configuration. Ten new full-suite profiles: Inkling, Bolt, five VarLoop and three Dory configurations. All missing/error rows from Bolt, Dory and the earlier Lightning reference are resolved, with 15 vision exclusions on text-only profiles. Sigma Base has three technical probes; Instruct has two complete 40-case experiments (v3 and corrected v4). Those are **not** part of the shared full-suite ranking. November's separate 40-case Maya comparison is included for historical context in the combined PDF.

## Final results

| Model | PASS/scored | Native score | Common text | Median tok/s | N/A | Expanded ctx |
|---|---:|---:|---:|---:|---:|---:|
| VarLoop x4 | 181/185 | 97.84% | 178/182 | 54.51 | 15 | 0 |
| VarLoop x5 | 181/185 | 97.84% | 178/182 | 43.29 | 15 | 0 |
| VarLoop x3 | 178/185 | 96.22% | 175/182 | 55.97 | 15 | 0 |
| Gemma 4 26B | 179/200 | 89.50% | 171/182 | 94.00 | 0 | 0 |
| Nemotron Bolt 74B | 186/200 | 93.00% | 169/182 | 12.01 | 0 | 3 |
| VarLoop x2 | 169/185 | 91.35% | 166/182 | 89.11 | 15 | 0 |
| GPT-OSS 20B | 167/185 | 90.27% | 164/182 | 81.14 | 15 | 0 |
| Inkling 2 Mini | 181/200 | 90.50% | 163/182 | 100.96 | 0 | 0 |
| VarLoop x1 | 166/185 | 89.73% | 163/182 | 130.60 | 15 | 0 |
| Qwen3.8 27B | 170/200 | 85.00% | 156/182 | 63.78 | 0 | 0 |
| Qwen4 35B-A3B | 167/200 | 83.50% | 149/182 | 86.46 | 0 | 0 |
| Devstral Small 2 24B | 150/185 | 81.08% | 148/182 | 27.96 | 15 | 0 |
| Dory 4B x1 | 141/185 | 76.22% | 138/182 | 17.97 | 15 | 0 |
| Dory 4B x4 | 141/185 | 76.22% | 138/182 | 7.81 | 15 | 0 |
| Nemotron Lightning 30B | 141/185 | 76.22% | 138/182 | 111.34 | 15 | 3 |
| Dory 4B x2 | 138/185 | 74.59% | 135/182 | 12.40 | 15 | 0 |
| Qwen3-Coder 30B | 63/185 | 34.05% | 60/182 | 143.10 | 15 | 0 |

Common text compares the same 182 IDs for all profiles, removing all three known context-override IDs (context-03, context-08, context-18). Native scores include the extended-context recoveries for Bolt and Lightning, each 3/3. Dory used a CPU compatibility build, not the original NVFP4 GPU target. Throughput is the median per scored case; case time is not elapsed pipeline time. No matched-FLOPs, independent holdout or causal architectural claim.

## Per-category results

| Model | Code | Agent | Executive | Companion | Reason | Context | Vision | Recovery |
|---|---|---|---|---|---|---|---|---|
| VarLoop x4 | 40/40 | 40/40 | 27/30 | 25/25 | 19/20 | 20/20 | N/A | 10/10 |
| VarLoop x5 | 40/40 | 40/40 | 27/30 | 25/25 | 19/20 | 20/20 | N/A | 10/10 |
| VarLoop x3 | 40/40 | 40/40 | 27/30 | 25/25 | 17/20 | 19/20 | N/A | 10/10 |
| Gemma 4 26B | 40/40 | 37/40 | 30/30 | 25/25 | 12/20 | 20/20 | 5/15 | 10/10 |
| Nemotron Bolt 74B | 40/40 | 40/40 | 24/30 | 24/25 | 16/20 | 19/20 | 14/15 | 9/10 |
| VarLoop x2 | 40/40 | 39/40 | 20/30 | 25/25 | 16/20 | 19/20 | N/A | 10/10 |
| GPT-OSS 20B | 33/40 | 39/40 | 29/30 | 25/25 | 16/20 | 20/20 | N/A | 5/10 |
| Inkling 2 Mini | 40/40 | 34/40 | 30/30 | 17/25 | 16/20 | 20/20 | 15/15 | 9/10 |
| VarLoop x1 | 39/40 | 36/40 | 20/30 | 25/25 | 16/20 | 20/20 | N/A | 10/10 |
| Qwen3.8 27B | 40/40 | 39/40 | 30/30 | 0/25 | 20/20 | 20/20 | 11/15 | 10/10 |
| Qwen4 35B-A3B | 40/40 | 38/40 | 27/30 | 0/25 | 20/20 | 20/20 | 15/15 | 7/10 |
| Devstral Small 2 24B | 40/40 | 32/40 | 30/30 | 25/25 | 0/20 | 19/20 | N/A | 4/10 |
| Dory 4B x1 | 39/40 | 39/40 | 24/30 | 3/25 | 13/20 | 20/20 | N/A | 3/10 |
| Dory 4B x4 | 40/40 | 40/40 | 22/30 | 0/25 | 16/20 | 20/20 | N/A | 3/10 |
| Nemotron Lightning 30B | 40/40 | 34/40 | 24/30 | 4/25 | 16/20 | 19/20 | N/A | 4/10 |
| Dory 4B x2 | 40/40 | 37/40 | 21/30 | 2/25 | 13/20 | 20/20 | N/A | 5/10 |
| Qwen3-Coder 30B | 40/40 | 0/40 | 0/30 | 0/25 | 0/20 | 20/20 | N/A | 3/10 |

## Findings

- VarLoop x4/x5 tie 181/185; x4 is faster and has zero ERROR-returning tool replies. The common subset is 178/182.
- Bolt completed 186/200 with three context overrides. Inkling completed 181/200 and 15/15 synthetic vision.
- Dory CPU depth x1/x2/x4 gives 141/185, 138/185, 141/185. No overall accuracy gain from extra depth.
- Sigma v3 0/28 supported; v4 11/28, 12 context-unsupported. Reasoning 3/20; supported context 8/8. Base three ungraded smoke probes show repetition after Paris. A stop-aware adapter preserves the entire first assistant turn, not arbitrary answer extraction.
- No production route promotion. Validate independent tasks and equal resource budgets before selecting a new default.

## Evidence and verification

- [Final summary CSV](summary.csv), [category CSV](categories.csv), [17 exact runtime/model profiles](profiles.json), [smoke summaries](smoke.json)
- [3,400 final synthetic case records](case_records.jsonl): retains final answer, grader tool inputs/results, score, measured rates, and selected telemetry; not original raw logs. Recovery only replaces missing or ERROR records. Original successful or failed scores remain unchanged.
- [Sigma separate raw-turn/graded evidence](sigma.json), [November alias-only historical regrading](historical_maya.json), [original-source hash manifest](source-manifest.json).
- [Frozen corpus](cases-v2.json), [generator and deterministic grader](eval_v2.py), [offline replay verifier](verify.py), [PDF builder](make_reports.py).
- Original source hashes identify the local archived records; not every original file is redistributed here. In particular production logs, credentials, host-specific paths and model weights are excluded. The public verifier replays the sanitized evidence and checks summary reconciliation; it does not attest hardware or independently repeat inference.

Run from this directory:
```sh
sha256sum -c SHA256SUMS
python3 -B verify.py
```

Rebuild PDFs with Python, matplotlib and NumPy installed: `python3 -B make_reports.py`.
