#!/usr/bin/env python3
"""Independently validate this release's archived streaming evidence (no inference).

Usage from any working directory:
    python3 validate_streaming_results.py [RELEASE_DIR]
    python3 validate_streaming_results.py --write-evidence

The default is read-only. --write-evidence also regenerates STREAMING_TTFT.md
and validation/streaming-results-validation.log after all checks pass.
Only the Python standard library is required; streaming_probe.py is not imported.
"""

from pathlib import Path
import argparse, collections, datetime as dt, hashlib, json, math, platform, sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('release_dir', nargs='?', type=Path,
                    default=Path(__file__).resolve().parent,
                    help='Release directory (default: directory containing this script)')
parser.add_argument('--write-evidence', action='store_true',
                    help='Regenerate the report and validation log after successful checks')
args = parser.parse_args()
root = args.release_dir.resolve()
data = root / 'raw' / 'streaming-20261209'
metadata = json.loads((data/'metadata.json').read_text())
summary = json.loads((data/'summary.json').read_text())
prompts = json.loads((data/'prompts.json').read_text())
rows = [json.loads(line) for line in (data/'requests.jsonl').read_text().splitlines()]
by_id = {r['request_id']: r for r in rows}
measurements = [r for r in rows if r['kind'] == 'measurement']
checks = []

def check(condition, description):
    if not condition:
        raise AssertionError(description)
    checks.append(description)

def sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()

