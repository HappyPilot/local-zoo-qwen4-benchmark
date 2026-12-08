# Benchmark environment and configuration

This document describes the configurations behind the December 5–7, 2026 results. It was added on December 8 from archived run metadata, manifests and launch settings. It does not report a new inference run.

Three evidence types are kept distinct:

- **Run-time evidence:** model digests, runtime versions, recorded case parameters and outcomes.
- **Publication snapshot:** hardware/software values captured at `2026-12-06T10:39:05Z`, preserved in [hardware-snapshot.txt](../../evidence/hardware-snapshot.txt). This is not a per-case environment attestation.
- **Later host inventory:** chassis, CPU topology and distribution inspected at `2026-12-08T17:09:53.726730+00:00`. These identify the same benchmark host after the runs; they do not establish the historical OS package state for each case.

The [selected configuration evidence](config-evidence.json) records the extracted values, source-file SHA-256 hashes and provenance. [profiles.json](profiles.json) remains the authoritative list of tested model IDs, digests, runtime revisions and recovery lineage.

## Hardware and operating environment

| Item | Recorded value | Evidence |
|---|---|---|
| Laptop | MSI Stealth A16 AI+ A3XWJG | Later DMI inventory |
| CPU | AMD Ryzen AI 9 HX 370 with Radeon 890M; 12 cores / 24 logical CPUs, one socket | Later `lscpu` inventory |
| GPU | NVIDIA GeForce RTX 5090 **Laptop GPU** | Publication snapshot |
| GPU memory | 24,463 MiB, approximately 23.89 GiB | Publication snapshot; total reported memory, not free model capacity |
| Installed RAM | 64 GB | Original [methodology](../../METHODOLOGY.md) |
| OS-visible RAM | 63,871,632 kB, approximately 60.91 GiB | Publication snapshot |
| Swap allocation | 2,097,148 kB, approximately 2 GiB | Publication snapshot; allocation is not consumption |
| Kernel / architecture | Linux `7.0.0-44-generic`, x86_64 | Publication snapshot |
| Distribution | Ubuntu 26.04.1 LTS | Later inventory; not independently logged for every test |
| NVIDIA driver | `595.99.02` | Publication snapshot |
| Host Python | `3.14.4` | Publication snapshot; Sigma used a separate Python environment |
| Storage | Local SSD | Original methodology; no storage-throughput result is claimed |

The host was shared with existing services. GPU-backed Ollama calls passed through the existing local admission proxy; the benchmark cases were sequential rather than randomized across models. The full reported VRAM was not exclusively available to each model.

A system-wide CUDA toolkit version, an exact Ollama-linked CUDA runtime build, per-case clock/power settings and effective layer placement for every model were not captured in the published evidence. They are **not inferred** from the driver version or from today's machine configuration.

## Shared Ollama request protocol

These settings describe scored Ollama requests, before the exceptions below.

| Setting | Value |
|---|---|
| Engine | Ollama `0.40.21` |
| Temperature | `0` |
| Seed | `42` |
| Default requested context | `8192` tokens |
| Retrieval-family contexts | `8192`, `16384` or `32768`, according to the fixture |
| Generation cap | `num_predict=1536` **per request** |
| Interaction budget | Up to `8` model/tool turns per case |
| Model retention | `keep_alive="15s"` |
| Scored response mode | `stream=false` |
| Original HTTP deadline | `420` seconds; recovery exceptions are listed below |
| Reasoning behavior | Native model defaults; no common forced reasoning mode |
| Tool execution | Five simulated tools when the case requires them; no production actions |
| Task data | Frozen 200-case corpus and deterministic v2 grader |

The generation cap is not a total 1536-token budget for an entire multi-turn task. Likewise, `keep_alive` controls model retention; it is not a generation deadline. Temperature 0 and seed 42 do not guarantee bit-identical output across engines or versions.

The harness explicitly sets temperature, seed, context and generation cap. Other samplers, templates, GPU offload and cache behavior inherit model/runtime defaults unless a profile override is documented. The evidence does not establish identical KV-cache precision, flash-attention settings or CPU/GPU placement across all Ollama profiles.

The separate TTFT diagnostic uses a streaming READY probe with a 256-token cap. It is not a repeated cold-start latency measurement and is separate from the scored-case decoding rates.

Sources: [frozen harness](eval_v2.py), [original methodology](../../METHODOLOGY.md), [exact fixtures](cases-v2.json).

## Model formats and configuration matrix

Quantization names describe the stored model format, not KV-cache precision or a claim that every tensor has identical bit depth. “Reported parameter metadata” reproduces the runtime/configuration field; it is not an independent parameter recount or an active-parameter count. Native context capacities reported by a model are not the requested contexts used in this benchmark.

