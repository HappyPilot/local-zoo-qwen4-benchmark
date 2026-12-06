#!/usr/bin/env python3
"""Verify and summarize the immutable benchmark evidence. Standard library only."""
from __future__ import annotations
import argparse
import collections
import csv
import hashlib
import json
import statistics
from pathlib import Path

import eval_v2

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "results" / "raw"
CATS = ["code", "agent", "executive", "companion", "reason", "context", "vision", "recovery"]
NAMES = {
    "gemma4:26b": "Gemma 4 26B",
    "qwen3.8:27b": "Qwen3.8 27B",
    "gpt-oss:20b": "GPT-OSS 20B",
    "qwen3-coder:30b": "Qwen3-Coder 30B",
    "devstral-small-2:24b": "Devstral Small 2 24B",
    "hf.co/ggml-org/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-GGUF:Q4_0": "Nemotron 3.5 Lightning 30B Q4_0",
    "qwen4:35b-a3b-q4_K_M": "Qwen4 35B A3B Q4_K_M",
}
QWEN = "qwen4:35b-a3b-q4_K_M"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def pct(p, n):
    return round(100*p/n, 4) if n else None

def load(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

def verify_and_collect():
    cases = json.loads((ROOT/"cases-v2.json").read_text())
    assert cases == eval_v2.make_cases(), "Fixture generator mismatch"
    case_map = {c["id"]: c for c in cases}
    counts = dict(collections.Counter(c["category"] for c in cases))
    assert len(case_map)==200 and sum(counts.values())==200
    source_hash=sha(ROOT/"cases-v2.json")
    runs={}
    regraded=0
    all_models=collections.defaultdict(list)
    for path in sorted(RAW.glob("*.jsonl")):
        records=load(path); meta=records[0]
        assert meta["type"]=="metadata" and records[-1]["type"]=="finished"
        assert meta["runtime"]["version"]=="0.40.21"
        assert meta["case_sha256"]==source_hash
        planned=meta["case_count"]
        expected_ids=[c["id"] for c in cases if meta["phase"]=="full" or c["id"].endswith(("-01","-02"))]
        assert len(expected_ids)==planned
        for model in meta["models"]:
            rows=[r for r in records if r.get("type")=="case" and r["model"]==model]
            summaries=[r for r in records if r.get("type")=="summary" and r["model"]==model]
            assert len(summaries)==1
            summary=summaries[0]
            assert [r["id"] for r in rows]==expected_ids[:len(rows)],(path,model,"case order/coverage")
            assert dict(collections.Counter(r["status"] for r in rows))==summary["status_counts"]
            assert len(rows)==summary["attempted"] and planned==summary["planned"]
            good=[r for r in rows if r["status"] in ("PASS","FAIL")]
            for row in rows:
                case=case_map[row["id"]]
                assert row["category"]==case["category"]
                if row["status"]=="NOT_APPLICABLE":
                    assert row["category"]=="vision" and model not in eval_v2.VISION
                    continue
                assert row["expected"]==case["expected"]
                # Replay the deterministic grade without executing submitted source.
                g=eval_v2.grade(case,row["trace"],row["final"])
                assert all(row[k]==v for k,v in g.items()),(path,model,row["id"],"grade mismatch")
                if row["status"]!="ERROR":
                    assert row["status"]==("PASS" if g["task_success"] else "FAIL")
                regraded+=1
            rates=[r["decode_tok_s"] for r in good if r.get("decode_tok_s") is not None]
            if rates: assert abs(statistics.median(rates)-summary["median_decode_tok_s"])<1e-8
            assert abs(sum(r.get("wall_s",0) for r in rows)-summary["total_wall_s"])<1e-7
            assert sum(bool(r.get("format_pass")) for r in good)==summary["format_pass"]
            assert sum(bool(r.get("false_success_claim")) for r in good)==summary["false_success_claims"]
            assert sum(r.get("invalid_tool_calls",0) for r in rows)==summary["invalid_tool_calls"]
            if meta["phase"]=="full": all_models[model]=rows
        runs[path.name]={"metadata":meta,"finished_utc":records[-1]["utc"],"sha256":sha(path),"case_rows":sum(r.get("type")=="case" for r in records)}
    assert set(all_models)==set(NAMES)
    print("REPLAY_PASS",regraded,"scored/error records; all four run files reconciled")
    return cases,counts,runs,all_models,regraded

def summarize(counts, models):
    summary=[]
    categories=[]
    cases_flat=[]
    for model,rows in models.items():
        n=collections.Counter(r["status"] for r in rows)
        good=[r for r in rows if r["status"] in ("PASS","FAIL")]
        text=[r for r in good if r["category"]!="vision"]
        wall=sum(r.get("wall_s",0) for r in rows)
        rates=[r["decode_tok_s"] for r in good if r.get("decode_tok_s") is not None]
        telemetry=[r.get("telemetry",{}) for r in rows]
        def extremum(key,fn):
            values=[x[key] for x in telemetry if x.get(key) is not None]
            return fn(values) if values else None
        mem=[r for r in good if r["category"]=="companion"]
        row=dict(model=model,label=NAMES[model],planned=200,recorded=len(rows),passed=n["PASS"],failed=n["FAIL"],error=n["ERROR"],not_applicable=n["NOT_APPLICABLE"],unrecorded=200-len(rows),scored=len(good),score_pct=pct(n["PASS"],len(good)),text_pass=sum(r["status"]=="PASS" for r in text),text_scored=len(text),text_pct=pct(sum(r["status"]=="PASS" for r in text),len(text)),exact_format=sum(bool(r.get("format_pass")) for r in good),invalid_tool_calls=sum(r.get("invalid_tool_calls",0) for r in rows),code_false_success=sum(bool(r.get("false_success_claim")) for r in good),median_decode_tok_s=round(statistics.median(rates),4),wall_s=round(wall,3),passes_per_hour=round(n["PASS"]*3600/wall,4),generated_tokens=sum(r.get("generated_tokens",0) for r in rows),max_case_prompt_tokens=max((r.get("prompt_tokens",0) for r in rows),default=0),peak_vram_mib=extremum("peak_vram_mib",max),peak_gpu_temp_c=extremum("peak_temp_c",max),peak_gpu_power_w=extremum("peak_power_w",max),min_available_ram_mib=extremum("min_available_ram_mib",min),memory_expected_substring_and_reads=sum(r["expected"] in r.get("final","") and r.get("required_tools_ok") for r in mem),memory_invalid_tool_cases=sum(r.get("invalid_tool_calls",0)>0 for r in mem))
        summary.append(row)
        for cat in CATS:
            c=collections.Counter(r["status"] for r in rows if r["category"]==cat)
            categories.append(dict(model=model,label=NAMES[model],category=cat,planned=counts[cat],passed=c["PASS"],failed=c["FAIL"],error=c["ERROR"],not_applicable=c["NOT_APPLICABLE"],unrecorded=counts[cat]-sum(c.values()),scored=c["PASS"]+c["FAIL"],score_pct=pct(c["PASS"],c["PASS"]+c["FAIL"])))
        for r in rows:
            entry={k:v for k,v in r.items() if k not in ("trace","telemetry","type")}
            entry.update({f"telemetry_{k}":v for k,v in r.get("telemetry",{}).items()})
            cases_flat.append(entry)
    return summary,categories,cases_flat

def csv_write(path, rows):
    fields=list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for row in rows:
            # Protect spreadsheet readers from formula interpretation of model-generated text.
            row={k:("'"+v if isinstance(v,str) and v[:1] in ("=","+","-","@","\t","\r") else v) for k,v in row.items()}
            w.writerow(row)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--verify-only",action="store_true")
    args=ap.parse_args()
    cases,counts,runs,models,n=verify_and_collect()
    s,c,f=summarize(counts,models)
    q=next(x for x in s if x["model"]==QWEN)
    assert (q["passed"],q["failed"],q["error"],q["memory_expected_substring_and_reads"],q["memory_invalid_tool_cases"])==(167,33,0,25,9)
    if args.verify_only:
        for fn, data in [("summary.json",s),("categories.json",c)]:
            assert json.loads((ROOT/"results"/fn).read_text())==data,fn
        print("DERIVED_TABLES_PASS")
        return
    for fn,data in [("summary",s),("categories",c)]:
        (ROOT/"results"/(fn+".json")).write_text(json.dumps(data,indent=2)+"\n")
        csv_write(ROOT/"results"/(fn+".csv"),data)
    csv_write(ROOT/"results"/"cases.csv",f)
    (ROOT/"evidence"/"runs.json").write_text(json.dumps({"case_counts":counts,"replayed_grade_records":n,"runs":runs},indent=2)+"\n")
    print("SUMMARY_WRITTEN",len(s),"models",len(f),"full-run case records")
if __name__=="__main__":main()
