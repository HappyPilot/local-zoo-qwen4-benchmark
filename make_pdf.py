#!/usr/bin/env python3
"""Create a portable English summary PDF from the frozen benchmark tables."""
import json, textwrap
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.image as mpimg
from matplotlib.backends.backend_pdf import PdfPages

ROOT=Path(__file__).resolve().parent
s=json.loads((ROOT/"results/summary.json").read_text())
cats=json.loads((ROOT/"results/categories.json").read_text())
s.sort(key=lambda r:(r["text_scored"]==185,r["text_pct"]),reverse=True)
q=next(r for r in s if r["model"].startswith("qwen4:"))
labels={"Nemotron 3.5 Lightning 30B Q4_0":"Nemotron 30B","Qwen4 35B A3B Q4_K_M":"Qwen4 35B A3B","Devstral Small 2 24B":"Devstral 24B"}
def label(r):return labels.get(r["label"],r["label"])
plt.rcParams.update({"font.family":"DejaVu Sans","pdf.fonttype":42,"font.size":10})
NAVY="#152e43";TEAL="#117f83";GRAY="#556777"
pdf=PdfPages(ROOT/"Qwen4_Benchmark_Report_EN.pdf",metadata={"Title":"Local Zoo | Qwen4 benchmark","Author":"Local Zoo","Subject":"Measured local LLM comparison; synthetic benchmark, December 2026"})
def page(num,title,kicker):
    f=plt.figure(figsize=(8.27,11.69),facecolor="white")
    f.text(.07,.962,"LOCAL ZOO  /  TECHNICAL BENCHMARK",fontsize=9,color=TEAL,fontweight="bold")
    f.text(.07,.921,title,fontsize=22,color=NAVY,fontweight="bold",va="top")
    f.text(.07,.880,kicker,fontsize=10,color=GRAY,va="top")
    f.add_artist(plt.Line2D([.07,.93],[.059,.059],transform=f.transFigure,color="#dce3e8",lw=1))
    f.text(.07,.038,"Frozen run evidence · December 5–6, 2026 · See repository REPORT.md",fontsize=8,color=GRAY)
    f.text(.93,.038,f"{num:02d} / 06",fontsize=8,color=GRAY,ha="right")
    return f
def para(f,y,text,size=11,width=90):
    lines=textwrap.wrap(text,width=width,break_long_words=False,break_on_hyphens=False)
    f.text(.07,y,"\n".join(lines),fontsize=size,linespacing=1.45,color=NAVY,va="top")
    return y-(len(lines)*size*1.45/841.68)-.019
def heading(f,y,text):
    f.text(.07,y,text,fontsize=13,fontweight="bold",color=TEAL,va="top")
    return y-.033
def table(f,top,height,headers,data,widths=None):
    a=f.add_axes([.07,top-height,.86,height]);a.axis("off")
    t=a.table(cellText=data,colLabels=headers,colWidths=widths,cellLoc="left",bbox=[0,0,1,1])
    t.auto_set_font_size(False);t.set_fontsize(9)
    for (i,j),c in t.get_celld().items():
        c.set_edgecolor("white");c.set_linewidth(1);c.PAD=.085
        c.set_facecolor(NAVY if i==0 else ("#edf4f4" if i%2 else "#f5f7f9"))
        c.set_text_props(color="white" if i==0 else NAVY,weight="bold" if i==0 else "normal")
    return top-height-.022
def figure(f,name,y,h):
    a=f.add_axes([.055,y-h,.89,h]);a.imshow(mpimg.imread(ROOT/"figures"/name));a.axis("off")
    return y-h-.018
def end(f):pdf.savefig(f);plt.close(f)

f=page(1,"Qwen4 on RTX 5090 Laptop","Seven models · 200 synthetic cases · Ollama 0.40.21")
for i,(value,caption) in enumerate([("167 / 200","Qwen4 passed"),("86.46","Median decode tok/s"),("0","Qwen4 runtime errors")]):
    x=.07+i*.294
    f.text(x,.815,value,fontsize=22,fontweight="bold",color=TEAL)
    f.text(x,.786,caption,fontsize=9,color=GRAY)