| Configuration | Engine | Weight format | Reported parameter metadata | Profile-specific setting |
|---|---|---|---|---|
| VarLoop ×4 | Ollama 0.40.21 | IQ4_NL | 26.1B | Loop count 4; text-only profile |
| VarLoop ×5 | Ollama 0.40.21 | IQ4_NL | 26.1B | Loop count 5; text-only profile |
| VarLoop ×3 | Ollama 0.40.21 | IQ4_NL | 26.1B | Loop count 3; text-only profile |
| Gemma 4 26B | Ollama 0.40.21 | Q4_K_M | 25.8B | Shared Ollama request protocol |
| Nemotron Bolt 74B | Ollama 0.40.21 | IQ2_XXS | 74.0B | Drafter disabled; num_gpu=24; num_batch=128 |
| VarLoop ×2 | Ollama 0.40.21 | IQ4_NL | 26.1B | Loop count 2; text-only profile |
| GPT-OSS 20B | Ollama 0.40.21 | MXFP4 | 20.9B | Shared Ollama request protocol |
| Inkling 2 Mini | Ollama 0.40.21 | IQ4_NL | 26.1B | Ollama package with projector and draft-model layer |
| VarLoop ×1 | Ollama 0.40.21 | IQ4_NL | 26.1B | Loop count 1; text-only profile |
| Qwen3.8 27B | Ollama 0.40.21 | Q4_K_M | 27.3B | Shared Ollama request protocol |
| Qwen4 35B-A3B | Ollama 0.40.21 | Q4_K_M | 56.4B (tag discrepancy) | BF16 projector; see parameter-metadata discrepancy below |
| Devstral Small 2 24B | Ollama 0.40.21 | Q4_K_M | 24.0B | Shared Ollama request protocol |
| Dory 4B ×1 | Pinned llama.cpp, CPU | Q5_K_M | not recorded | Loop count 1; fixed 32768 context; 6 threads |
| Dory 4B ×4 | Pinned llama.cpp, CPU | Q5_K_M | not recorded | Loop count 4; fixed 32768 context; 6 threads |
| Nemotron Lightning 30B | Ollama 0.40.21 | Q4_0 | 31.6B | 3 retrieval recoveries at 16384 instead of 8192 |
| Dory 4B ×2 | Pinned llama.cpp, CPU | Q5_K_M | not recorded | Loop count 2; fixed 32768 context; 6 threads |
| Qwen3-Coder 30B | Ollama 0.40.21 | Q4_K_M | 30.5B | Shared Ollama request protocol |

All 17 entries are tied to the exact digests in [profiles.json](profiles.json). The seven original profiles' quantization metadata came from the archived model inventory and was matched by digest. VarLoop metadata came from saved show responses; Inkling and Bolt details came from content-addressed configuration blobs and manifests; Dory's format comes from its pinned GGUF receipt. See [config-evidence.json](config-evidence.json).

### Qwen4 parameter-metadata discrepancy

The results preserve the tested tag `qwen4:35b-a3b-q4_K_M`. Archived Ollama metadata for the same pinned digest reports `parameter_size: 56.4B`, which differs from the 35B-A3B label. This discrepancy is unresolved in this benchmark. Use the digest to identify the tested artifact; the benchmark does not independently establish its parameter count or active-parameter architecture.

The [registry manifest](../../evidence/qwen4-registry-manifest.json) identifies the model file and BF16 projector but does not resolve that parameter-count difference. The discrepancy does not change the measured case outcomes.

## Profile-specific settings

### VarLoop ×1–×5

The five profiles use the same IQ4_NL research model source, with isolated GGUF copies configured for loop counts 1 through 5 via `inkling2_loop.loop.count`. The archived source pin is `ggml-org/TML-d24-varloop-research-GGUF` at revision `7af7f5e17b57395455bd8a37d8cfefa98824ca6e`.

These are fixed-depth text-only runs with different digests. The experiment did not implement adaptive halting or prove an equal-compute architectural advantage.

### Nemotron Bolt

The scored repaired profile is `localzoo-eval-bolt-nodraft-ngl24:latest`, using IQ2_XXS weights and the original projector, with:

- `draft_num_predict=0`;
- `num_gpu=24`;
- `num_batch=128`;
- stored default `num_ctx=8192`.

The import receipt also contains `temperature=1` and `top_p=0.95`. **Scored requests override temperature to 0.** The receipt's stored defaults must not be confused with the final request settings. The profile requests partial GPU offload; the logs do not independently attest exact per-case tensor placement.

### Dory ×1, ×2 and ×4 — CPU compatibility runs

These profiles ran on **CPU**, using a llama.cpp fork at `98a74c97ea09ac72f6ceda1559808fc0a2f447ce` and the Q5_K_M GGUF pinned in [config-evidence.json](config-evidence.json). They are not NVFP4 GPU measurements.

