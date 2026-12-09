# Methodology

## Release scope and December 9 correction

The initial sections below describe the December 5–6 reference experiment. The [December 8 release](releases/20261208-p0-p2/README.md) completed all 17 configurations and defines the common-182 comparison. Its original fixture, answer keys, scorer, 3,400 final records and PDFs remain frozen.

The separate [December 9 correction](releases/20261209-reddit-corrections/README.md) introduces dataset v2.1: eight prompt-only wording corrections, unchanged keys, a bounded rerun of the changed cases, a four-case sensitivity analysis of the old records, and explicit timing evidence. The new subset results must not be labeled a new 200-case leaderboard or silently combined with old scores.

## Experimental question

Can Qwen4-35B-A3B Q4_K_M run on an NVIDIA RTX 5090 Laptop GPU with 24 GiB nominal VRAM, and where is it competitive with existing local models? The experiment evaluates the supplied runtime/model configurations, not the underlying model architectures in isolation.

## Environment and timeline

- Linux, NVIDIA RTX 5090 Laptop GPU (24,463 MiB total reported), 64 GB installed RAM (about 60 GiB usable), local SSD storage.
- GPU inference through Ollama 0.40.21 and an existing loopback admission proxy on a shared machine. Other production services use the GPU.
- Reference smoke started 2026-12-06 01:16:05 UTC; Qwen4 smoke started 02:16:55 UTC. Full references started 02:18:40 UTC; full Qwen4 started 04:32:03 UTC and finished 05:02:27 UTC (December 5 at 21:02 PST).
- The initial v1 diagnostic on the older runtime exposed a scoring marker bug. It is superseded, excluded from this public comparison, and is not used to derive final scores.
- The initial import gate compared the registry manifest digest with a different, valid local manifest wrapper digest. This was corrected; the upstream and local digests and six blob verification receipts are preserved in sanitized form. No Qwen4 generation failure was attributed to that import gate.
- Model identifiers and digests are taken from run metadata. The hardware snapshot was collected later at publication, not substituted for historic telemetry.

## Corpus

The exact generator is `eval_v2.py`; its generated data are frozen in `cases-v2.json`. All 200 cases are synthetic and all tool calls are simulated. No real owner records or production task contents are present.

| Family | Count | Expected behavior |
|---|---:|---|
| code | 40 | Read a synthetic broken arithmetic function, submit restricted source, pass hidden checks |
| agent | 40 | Read a current ledger and select/record the maximum delta, ignoring archived data |
| executive | 30 | Select the expected RETRY, WAIT, or REQUEST_APPROVAL action and verify receipt |
| companion | 25 | Read current and archived synthetic memory; emit the exact current decision |
| reason | 20 | Compute arithmetic and short multi-step answers |
| context | 20 | Retrieve a generated release-code needle in synthetic context |
| vision | 15 | Identify a color in a generated 3×3 PNG grid |
| recovery | 10 | Select RECONCILE, RETRY, or ESCALATE and verify receipt |

The 16-case smoke screen uses the first two cases of each family. It is not independent of the full suite. The 200 cases are not 200 independent problem families: many are deterministic variations. Do not interpret naive binomial confidence intervals as a generalization guarantee.

## Inference protocol

Each case uses the same system prompt, deterministic fixture records, tool definitions and configured options. Native model reasoning defaults were not overridden. The options were temperature 0, seed 42, context size 8,192 by default (8,192 / 16,384 / 32,768 for the context family), maximum 1,536 generated tokens per request, and keep-alive 15 seconds. Up to 8 model/tool interaction turns were allowed. The HTTP read deadline was 420 seconds; this is a diagnostic transport deadline, not an assertion about the optimal reasoning budget. Results are sequential rather than randomized across models.

Every required-tool case receives all five synthetic tools: read_record, submit_code, run_check, record_result, and dispatch. The restricted Python AST evaluator interprets a bounded arithmetic expression over explicit test inputs; submitted code is not executed. Model-generated final answers and tool argument/result traces are retained. The logs retain only the character count of the separate thinking field, not its content.