y=heading(f,.73,"Executive summary")
y=para(f,y,"Qwen4 completed all 200 cases (83.5%). It is technically viable on a single 24 GiB-class laptop GPU. Gemma 4 remains the strongest complete strict benchmark on the shared 185 text cases. Qwen4 is a candidate for vision, arithmetic and recurrence research, not a demonstrated replacement for the general-purpose local assistant.")
y=heading(f,y,"Full-suite outcomes")
data=[[label(r),f'{r["passed"]}/{r["scored"]}',f'{r["score_pct"]:.1f}%',str(r["error"]),str(r["not_applicable"]),str(r["unrecorded"])] for r in s]
y=table(f,y,.242,["Model","Pass/scored","Rate","ERROR","N/A","Not reached"],data,[.35,.16,.12,.12,.10,.15])
y=para(f,y,"Denominator = PASS + FAIL. Nemotron stopped after two HTTP 400 exceptions and has incomplete coverage. Text-only models omit vision. Original scores are preserved.",size=9,width=103)
y=para(f,y,"The benchmark uses simulated actions, not live owner tasks. Looped-Qwen4 was not tested in these runs.",size=10,width=96)
end(f)

f=page(2,"Where each model succeeds","Matched coverage and task-family outcomes")
y=figure(f,"common-text.png",.847,.335)
y=heading(f,y,"Passed / scored per family")
families=["code","agent","executive","companion","reason","context","vision","recovery"]
by={(r["model"],r["category"]):r for r in cats}
def cell(r,c):
    v=by[r["model"],c]
    return (f'{v["passed"]}/{v["scored"]}'+("*" if v["error"] or v["unrecorded"] else "")) if v["scored"] else ("N/A" if v["not_applicable"] else "NR")
data=[[label(r),*[cell(r,c) for c in families]] for r in s]
y=table(f,y,.245,["Model","Code","Agent","Exec","Memory","Reason","Ctx","Vision","Recover"],data,[.30]+[.0875]*8)
y=para(f,y,"* Incomplete category; NR = not reached. Gemma scored 174/185 on common text, GPT-OSS 167/185, Qwen4 152/185. The incomplete Nemotron run is excluded from the matched 185-case chart.",size=10,width=98)
end(f)

f=page(3,"Qwen4 failure analysis","33 failures: distinguish protocol from reasoning")
y=heading(f,.838,"The memory result needs careful interpretation")
y=para(f,y,"All 25 memory cases contained the expected literal current decision and the required reads. All failed normalized exact output. Nine also issued ERROR-returning tool calls. This is a diagnostic of answer presence and tool use, not a new semantic grade. Qwen3.8 also failed these 25 exact-output cases while including expected answers.")
y=table(f,y,.20,["Category","Failures","Case evidence"],[
["Memory","25","Expected literal present; exact output failed"],
["Agent","2","agent-18, agent-34"],
["Executive","3","executive-13, -19, -28"],
["Recovery","3","recovery-01, -04, -07"]],[.25,.13,.62])
y=heading(f,y,"Actual action errors")
y=para(f,y,"Executive requested approval where RETRY was expected. Recovery failed to end with verified RECONCILE after an uncertain operation. Agent failures repeatedly looked up nonexistent fixture records. These are meaningful controller/decision defects, not formatting alone.")
y=heading(f,y,"Tool discipline and verification")
y=para(f,y,"Qwen4 had 212 ERROR-returning tool calls versus 42 for Gemma and 88 for GPT-OSS. The code-only false-PASS detector recorded zero Qwen4 instances. This does not prove zero hallucinations or unsafe actions. The original JSONL preserves expected/final answers and tool traces for every recorded case.")
end(f)