| Setting | Recorded value |
|---|---|
| Build | Release, `GGML_CUDA=OFF`, `GGML_NATIVE=ON` |
| GPU layers | `-ngl 0`; CUDA devices hidden from the server |
| Context | Fixed `32768` |
| Parallel slots | `1` |
| CPU threads | `6` generation / `6` prompt processing |
| Logical batch / microbatch | `512` / `128` |
| K / V cache type | `f16` / `f16` |
| Flash attention | `off` |
| Context shifting | Disabled |
| Chat rendering | Jinja; reasoning `on` |
| Sampling | Temperature `0`; top-p `0.95`; top-k `0`; min-p `0`; repeat penalty `1` |
| Recurrence | `dory.num_loops=1,2,4`; `dory.recurrent_kv_cache_mode=per_loop` |
| Request adapter | Seed `42`; max_tokens `1536` per request; same case/tool loop |
| Long-context recovery deadline | Up to `1200` seconds instead of the original 420-second deadline |

The server fixes context at 32768 even when a fixture requests a smaller window. Dory's GPU telemetry can reflect unrelated host services. Neither its wall time nor system-wide GPU readings should be interpreted as GPU-only Dory performance.

### Context-recovery exceptions

Exactly these final case records use expanded context for **both Bolt and Lightning**:

| Case | Original requested context | Recovery context |
|---|---:|---:|
| `context-03` | 8192 | 16384 |
| `context-08` | 8192 | 16384 |
| `context-18` | 8192 | 16384 |

The recovered scores are included in each native full-suite result. The shared **182-case** comparison excludes these three IDs from every profile, as well as all vision cases. Matching IDs does not equalize Dory's fixed context, quantization, native reasoning or compute budgets.

### Inkling

The measured December profile is the Ollama package `inkling-2-mini:26b-a5b`, with IQ4_NL weights, projector and a draft-model layer present in its manifest. Presence of a draft layer is not a measured acceptance rate or a causal speedup result. It is distinct from the Maya configuration used in the separate November comparison.

## Sigma — separate experimental environment

Sigma is excluded from the 17-profile ranking. The Instruct experiment uses an isolated GPU container and a different generation protocol:

| Setting | Recorded value |
|---|---|
| PyTorch | `2.14.1+cu132`, present in the run preflight receipt |
| Transformers | `5.25.1`, recorded in the technical report |
| Weight / execution dtype | BF16 on CUDA |
| Instruct model revision | `cd032e1bb5e3890d285b0e30ea189ebd1f889f12` |
| Instruct input + output limit | `8192` tokens |
| Instruct maximum generation | `128` tokens |
| Sampler / schedule | DDIM / log-SNR |
| Instruct steps / block length | `32` / `32` |
| Guidance / score temperature | `3.0` / `0.3` |
| Random generator seed | `42` |
| Chat template | `enable_thinking=False` |
| CPU threads | `4` |
| Allocator setting | Per-process CUDA memory fraction `0.76` |
| Compatibility setting | `TORCH_DISABLE_NATIVE_JIT=1`, with recorded CUDA BMM parity canary |
| v4 stop protocol | Preserve and grade the complete first assistant turn |

The `+cu132` suffix identifies the PyTorch build; it does **not** establish the host-wide CUDA toolkit version or Ollama's CUDA runtime. The archived container image ID and selected launch/code evidence are in [config-evidence.json](config-evidence.json); that image is not distributed here.

Sigma Base's three ungraded probes used 32 generated tokens and 8/16/32 sampling steps. These are separate from Instruct and the main full-suite protocol. See [Sigma records](sigma.json), the [detailed PDF](P0-P2_Detailed_Benchmark_Report_EN.pdf) and [report source](make_reports.py).

## Interpreting the measurements

- **Median decode tok/s:** aggregate generated tokens divided by generation duration across a case's turns, then the median over scored cases with a usable rate. It is not end-to-end request throughput.
- **Scored wall time:** time observed inside the final scored attempts, including their waits/loading/overhead. It excludes discarded infrastructure attempts and some pipeline idle time.
- **Telemetry:** approximately one-second system-wide samples. Peak VRAM, temperature, power and available RAM include other workloads.
- **Warm/cold state:** model retention and loading affect timings; no balanced cold-start distribution was collected.
- **Fairness:** identical case IDs and a shared token cap do not imply equal FLOPs, identical context behavior, equal memory placement or equal reasoning effort.

## Evidence boundaries

The original corpus, scores, profiles and PDF files are unchanged by this documentation addition. The new JSON contains selected configuration fields and source hashes, not a full OS/package image or every original archive file.

Settings without archived proof remain unrecorded. Exact toolchain/compiler versions, physical SSD model, per-case thermal/power policy and actual offload/cache decisions for every Ollama model are not reconstructed. The CPU/Dory launch settings and Sigma exceptions above are explicitly recorded; they should not be generalized to the other profiles.
