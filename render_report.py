#!/usr/bin/env python3
"""Regenerate English report tables and figures from the verified summary."""
from pathlib import Path
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Patch

ROOT=Path(__file__).resolve().parent
rows=json.loads((ROOT/"results/summary.json").read_text())
cats=json.loads((ROOT/"results/categories.json").read_text())
order=sorted(rows,key=lambda r:(r["text_scored"]==185,r["text_pct"]),reverse=True)
short={
"Gemma 4 26B":"Gemma 4 26B","Qwen3.8 27B":"Qwen3.8 27B",
"GPT-OSS 20B":"GPT-OSS 20B","Qwen3-Coder 30B":"Qwen3-Coder 30B",
"Devstral Small 2 24B":"Devstral 24B","Nemotron 3.5 Lightning 30B Q4_0":"Nemotron 30B",
"Qwen4 35B A3B Q4_K_M":"Qwen4 35B A3B"}
def name(r):return short[r["label"]]
def table(headers, records):
    return "\n".join(["| "+" | ".join(headers)+" |","| "+" | ".join("---" for _ in headers)+" |",*["| "+" | ".join(map(str,r))+" |" for r in records]])
overall=table(["Model","PASS / scored","Score","ERROR","N/A","Unrecorded","Decode tok/s","Case min"],
    [(name(r),f'{r["passed"]}/{r["scored"]}',f'{r["score_pct"]:.1f}%',r["error"],r["not_applicable"],r["unrecorded"],f'{r["median_decode_tok_s"]:.1f}',f'{r["wall_s"]/60:.1f}') for r in order])
families=["code","agent","executive","companion","reason","context","vision","recovery"]
by={(r["model"],r["category"]):r for r in cats}
def cell(r,cat):
    c=by[r["model"],cat]
    if not c["scored"]:
        return "N/A" if c["not_applicable"] else "Not run"
    return f'{c["passed"]}/{c["scored"]}'+("*" if c["error"] or c["unrecorded"] else "")
category=table(["Model",*families],[(name(r),*[cell(r,c) for c in families]) for r in order])+"\n\n* Partial coverage; excluded from directly matched category comparisons."
perf=table(["Model","Exact format","ERROR tool replies","Code false-PASS","Peak VRAM GiB","Peak °C","Peak W","Min free RAM GiB"],
    [(name(r),f'{r["exact_format"]}/{r["scored"]}',r["invalid_tool_calls"],r["code_false_success"],f'{r["peak_vram_mib"]/1024:.2f}',f'{r["peak_gpu_temp_c"]:.0f}',f'{r["peak_gpu_power_w"]:.1f}',f'{r["min_available_ram_mib"]/1024:.2f}') for r in order])
def update(path,section,content):
    s=path.read_text();start=f"<!-- GENERATED_{section}_START -->";end=f"<!-- GENERATED_{section}_END -->"
    i=s.index(start)+len(start);j=s.index(end,i)
    path.write_text(s[:i]+"\n"+content+"\n"+s[j:])
for p in [ROOT/"README.md",ROOT/"REPORT.md"]:update(p,"TABLE",overall)
update(ROOT/"REPORT.md","CATEGORY",category)
update(ROOT/"REPORT.md","PERFORMANCE",perf)
plt.rcParams.update({"font.family":"DejaVu Sans","font.size":10,"axes.spines.top":False,"axes.spines.right":False,"axes.spines.left":False,"axes.titleweight":"bold"})
figdir=ROOT/"figures"
figdir.mkdir(exist_ok=True)
def bar_chart(data,field,title,subtitle,filename,limit,fmt,xlabel):
    fig,ax=plt.subplots(figsize=(10,4.6))
    fig.subplots_adjust(left=.24,right=.94,top=.77,bottom=.16)
    fig.text(.06,.94,title,fontsize=19,fontweight="bold",color="#142a40")
    fig.text(.06,.865,subtitle,fontsize=10,color="#536477")
    bars=ax.barh([name(r) for r in data],[r[field] for r in data],color=["#117f83" if r["model"].startswith("qwen4:") else "#748ca4" for r in data],height=.62)
    ax.invert_yaxis();ax.set_xlim(0,limit);ax.grid(axis="x",alpha=.16);ax.set_axisbelow(True);ax.tick_params(axis="y",length=0)
    for b,r in zip(bars,data):ax.text(b.get_width()+limit*.012,b.get_y()+b.get_height()/2,fmt(r),va="center",fontsize=10,color="#142a40")
    ax.set_xlabel(xlabel);fig.savefig(figdir/filename,dpi=170,facecolor="white");plt.close(fig)
bar_chart([r for r in order if r["text_scored"]==185],"text_pass","Shared 185 text cases","Strict v2 score; incomplete Nemotron run excluded.","common-text.png",211,lambda r:f'{r["text_pass"]}/185  ({r["text_pct"]:.1f}%)',"Passed cases")
bar_chart(sorted(rows,key=lambda r:r["median_decode_tok_s"],reverse=True),"median_decode_tok_s","Median decoding speed","Per-case median, not total task throughput; Nemotron coverage is partial.","decode-speed.png",165,lambda r:f'{r["median_decode_tok_s"]:.1f}',"Tokens per second")
fig,ax=plt.subplots(figsize=(12,5.4))
fig.subplots_adjust(left=.22,right=.97,top=.77,bottom=.16)
fig.text(.05,.94,"Task-family performance",fontsize=19,fontweight="bold",color="#142a40")
fig.text(.05,.86,"Passed / scored cases. Gray = skipped or not reached; * = incomplete coverage.",fontsize=10,color="#536477")
matrix=np.array([[by[r["model"],c]["score_pct"] if by[r["model"],c]["scored"] else np.nan for c in families] for r in order])
cmap=LinearSegmentedColormap.from_list("performance",["#f3e8d9","#e0e7ed","#65b3b2","#117f83"])
cmap.set_bad("#e8eaed")
ax.imshow(np.ma.masked_invalid(matrix),cmap=cmap,vmin=0,vmax=100,aspect="auto")
ax.set_xticks(range(len(families)),["Code","Agent","Executive","Memory","Reason","Context","Vision","Recovery"]);ax.set_yticks(range(len(order)),[name(r) for r in order]);ax.tick_params(length=0)
for i,r in enumerate(order):
    for j,c in enumerate(families):
        t=cell(r,c);ax.text(j,i,t,ha="center",va="center",fontsize=10,color="white" if matrix[i,j]>=85 else "#23384b",fontweight="medium")
for spine in ax.spines.values():spine.set_visible(False)
fig.savefig(figdir/"categories.png",dpi=170,facecolor="white");plt.close(fig)
print("REPORT_TABLES_AND_FIGURES_PASS")