f=page(4,"Runtime & resource cost","Observed case timing and shared-system telemetry")
y=figure(f,"decode-speed.png",.847,.32)
y=heading(f,y,"Qwen4 measured profile")
y=table(f,y,.235,["Metric","Observation"],[
["Summed case wall time",f'{q["wall_s"]:.3f} s (30.38 min)'],
["Generated tokens",f'{q["generated_tokens"]:,}'],
["Peak system VRAM",f'{q["peak_vram_mib"]:,} MiB'],
["Peak temperature / power",f'{q["peak_gpu_temp_c"]:.0f} C / {q["peak_gpu_power_w"]:.2f} W'],
["Minimum available RAM",f'{q["min_available_ram_mib"]:,} MiB'],
["Single post-run TTFT probe","126 ms any chunk / 273 ms answer"]],[.5,.5])
y=para(f,y,"The total imported Qwen4 package was 36,981,026,341 bytes. All six referenced blobs were verified during import. The package size exceeds GPU VRAM; per-tensor device placement was not measured. Power peaks are not energy and system extrema are not model-only consumption.",size=10,width=97)
end(f)

f=page(5,"Method & limitations","Reproducible synthetic regression, not a universal leaderboard")
y=heading(f,.838,"Frozen protocol")
y=para(f,y,"Ollama 0.40.21, temperature 0, seed 42, native model thinking defaults, 8,192 default context with larger context cases up to configured 32,768; 1,536 generated tokens per request and up to 8 interaction turns. 16 smoke cases are a subset of the full 200. A 420-second transport read deadline and a two-ERROR stop rule are part of the original harness.")
y=heading(f,y,"Evidence & grading")
y=para(f,y,"Restricted arithmetic AST interpretation checks model-submitted code without executing it. Agent/Executive/recovery grading requires simulated action evidence. Memory/reason/context/vision use normalized exact output. Separate flags report literal output format, ERROR tool replies and a narrow code false-PASS detector.")
y=heading(f,y,"Limits of interpretation")
y=para(f,y,"Repeated task templates, one main run per configuration, public answers, shared GPU contention, different quantizations/native reasoning defaults and a common token cap limit causal conclusions. Gemma reached the generation cap on 7 of 8 reason and 9 of 10 vision failures. A token cap is not equal compute. Vision is a color-grid test, not GUI understanding.")
y=heading(f,y,"Coverage and verification")
y=para(f,y,"The four logs contain 1,363 full-run and 112 smoke case records. The verifier replayed 1,422 scored/error records, reconciled original grades and run summaries, and confirmed the generated corpus. These integrity checks are not independent hardware attestation. See METHODOLOGY.md and the original source files.")
end(f)

f=page(6,"Recommendation & reproduction","Preserve the baseline; measure recurrent reasoning next")
y=heading(f,.838,"Deployment recommendation")
y=para(f,y,"Retain Gemma as the general benchmark baseline and GPT-OSS as a strong text candidate. Use Qwen4 in harder arithmetic, vision and code-repair experiments. Do not promote it to default Companion/Executive until task success, protocol discipline, and recovery improve on independent scenarios.")
y=heading(f,y,"Next experimental steps")
for t in [
"1. Freeze the public corpus for regression; create an unpublished harder holdout with real code defects and incident replay.",
"2. Separate semantic correctness, task outcome, output format and tool discipline. Compare reasoning settings and caps across all models.",
"3. Reproduce Looped-Qwen4 in an isolated compatible runtime. Verify stock/T=1 parity, then T=2/T=3 with matched wall time and compute.",
"4. Test transfer, retention and actual verified task utility before any recurrent model is admitted to Companion."]:
    y=para(f,y,t,size=10,width=98)
y=heading(f,y,"Reproduce and audit")
for t in ["sha256sum -c SHA256SUMS","python3 -B analyze.py --verify-only","python3 -B eval_v2.py --self-test"]:
    f.text(.09,y,t,family="monospace",fontsize=10,color=NAVY,va="top");y-=.025
y-=.01
y=para(f,y,"Read README.md for new inference runs, REPORT.md for complete tables and evidence, and METHODOLOGY.md for metric definitions. Original JSONL, cases-v2.json, eval_v2.py, model digests and the public import receipt are included. No model weights or private production data are distributed.",size=10,width=98)
end(f)
pdf.close()
print("PDF_CREATED")