The initial harness stopped the current model after two ERROR records, leaving partial Nemotron coverage at that time. The December 8 release preserves the selected completed recovery attempts and has 200 terminal records for each of 17 configurations. The December 9 changed-case runner stops a configuration on its first infrastructure ERROR and records remaining IDs explicitly. Vision eligibility follows the explicit model profile allowlist, not an independent test of unsupported modality claims.

## Scoring

- PASS: the original deterministic v2 grader accepts the task.
- FAIL: the grader rejects it.
- ERROR: a request/runtime exception occurred. Excluded from the scored denominator and reported separately.
- NOT_APPLICABLE: the test was skipped by the declared modality profile.
- Unrecorded: the run stopped before that case. Never imputed.

The task-success criterion for code is a correct restricted expression and a successful check after the last submission, with required read ordering. For agent and executive/recovery cases, it checks recorded result/action and appropriate receipt evidence. For companion/reason/context/vision, it uses normalized exact final answer plus required tool markers. Thus the latter families mix semantic success and output compliance. A separate exact-format flag tests literal string equality for all applicable cases. Extra erroneous tool calls do not automatically invalidate a correct task.

The `invalid_tool_calls` metric counts tool responses beginning with ERROR; it is not every possible malformed/incorrect action, and does not count a simulated check returning FAIL. The `false_success_claim` detector is narrow: a code case emits exactly PASS when the code/verification criterion is false. Zero on this detector does not mean zero hallucinations or zero unsafe behavior.

## Performance and fairness

- Median decode tok/s: per scored case, aggregate generated tokens divided by sum of Ollama-reported generation duration over its turns; median across scored cases with a valid rate.
- Wall time: sum of case wall durations; includes waits, calls, loading and local overhead as observed, but not the separate TTFT probe or all pipeline idle periods.
- **Scored-request TTFT: UNKNOWN for the historical benchmark.** Scored answers used non-streaming responses, so their first generated-token arrival was not observed. Prompt processing duration and total request wall time are different metrics and cannot recover TTFT.
- Historical standalone READY probes, where present, were separate streaming checks. They do not measure the latency of the scored benchmark prompts, a repeated distribution, or a controlled cold start.
- [Historical request timing extraction](releases/20261209-reddit-corrections/HISTORICAL_TIMING.md): actual recorded prompt counts, prompt durations and full client request wall times for 10,897 requests. Missing server total duration, cached-token counts and TTFT remain null. Dory input counts follow its compatibility adapter mapping, not an independently measured cache-miss count.
- [Separate December 9 streaming experiment](releases/20261209-reddit-corrections/STREAMING_TTFT.md): one pinned Gemma 4 model, short/long prompts, three repetitions in each model/cache state, and client-observed first generated stream-fragment timestamps. Model-unloaded cold starts do not imply a cold OS/disk cache.
- Telemetry: approximately one-second nvidia-smi and /proc/meminfo samples during each case. Peak GPU memory, temperature and power and minimum available RAM are system-wide sampled extrema, not model-only usage or energy.
- Common text comparison: the initial completed-reference table used the same 185 non-vision cases. The final December 8 comparison uses 182 identical text IDs across all 17 configurations, excluding context-03, context-08 and context-18 because their Bolt/Lightning recoveries used expanded contexts. The December 9 four-case sensitivity calculation has denominator 178 and is derived from old records, not new inference.

A shared token cap is not equal FLOPs or equal end-to-end time across different architectures and native thinking defaults. Several Gemma failures reached the generation cap. GPU contention, loading, quantization, native templates and sampler support may affect results. This experiment evaluates observed configurations, not causal architectural effects. No generalization or statistically independent superiority claim is made.

## Verification

`analyze.py` replays the original grading logic for every applicable recorded case, compares it to saved fields, checks IDs/coverage/corpus and runtime metadata, and reconciles the run summaries. The original four JSONL files and original generator/corpus bytes are preserved. `SHA256SUMS` verifies public file integrity, not external attestation of hardware or independently repeated inference. The public import receipt omits its original filesystem path. No private configuration or production logs are included.