def calc(values):
    values = sorted(v for v in values if v is not None)
    n = len(values)
    middle = values[n//2] if n % 2 else ((values[n//2-1]+values[n//2])/2 if n else None)
    return {'n': n, 'median': middle, 'min': values[0] if n else None, 'max': values[-1] if n else None}

def verify_stats(actual, expected, label):
    check(actual.keys() == expected.keys(), label+': keys')
    for k, value in expected.items():
        if isinstance(value, float):
            check(math.isclose(actual[k], value, rel_tol=1e-12, abs_tol=1e-12), label+': '+k)
        else:
            check(actual[k] == value, label+': '+k)

manifest = []
for line in (data/'SHA256SUMS').read_text().splitlines():
    expected, name = line.split(maxsplit=1)
    name = name.strip()
    check(hashlib.sha256((data/name).read_bytes()).hexdigest() == expected, 'SHA256 '+name)
    manifest.append(name)
check(set(manifest) == {'metadata.json','prompts.json','requests.jsonl','summary.json'}, 'complete raw manifest')
check(len(rows) == len(by_id) == 82, '82 unique HTTP request records')
check(len(measurements) == 18, '18 measured requests')
check(collections.Counter(r['kind'] for r in rows) == {'measurement':18,'preparation':18,'inspection':46}, 'separate measured/preparation/inspection counts')
plan = metadata['plan']
check(len(plan) == 18 and len({p['trial_id'] for p in plan}) == 18, '18 unique planned trials')
check({r['trial_id'] for r in measurements} == {p['trial_id'] for p in plan}, 'all planned trial IDs present')
check(len({r['trial_id'] for r in measurements}) == 18, 'no duplicated measured trials')
pin = '5571076f3d70050487b26b341705799e0ab29b808164f90d20d4cf84f699d251'
check(metadata['selected_model']['digest'] == metadata['expected_model_digest'] == pin, 'exact model pin')
check(metadata['ollama_version'] == '0.40.21', 'runtime version')
check(metadata['options'] == {'num_ctx':8192,'num_predict':64,'num_batch':512,'temperature':0,'seed':42}, 'explicit shared generation options')
check(metadata['think'] is False and metadata['repeats'] == 3, 'thinking disabled and three repeats')

for row in rows:
    check(row['status'] == 'COMPLETE', row['request_id']+': request complete')
    expected = None if row['payload'] is None else sha(row['payload'])
    check(row['payload_sha256'] == expected, row['request_id']+': payload hash')
ordered = sorted(rows, key=lambda r:int(r['request_id'].split('-')[-1]))
check(all(a['started_at_utc'] <= b['started_at_utc'] for a,b in zip(ordered,ordered[1:])), 'request IDs follow actual start order')

placements = set()
metrics_keys = ['total_duration','load_duration','prompt_eval_count','prompt_eval_cached_count','prompt_eval_duration','eval_count','eval_duration']
for row in measurements:
    label = row['trial_id']
    expected_plan = next(p for p in plan if p['trial_id'] == label)
    check(all(row[k] == v for k,v in expected_plan.items()), label+': plan metadata')
    check(row['payload'] == prompts[row['prompt_length']], label+': exact published prompt payload')
    check(row['payload']['stream'] is True and row['payload']['think'] is False, label+': streaming/no-thinking request')
    check(row['payload']['options'] == metadata['options'], label+': options invariant')
    check(row['model_digest'] == pin, label+': observed pin')
    check(row['preconditions_verified'] and row['postconditions_verified'], label+': recorded conditions')
    events = row['events']
    offsets = [e['arrival_offset_ns'] for e in events]
    check(offsets == sorted(offsets), label+': monotonic event offsets')
    check(all(row['response_headers_ns'] <= x <= row['client_request_wall_ns'] for x in offsets), label+': event offsets inside HTTP request')
    check(sum(e['response'].get('done') is True for e in events) == 1 and events[-1]['response']['done'] is True, label+': exactly one terminal done')
    check(row['final_response'] == events[-1]['response'], label+': final response preserved')
    content = [(e['arrival_offset_ns'], e['response'].get('message',{}).get('content','')) for e in events]
    content_first = next(t for t,text in content if text)
    check(row['first_generated_chunk_ns'] == row['first_visible_content_ns'] == content_first, label+': first-fragment timing recomputed')
    check(row['first_thinking_chunk_ns'] is None and row['thinking_chars'] == 0, label+': no thinking emitted')
    check(row['content_chars'] == sum(len(text) for _,text in content), label+': output character accounting')
    check(all('thinking' not in e['response'] and 'thinking' not in e['response'].get('message',{}) for e in events), label+': no thinking text published')
    check(all(e['response'].get('thinking_chars',0) == 0 and e['response'].get('message',{}).get('thinking_chars',0) == 0 for e in events), label+': no hidden positive thinking count')
    check(row['server_metrics'] == {k:row['final_response'].get(k) for k in metrics_keys}, label+': exact server metrics')
    values = row['server_metrics']
    check(all(isinstance(v,int) and v>=0 for v in values.values()), label+': measured nonnegative integer metrics')
    check(values['prompt_eval_count'] == (18 if row['prompt_length']=='short' else 4976), label+': actual prompt token count')
    expected_cached = (13 if row['prompt_length']=='short' else 4975) if row['state']=='model_warm_repeated_prompt' else 0
    check(values['prompt_eval_cached_count'] == expected_cached, label+': actual cached token count')
    check(row['client_request_wall_ns'] >= values['total_duration'], label+': client wall contains reported server total')
    for side in ('ps_before','ps_after'):
        evidence = row[side]
        source = by_id[evidence['request_id']]
        check(source['endpoint']=='/api/ps' and source['response'] == evidence['state'], label+': '+side+' matches raw inspection')
        models=evidence['state']['models']
        if side=='ps_before' and row['state']=='model_cold':
            check(models==[], label+': cold model absent')
        else:
            check(len(models)==1 and models[0]['digest']==pin and models[0]['context_length']==8192, label+': '+side+' loaded pin/context')
            check(models[0]['size_vram']>0, label+': '+side+' GPU allocation')
            placements.add((models[0]['size'],models[0]['size_vram'],models[0]['context_length']))
    if row['state']=='model_warm_repeated_prompt':
        seed=by_id[row['seed_request_id']]
        check(seed['state']=='model_warm_fresh_prompt' and seed['repeat']==row['repeat'] and seed['prompt_length']==row['prompt_length'], label+': correct repeated-prompt seed')
        check(seed['payload_sha256']==row['payload_sha256'], label+': identical seed/request payload')
        lo,hi=int(seed['request_id'].split('-')[-1]),int(row['request_id'].split('-')[-1])
        check(not any(r['endpoint']=='/api/generate' for r in ordered if lo<int(r['request_id'].split('-')[-1])<hi), label+': no reload between seed and repetition')
    else:
        unload=next(r for r in rows if r.get('purpose')==label+':unload')
        check(unload['kind']=='preparation' and unload['payload']['keep_alive']==0 and unload['response']['done'] is True, label+': completed unload preparation')
        check(unload['payload']['options']==metadata['options'], label+': unload option consistency')
        if row['state']=='model_warm_fresh_prompt':
            preload=next(r for r in rows if r.get('purpose')==label+':empty_preload')
            check(preload['kind']=='preparation' and preload['payload']['options']==metadata['options'] and preload['response']['done'] is True, label+': same-options completed preload')
            check('prompt' not in preload['payload'] and 'messages' not in preload['payload'], label+': empty preload')

check(placements == {(17270738777,17270738777,8192)}, 'consistent reported resident/VRAM allocation across all loaded snapshots')
computed=[]
for group in summary['groups']:
    selected=[r for r in measurements if r['prompt_length']==group['prompt_length'] and r['state']==group['state']]
    check(len(selected)==3 and group['planned']==group['recorded']==group['valid']==3, 'group repetition accounting '+group['prompt_length']+'/'+group['state'])
    check(group['skipped']==group['errors_or_invalid']==0, 'no omitted/error samples '+group['prompt_length']+'/'+group['state'])
    derived={k:group[k] for k in ('prompt_length','state')}
    for key in ('first_generated_chunk_ns','first_visible_content_ns','first_thinking_chunk_ns','client_request_wall_ns'):
        target=key[:-3]+'_s'
        values=[r[key]/1e9 if r.get(key) is not None else None for r in selected]
        derived[target]=calc(values)
        verify_stats(group[target],derived[target],target)
    for key in metrics_keys:
        target='server_'+key+('_s' if key.endswith('duration') else '')
        values=[r['server_metrics'][key]/1e9 if key.endswith('duration') else r['server_metrics'][key] for r in selected]
        derived[target]=calc(values)
        verify_stats(group[target],derived[target],target)
    computed.append(derived)
check(summary['valid_measurements']==summary['recorded_measurements']==summary['planned_measurements']==18 and summary['experiment_status']=='COMPLETE' and summary['all_planned_trials_recorded_once'] is True, 'top-level summary reconciles')
first=measurements[0]
check(first['trial_id']=='r1-short-model_cold' and first['first_generated_chunk_ns']==19564328148, 'initial 19.564328148-second sample retained')

def value(stats):
    return f"{stats['median']:.3f} ({stats['min']:.3f}–{stats['max']:.3f})"

labels={'model_cold':'Model cold; fresh prompt','model_warm_fresh_prompt':'Model warm; fresh prompt','model_warm_repeated_prompt':'Model warm; repeated prompt'}
table=['| Prompt | Model/cache state | n | Prompt tokens | Cached tokens | TTFT, s | Prompt processing, s | Full client request, s |',
       '|---|---|---:|---:|---:|---:|---:|---:|']
for g in computed:
    table.append(f"| {g['prompt_length'].title()} | {labels[g['state']]} | 3 | {g['server_prompt_eval_count']['median']} | {g['server_prompt_eval_cached_count']['median']} | {value(g['first_generated_chunk_s'])} | {value(g['server_prompt_eval_duration_s'])} | {value(g['client_request_wall_s'])} |")

report='''# Streaming TTFT experiment: Gemma4 26B on RTX 5090 Laptop GPU

## Result and scope

**18 of 18 planned streaming measurements completed with valid timing evidence.** This is a separate latency experiment conducted on 9 December 2026, with three repetitions for each prompt-length/loading/cache condition. It adds directly observed first-output latency; it does not replace historical model-quality scores or supply TTFT values for the earlier non-streaming benchmark.

The first measured request started at **2026-12-09 14:33:04.793 UTC**. The final measured request finished at approximately **14:34:25.828 UTC**. Preparations and inspections are retained separately in the raw log: 18 measurements, 18 unload/preload calls and 46 inspections, for 82 HTTP records total.

## Measurements

All time columns show **median (minimum–maximum)** in seconds; every row contains **n = 3** measured requests. Prompt and cached-token counts were identical across the three repetitions in each row and come from the actual final API responses. The full request column is client wall time through receipt of the final `done` event; it is separate from the server's `total_duration`, also retained in the raw records and summary.

TABLE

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
'''.replace('TABLE','\n'.join(table),1)
runtime={'validation_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'python':sys.version,'platform':platform.platform(),
         'validator_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
log=['INDEPENDENT STREAMING RAW-RESULT VALIDATION',json.dumps(runtime,sort_keys=True),
     'No inference or live-service operations. Read-only verification of archived raw files; output is this log and STREAMING_TTFT.md.',
     'Independent calculations use Python sorting for medians; streaming_probe.py is not imported.',
     'STATUS: PASS',f'Assertions passed: {len(checks)}',
     'Rows: 82 total = 18 measurements + 18 preparations + 46 inspections.',
     'Measurements: 18 unique planned and observed; 18 valid; 0 skipped; 0 errors.',
     'Cached prompt tokens: cold/fresh 0; repeated short 13/18; repeated long 4975/4976.',
     'Placement: every loaded ps snapshot size=size_vram=17270738777 bytes; context=8192.',
     'Initial short/model-cold TTFT sample 19.564328148 s retained.',
     'Checksums verified: '+', '.join(manifest),'',*checks,'','INDEPENDENTLY RECOMPUTED GROUPS',json.dumps(computed,indent=2)]
result={'status':'PASS','assertions':len(checks),'rows':len(rows),'measurements':len(measurements),
        'placements':list(placements),'table':table,'validator_sha256':runtime['validator_sha256'],
        'evidence_written':args.write_evidence}
if args.write_evidence:
    (root/'STREAMING_TTFT.md').write_text(report)
    (root/'validation').mkdir(exist_ok=True)
    (root/'validation'/'streaming-results-validation.log').write_text('\n'.join(log)+'\n')
    result.update(report_sha256=hashlib.sha256((root/'STREAMING_TTFT.md').read_bytes()).hexdigest(),
                  log_sha256=hashlib.sha256((root/'validation'/'streaming-results-validation.log').read_bytes()).hexdigest())
print(json.dumps(result,indent=2))
