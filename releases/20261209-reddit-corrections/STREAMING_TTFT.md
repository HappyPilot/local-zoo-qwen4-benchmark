# Streaming TTFT experiment: Gemma4 26B on RTX 5090 Laptop GPU

## Result and scope

**18 of 18 planned streaming measurements completed with valid timing evidence.** This is a separate latency experiment conducted on 9 December 2026, with three repetitions for each prompt-length/loading/cache condition. It adds directly observed first-output latency; it does not replace historical model-quality scores or supply TTFT values for the earlier non-streaming benchmark.

The first measured request started at **2026-12-09 14:33:04.793 UTC**. The final measured request finished at approximately **14:34:25.828 UTC**. Preparations and inspections are retained separately in the raw log: 18 measurements, 18 unload/preload calls and 46 inspections, for 82 HTTP records total.

## Measurements

All time columns show **median (minimum–maximum)** in seconds; every row contains **n = 3** measured requests. Prompt and cached-token counts were identical across the three repetitions in each row and come from the actual final API responses. The full request column is client wall time through receipt of the final `done` event; it is separate from the server's `total_duration`, also retained in the raw records and summary.

| Prompt | Model/cache state | n | Prompt tokens | Cached tokens | TTFT, s | Prompt processing, s | Full client request, s |
|---|---|---:|---:|---:|---:|---:|---:|
| Short | Model cold; fresh prompt | 3 | 18 | 0 | 4.649 (3.753–19.564) | 0.150 (0.143–0.248) | 4.676 (3.778–19.593) |
| Short | Model warm; fresh prompt | 3 | 18 | 0 | 0.152 (0.145–0.235) | 0.149 (0.141–0.228) | 0.179 (0.170–0.272) |
| Short | Model warm; repeated prompt | 3 | 18 | 13 | 0.022 (0.022–0.024) | 0.019 (0.019–0.021) | 0.039 (0.038–0.041) |
| Long | Model cold; fresh prompt | 3 | 4976 | 0 | 5.362 (5.189–5.858) | 1.528 (1.499–1.570) | 5.384 (5.214–5.886) |
| Long | Model warm; fresh prompt | 3 | 4976 | 0 | 1.536 (1.514–1.544) | 1.526 (1.504–1.533) | 1.558 (1.535–1.565) |
| Long | Model warm; repeated prompt | 3 | 4976 | 4975 | 0.039 (0.039–0.050) | 0.030 (0.029–0.039) | 0.046 (0.045–0.056) |

**The initial 19.564328148-second short/cold TTFT sample remains included.** The same response reported a 19.299648354-second model-load duration and 19.592680993 seconds of client request time. The experiment did not identify which loading/initialization or OS-cache effects explain the unusually slow first launch; it was not removed as an outlier.

## Exact configuration and placement evidence

| Setting | Recorded value |
|---|---|
| Hardware | RTX 5090 Laptop GPU; local loopback HTTP client on the same host |
| Model tag | `gemma4:26b` |
| Model digest | `5571076f3d70050487b26b341705799e0ab29b808164f90d20d4cf84f699d251` |
| Format / quantization | GGUF / Q4_K_M; reported parameter metadata 25.8B |
| Ollama | 0.40.21 |
| Context / batch | `num_ctx=8192`, `num_batch=512` |
| Sampling / output limit | `temperature=0`, `seed=42`, `num_predict=64` |
| Thinking / retention | `think=false`, `keep_alive=5m` |
| Input | One fixed short instruction; one fixed longer input with 256 synthetic records |
| Actual input tokens | 18 short; 4976 long, including the model's rendered input/template |
| Actual generated tokens | 3 short; 2 long, as reported by the API |
| Model placement | All loaded `/api/ps` snapshots reported `size=17270738777`, `size_vram=17270738777`, `context_length=8192` |

The allocation fields above are Ollama's reported resident-model allocation evidence. They do not measure every CPU/GPU operation in the request. The admitted controller configured CUDA, flash attention, Q8_0 KV cache, one parallel slot, one loaded model and an 8 GiB GPU-overhead allowance; exact controller settings are in [admitted_experiment.py](admitted_experiment.py). Background services were left running, so an isolated endpoint is not a controlled laboratory or proof of exclusive use of every GPU resource.

Thinking was explicitly requested off and all 18 responses recorded zero thinking characters. Thus first generated fragment and first visible-content time coincide here. The historical quality benchmark used its own native reasoning settings; this latency probe does not alter those results.

## Loading and cache protocol

1. **Model cold, fresh prompt:** unload the selected model, verify its absence through `/api/ps`, then send the measured request. All six such responses reported zero cached prompt tokens.
2. **Model warm, fresh prompt:** unload, issue an empty preload using the same runner options, verify the loaded digest/context, then send the measured request. All six responses reported zero cached prompt tokens.
3. **Model warm, repeated prompt:** immediately repeat the preceding fresh-warm request with an identical payload hash. The three short repetitions reported 13 cached tokens out of 18; the three long repetitions reported 4975 out of 4976.

Each condition was repeated three times. Short/long order alternated across repetitions. Every unload/preload, state inspection and measured request has its own raw record. Preparations are not included in the measurement table.

**Cold means model-unloaded, not disk-cold.** OS page cache was not flushed or controlled. Warm fresh-prompt and warm repeated-prompt rows are separate because model residency and prompt-cache reuse answer different performance questions.

## What TTFT means here

The timer uses `perf_counter_ns()` immediately before sending the prepared HTTP request. The parser timestamps each complete NDJSON line as it arrives and identifies the first nonempty generated content or thinking fragment. Empty metadata events are excluded; a whitespace fragment would count as generated output. A fresh HTTP connection is used for every request, so connection, sending and receiving overhead are included.

This is **client-observed time to the first generated stream fragment**, used as the operational TTFT measurement. A streamed fragment need not correspond one-to-one to an internal model token, and this probe does not instrument an internal GPU token-generation timestamp. Response-header arrival is also recorded but is not substituted for TTFT.

`prompt_eval_count`, `prompt_eval_cached_count`, `prompt_eval_duration`, `load_duration`, `eval_count`, `eval_duration` and `total_duration` come from the final Ollama response. Nanosecond values remain available in the raw records. Prompt processing duration is not TTFT: it excludes other parts of startup/request handling and is not an observation of the first streamed output. Official field definitions: [Ollama chat API](https://docs.ollama.com/api/chat), [streaming format](https://docs.ollama.com/api/streaming), and [preload/unload controls](https://docs.ollama.com/faq).

## Interpretation and limitations

For this model, these two fixed prompts and these settings, both model loading and reported prompt-cache reuse materially affect first-output latency. The much shorter repeated-long-prompt time accompanies 4975 cached input tokens; it should not be presented as the latency of processing a new 4976-token prompt.

The earlier non-streaming case responses do not establish their actual TTFT. Their prompt-processing and full-request/server timings remain useful separate measurements. This new streaming experiment does not retroactively reconstruct first-token timing for those requests.

There are only three observations per condition, one model, two deterministic prompts and short outputs. No p95 estimate, universal model-speed ranking, production multi-user latency claim or quality improvement is inferred. This experiment does not change the model-selection conclusions on its own.

## Reproduction, raw evidence and validation

Run the independent validator from this release directory, without model inference:

```sh
python3 validate_streaming_results.py
```

It reads the archived files and prints the result without modifying them. Pass an optional release-directory path to validate a different checkout of this same release. `--write-evidence` also regenerates this report and its validation log after successful checks.

- [Probe implementation](streaming_probe.py) and [instrumentation tests](tests/test_streaming_probe.py).
- [Exact request payloads](raw/streaming-20261209/prompts.json), [run/model metadata](raw/streaming-20261209/metadata.json), [all 82 request records](raw/streaming-20261209/requests.jsonl), [full numerical summary](raw/streaming-20261209/summary.json), and [SHA-256 manifest](raw/streaming-20261209/SHA256SUMS).
- [Independent validator](validate_streaming_results.py) and [recorded raw-result validation](validation/streaming-results-validation.log): prompt hashes, all 18 unique planned trials, event timings, token/cache counts, state proofs and every summary statistic were recomputed from the raw evidence without importing the probe's summary code.
- [Offline admission lifecycle tests](validation/admission-tests.log) exercise cleanup and preemption with fake services and real local child processes; they do not perform inference.

The raw event records retain generated answer content and timing but strip thinking text, keeping only character counts. No measurements were dropped or replaced.
