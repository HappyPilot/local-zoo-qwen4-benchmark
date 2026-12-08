"""Render the December extension reports from the verified public snapshot."""
import json, pathlib, textwrap, statistics, collections
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.colors import LinearSegmentedColormap
import numpy as np
P=pathlib.Path(__file__).resolve().parent
S=json.loads((P/"summary.json").read_text())
C=json.loads((P/"categories.json").read_text())
M=json.loads((P/"profiles.json").read_text())
SIG=json.loads((P/"sigma.json").read_text())
H=json.loads((P/"historical_maya.json").read_text())
SM=json.loads((P/"smoke.json").read_text())
by={r["profile"]:r for r in S}
matplotlib.rcParams.update({"font.family":"DejaVu Sans","pdf.fonttype":42,"font.size":10,"axes.spines.top":False,"axes.spines.right":False})
NAVY="#142C46"; TEAL="#087E8B"; INK="#21384C"; GRAY="#586B79"; LIGHT="#EAF1F5"; GOLD="#B97A1A"; BLUE="#5278A3"
cats=["code","agent","executive","companion","reason","context","vision","recovery"]
catnames=["Code","Agent","Executive","Companion","Reason","Context","Vision","Recovery"]
NEW=[r for r in S if r["cohort"]=="P0-P2"]+[by["Nemotron Lightning 30B"]]
def fmt(x,n=2):return f"{x:.{n}f}"
def page(pdf,title,kicker,number,subtitle=""):
    f=plt.figure(figsize=(8.27,11.69),facecolor="white")
    f.text(.075,.958,"LOCAL ZOO  /  MODEL EVALUATION",color=TEAL,fontsize=9,weight="bold")
    f.text(.925,.958,kicker,ha="right",fontsize=8,color=GRAY)
    f.add_artist(plt.Line2D([.075,.925],[.943,.943],color=TEAL,lw=1.3,transform=f.transFigure))
    f.text(.075,.904,title,fontsize=21,color=NAVY,weight="bold",va="top")
    if subtitle:f.text(.075,.862,subtitle,fontsize=10,color=GRAY,va="top")
    f.add_artist(plt.Line2D([.075,.925],[.063,.063],color="#CBD9E1",lw=.8,transform=f.transFigure))
    f.text(.075,.039,"DECEMBER 2026   |   Synthetic benchmark   |   Frozen evidence",fontsize=8,color=GRAY)
    f.text(.925,.039,f"{number:02d}",ha="right",fontsize=9,color=GRAY)
    return f
def finish(pdf,f):pdf.savefig(f);plt.close(f)
def paragraph(f,y,text,width=93,size=10.4):
    lines=textwrap.wrap(text,width=width,break_long_words=False,break_on_hyphens=False)
    f.text(.075,y,"\n".join(lines),va="top",fontsize=size,color=INK,linespacing=1.42)
    return y-len(lines)*.019-.023
def section(f,y,h,body):
    f.text(.075,y,h,fontsize=13,color=NAVY,weight="bold",va="top")
    return paragraph(f,y-.031,body)
def note(f,y,text):
    return paragraph(f,y,text,width=105,size=9)
def table(f,bounds,headers,rows,widths,font=9.1):
    ax=f.add_axes(bounds);ax.axis("off")
    t=ax.table(cellText=rows,colLabels=headers,colWidths=widths,cellLoc="left",colLoc="left",bbox=[0,0,1,1])
    t.auto_set_font_size(False);t.set_fontsize(font)
    for (i,j),cell in t.get_celld().items():
        cell.set_edgecolor("white");cell.set_linewidth(.75);cell.PAD=.065
        cell.set_facecolor(NAVY if i==0 else LIGHT if i%2 else "#F7FAFB")
        cell.set_text_props(color="white" if i==0 else INK,weight="bold" if i==0 else "normal")
    return t
def compact_rows(rr):
    return [[r["profile"],f'{r["passed"]}/{r["scored"]}',fmt(r["score_pct"],1)+"%",f'{r["common182_pass"]}/182',fmt(r["median_decode_tok_s"],1),str(r["na"]),str(r["extended_scored"])] for r in rr]
def result_page(pdf,rr,title,kicker,num):
    f=page(pdf,title,kicker,num,"Final scored records; native full score and matched text score.")
    table(f,[.075,.19 if len(rr)>12 else .30,.85,.62 if len(rr)>12 else .51],["Configuration","Pass/scored","Score","Common","tok/s","N/A","Ext."],compact_rows(rr),[.32,.14,.11,.12,.12,.09,.10],8.6 if len(rr)>12 else 9.2)
    note(f,.16 if len(rr)>12 else .26,"Common = 182 identical text IDs; exclude context-03, context-08, context-18 for every profile. Ext. = cases scored with expanded context. Native score excludes N/A and errors; all final full-suite errors are resolved. CPU Dory rates are not GPU rates.")
    finish(pdf,f)
def heatmap(pdf,rr,kicker,num):
    f=page(pdf,"Task-family results",kicker,num,"PASS / scored; unsupported modalities are marked N/A.")
    vals=[];labels=[]
    for r in rr:
        cs=[next(c for c in C if c["profile"]==r["profile"] and c["category"]==k) for k in cats]
        vals.append([c["passed"]/(c["passed"]+c["failed"]) if c["passed"]+c["failed"] else np.nan for c in cs])
        labels.append([f'{c["passed"]}/{c["passed"]+c["failed"]}' if c["passed"]+c["failed"] else "N/A" for c in cs])
    ax=f.add_axes([.28,.17,.645,.62])
    cm=LinearSegmentedColormap.from_list("quality",["#F4D6C4","#F4F7F8","#2C8794"]);cm.set_bad("#D5DDE3")
    ax.imshow(np.ma.masked_invalid(vals),cmap=cm,vmin=0,vmax=1,aspect="auto")
    ax.set_yticks(range(len(rr)),[r["profile"] for r in rr],fontsize=8.2)
    ax.set_xticks(range(8),catnames,rotation=38,ha="left",fontsize=8)
    ax.xaxis.tick_top();ax.tick_params(length=0)
    for i,ls in enumerate(labels):
        for j,lab in enumerate(ls):ax.text(j,i,lab,ha="center",va="center",fontsize=7.7,color="white" if vals[i][j]>.88 else INK)
    for s in ax.spines.values():s.set_visible(False)
    note(f,.12,"Code = restricted arithmetic repair; vision = synthetic color-grid, not real-world visual understanding. Companion requires normalized exact decisions; tool-call evidence is scored separately.")
    finish(pdf,f)
def performance(pdf,rr,kicker,num):
    f=page(pdf,"Performance and reliability",kicker,num,"Median per-case decode rate; retained final attempts only.")
    rows=[[r["profile"],fmt(r["median_decode_tok_s"],1),fmt(r["summed_scored_wall_s"]/60,1),str(r["exact_format"]),str(r["invalid_tool_calls"]),str(r["false_success_claims"]),fmt(r["peak_vram_mib"]/1024,1)] for r in rr]
    table(f,[.075,.22 if len(rr)>12 else .30,.85,.58 if len(rr)>12 else .50],["Configuration","tok/s","Case min","Exact","Tool err","False*","VRAM GiB"],rows,[.31,.115,.12,.10,.12,.095,.14],8.5)
    note(f,.18 if len(rr)>12 else .25,"Case minutes sum scored attempts, not pipeline elapsed time, failed infrastructure attempts, or admission waits. Peak VRAM is sampled whole-system usage; Dory CPU readings include unrelated GPU activity. *False = narrow code false-PASS detector, not a hallucination rate.")
    finish(pdf,f)
def methodology(pdf,kicker,num):
    f=page(pdf,"Experimental protocol",kicker,num,"One fixed synthetic suite; multiple runtime configurations.")
    y=.825
    y=section(f,y,"Hardware and scope","RTX 5090 Laptop GPU (24 GiB nominal VRAM), 64 GB installed RAM, Linux, shared GPU with live services. December 5-7, 2026 PST. Ollama 0.40.21; Dory pinned CPU llama.cpp fork; Sigma PyTorch 2.14.1+cu132 / Transformers 5.25.1 isolated offline GPU runtime. No production model promotion.")
    y=section(f,y,"Corpus and tools","200 deterministic synthetic cases: code 40, agent 40, executive 30, companion 25, reason 20, context 20, vision 15, recovery 10. Five simulated tools: read_record, submit_code, run_check, record_result, dispatch. Restricted AST evaluator checks arithmetic code; generated code is not executed.")
    y=section(f,y,"Shared v2 scoring","PASS/FAIL determined by frozen deterministic grader, required reads and action/receipt evidence; reason/context/vision/companion require normalized exact final answer. Exact-format flag is literal equality. ERROR and NOT_APPLICABLE excluded from score. Recovered ERROR and missing IDs are overlaid; original scored records remain unchanged.")
    y=section(f,y,"Generation settings","Ollama temperature 0, seed 42, native reasoning defaults, 1536 tokens per request, up to 8 interaction turns; default context 8192; retrieval uses 8192/16384/32768. Dory CPU uses 32768 context and per-loop KV cache; timeouts extended for long context. Sigma is separate: 128 generated tokens, 8192 total context, DDIM-32, block 32, guidance 3, score temperature 0.3.")
    note(f,y,"Fixture SHA-256: b3c68aadce5fae3ad4e76aa746b64db1ce24b6349f224bdadc0ecb7ff7562bef")
    finish(pdf,f)
def recurrence(pdf,kicker,num):
    f=page(pdf,"Recurrent depth: VarLoop & Dory",kicker,num,"Quality/latency trade-off on the same 185 text tasks.")
    ax=f.add_axes([.14,.49,.72,.29]);v=[by[f"VarLoop x{i}"] for i in range(1,6)]
    ax.plot(range(1,6),[r["score_pct"] for r in v],"o-",color=TEAL,lw=2,label="VarLoop score")
    ax.set_ylim(85,100);ax.set_xticks(range(1,6));ax.set_ylabel("PASS / scored (%)");ax.set_xlabel("Recurrent passes");ax.grid(alpha=.18)
    bx=ax.twinx();bx.plot(range(1,6),[r["median_decode_tok_s"] for r in v],"s--",color=GOLD,lw=1.6);bx.set_ylabel("Median decode tok/s",color=GOLD);bx.set_ylim(0,150);bx.spines["top"].set_visible(False)
    ax.annotate("97.84%",(4,97.838),xytext=(3.2,99.0),fontsize=9,color=TEAL)
    y=.445
    y=section(f,y,"VarLoop: x4 is the strongest measured trade-off","x1 166/185 at 130.60 tok/s; x2 169/185 at 89.11; x3 178/185 at 55.97; x4 181/185 at 54.51; x5 181/185 at 43.29. x4 ties x5 in aggregate accuracy, is about 26% faster by median decode rate, and records zero ERROR-returning tool replies. Their failed IDs differ. The 26.1B IQ4_NL GGUF metadata was patched on isolated copies.")
    y=section(f,y,"Dory: extra depth did not increase overall accuracy","CPU Q5_K_M x1: 141/185 at 17.97 tok/s; x2: 138/185 at 12.41; x4: 141/185 at 7.81. x4 improves agent and reasoning subsets relative to x1 but loses all 25 Companion fixtures. CPU compatibility result, not a CUDA speed comparison.")
    note(f,y,"These are single-run, shared-host profiles with different runtime settings, not causal proof of a universal depth benefit. Next: blinded independent tasks and adaptive-depth evaluation with fixed compute budgets.")
    finish(pdf,f)
def sigma_page(pdf,kicker,num):
    f=page(pdf,"Sigma 8B: diffusion experiment",kicker,num,"A separate 40-case subset; not included in the 182-case ranking.")
    table(f,[.075,.65,.85,.15],["Profile","PASS","FAIL","Unsupported","Recorded"],[["Original v3","0","28","12","40"],["Stop-aware v4","11","17","12","40"]],[.35,.15,.15,.19,.16],10)
    table(f,[.075,.51,.85,.10],["v4 category","PASS","FAIL","Unsupported"],[["Reasoning","3","17","0"],["Context","8","0","12"]],[.43,.19,.19,.19],9.5)
    y=.47
    y=section(f,y,"Why the first run failed","The published sampler checked decoded stop strings after skip_special_tokens=True removed EOS. 26/28 original generated responses contained a legacy next-turn marker. The new adapter preserves raw tokens, stops on chat protocol delimiters and grades the complete first assistant turn. It never extracts an arbitrary correct number from a wrong answer.")
    y=section(f,y,"Base technical smoke","Three 32-token France completion probes produced Paris followed by repetition: DDIM-32 3.119 s / 66 NFE; DDIM-16 1.379 s / 34 NFE; DDIM-8 0.725 s / 18 NFE. Not a scored quality test. Instruct v4 achieved 11/28 = 39.29% on supported cases (27.5% of all 40 planned).")
    note(f,y,"All 12 unsupported contexts exceed the declared 8192-token total budget. The 128-token cap is different from the main suite. Do not infer general intelligence, or claim a fair equal-compute comparison.")
    finish(pdf,f)
def incidents(pdf,kicker,num):
    f=page(pdf,"Failures, recovery and verification",kicker,num,"Historical failures remain in original ledgers.")
    y=.825
    for h,t in [
        ("Bolt 74B","Original DFlash configuration failed CUDA allocation; isolated no-draft IQ2_XXS profile retains weights/projector, num_gpu=24 and batch=128. 150 PASS/11 FAIL/2 ERROR from first 163 records; 39 unresolved rows recovered to 186/200. Context-03, -08, -18 required expanded context; report separately."),
        ("Dory 4B","Original Ollama smoke failed because the architecture was unsupported. Pinned CPU llama.cpp fork 98a74c97... and Q5_K_M model enabled inference. x2 recovered 96 rows (truncated JSON at token cap, plus remaining cases); x4 recovered 42 rows after context transport timeouts. Same 1536-token per-request budget; long context transport deadline raised to 1200 s."),
        ("Lightning 30B","Two HTTP 400 overflow variants caused early stop. New classifier recognized explicit token counts; context increased to a bounded power of two and original errors retained. All 39 missing/error rows recorded, including 15 vision N/A and three successful expanded-context cases."),
        ("Sigma 8B","CLORE terminated initial containers (exit 137, no confirmed OOM). Fixed-name allowlist and survival checks passed. CUDA load then exposed missing C compiler in optional native JIT; per-container TORCH_DISABLE_NATIVE_JIT=1 resolved it, with CUDA BMM parity check. v4 stop adapter repaired turn boundaries. A transient CLORE restart interrupted v4 after 20 cases; resume completed all 40."),
    ]: y=section(f,y,h,t)
    note(f,y,"Final offline replay: 17 profiles / 3400 case records / 136 category rows, 80 Sigma Instruct records and 3 Base probes. Offline consistency is not independent inference replication.")
    finish(pdf,f)
def historical(pdf,kicker,num):
    f=page(pdf,"Earlier experiments: November 24",kicker,num,"Historical 40-case matched corpus; separate from December suite.")
    order=[("inkling-medium","Inkling / Maya medium","139.703"),("inkling-none","Inkling / Maya none","54.788"),("gemma12","Gemma 4 12B no thinking","19.070"),("gemma26","Gemma 4 26B no thinking","27.300"),("qwen9","Qwen3.5 9B CPU","314.620"),("ornith35","Ornith1.5 35B","59.380")]
    rows=[[name,f'{H["scores"][k]["strict"]}/40',f'{H["scores"][k]["semantic_with_project_prefix"]}/40',t] for k,name,t in order]
    table(f,[.075,.57,.85,.23],["Profile","Strict","Alias-only","Hot seconds"],rows,[.46,.17,.18,.19],9.4)
    y=.525
    y=section(f,y,"Interpretation","Maya medium used a 640-token budget versus 220 for none; model/runtime and compute budgets differ. The alias-only rescoring tolerates unambiguous 'Project <name>' prefixes when the task count matches. It is a post-hoc diagnostic, not a new benchmark score.")
    y=section(f,y,"November 22 smoke","Inkling Maya and Qwen3.8 both passed 6/6 short checks. One short coding probe generated identical 97-token source in 0.763 s with DSpark vs 1.172 s without. These are historical diagnostic observations, not full-suite results.")
    note(f,y,"Historical scope: the archived Nov 22/24 Inkling study plus the prior published Dec 5 reference corpus. Other older project-specific, finance, vision and router experiments are not merged into a numerical leaderboard without verified matching fixtures.")
    finish(pdf,f)
def ranking(pdf,kicker,num):
    f=page(pdf,"Matched text leaderboard",kicker,num,"Same 182 IDs across 17 configurations; no expanded-context cases.")
    rr=sorted(S,key=lambda r:r["common182_pass"])
    ax=f.add_axes([.29,.17,.56,.65])
    ax.barh(range(len(rr)),[r["common182_pct"] for r in rr],color=[TEAL if r["cohort"]=="P0-P2" else BLUE for r in rr],height=.7)
    ax.set_yticks(range(len(rr)),[r["profile"] for r in rr],fontsize=8.5);ax.set_xlim(0,106);ax.set_xticks([0,25,50,75,100]);ax.set_xlabel("PASS (%)");ax.grid(axis="x",alpha=.18);ax.set_axisbelow(True)
    for i,r in enumerate(rr):ax.text(r["common182_pct"]+1,i,fmt(r["common182_pct"],1)+"%",va="center",fontsize=8,color=INK)
    for s in ax.spines.values():s.set_visible(False)
    note(f,.115,"Gemma 4: 171/182; Bolt: 169/182; VarLoop x4/x5: 178/182. This controls case IDs and the three known expanded-context changes, not native reasoning, hardware placement or total compute.")
    finish(pdf,f)
def recommendations(pdf,kicker,num):
    f=page(pdf,"Local Zoo deployment implications",kicker,num,"Candidates for validation, not authorization to change production.")
    y=.825
    for h,t in [
      ("Complex reasoning / CRI","Use VarLoop x4 as the challenger for independent evaluation of multi-step reasoning, agent actions and recurrent-depth routing. x1 is a high-throughput option; its executive 20/30 and one false-PASS mean it is not a safe default for critical operations."),
      ("Executive / DevTeam","Gemma 4 and Inkling scored 30/30 executive; VarLoop x4 27/30, but 40/40 agent and 10/10 recovery with zero ERROR-returning tool replies. Route by task family and require receipts, deterministic validation and independent review. Bolt offers strong 40/40 agent and 24/25 companion but much lower throughput."),
      ("Companion / perception","Gemma 4 and VarLoop x1-x5 reached 25/25 companion; Inkling 17/25 with 15/15 synthetic vision. Qwen4 also 15/15 vision but 0/25 strict companion. Keep existing routing until harder, realistic multilingual context and visual tasks establish advantage."),
      ("Avoid premature promotion","Dory's CPU profile is useful as a research baseline, not a general production upgrade. Sigma is exploratory; 3/20 reasoning and 12 unsupported context cases make it unsuitable as a general router default. Lightning is fast but weaker on memory/recovery."),
    ]:y=section(f,y,h,t)
    note(f,y,"Next: independently generated holdout, matched context and token/wall budgets, repeated seeds, real agent tasks, long-context and multimodal checks, GPU admission and end-to-end reliability. No production change or broad security claim.")
    finish(pdf,f)
def cover(pdf,kicker,combined):
    f=page(pdf,"Local model benchmark" if combined else "P0-P2 candidate evaluation",kicker,1,"Technical report  |  December 5-7, 2026  |  RTX 5090 Laptop")
    f.text(.075,.782,"17" if combined else "10",fontsize=54,color=NAVY,weight="bold")
    f.text(.075,.735,"full-suite configurations" if combined else "new full-suite configurations",fontsize=13,color=GRAY)
    f.text(.57,.782,"3,400" if combined else "2,000",fontsize=43,color=TEAL,weight="bold")
    f.text(.57,.735,"case records",fontsize=13,color=GRAY)
    y=.678
    y=section(f,y,"Executive conclusion","All 17 full profiles have 200 terminal records, with modality exclusions explicitly marked. The new series adds Inkling, Bolt, five VarLoop depths, three Dory depths and separate Sigma Base/Instruct probes. Lightning recovery closes the prior reference run." if combined else "All ten new full-suite profiles are complete; Bolt and Lightning recovery retained historical errors. Sigma Base ran three smoke probes and Instruct completed both 40-case versions. No production routing was modified.")
    y=section(f,y,"Strongest result","VarLoop x4 and x5: 181/185 strict task successes (97.84%). x4 has higher median decoding speed (54.51 vs 43.29 tok/s) and zero recorded ERROR tool replies. On the strictly matched 182-case text subset both reach 178/182 (97.80%).")
    y=section(f,y,"Multimodal and throughput","Bolt 186/200 (93.0%) with expanded context on three IDs; Inkling 181/200 (90.5%), including 15/15 synthetic vision and 100.96 tok/s. Gemma 4 remains a strong reference: 174/185 text. Dory was CPU-only; Sigma v4 scored 11/28 supported cases.")
    note(f,y,"Evidence: original frozen v2 corpus, append-only recovery ledgers, deterministic replay and machine-readable aggregate files. Source hashes and profile metadata accompany the GitHub snapshot.")
    finish(pdf,f)
with PdfPages(P/"P0-P2_Detailed_Benchmark_Report_EN.pdf",metadata={"Title":"Local Zoo P0-P2 detailed benchmark","Author":"Local Zoo","Subject":"December 2026 local inference evaluation"}) as pdf:
    k="P0-P2 / DETAILED";cover(pdf,k,False);methodology(pdf,k,2);result_page(pdf,NEW,"New candidates and recovery",k,3);heatmap(pdf,NEW,k,4);performance(pdf,NEW,k,5);recurrence(pdf,k,6);sigma_page(pdf,k,7);incidents(pdf,k,8);recommendations(pdf,k,9)
with PdfPages(P/"Combined_Local_Model_Benchmark_Report_EN.pdf",metadata={"Title":"Local Zoo combined model benchmark","Author":"Local Zoo","Subject":"Reference and challenger synthetic benchmark"}) as pdf:
    k="COMBINED / REFERENCE + NEW";cover(pdf,k,True);methodology(pdf,k,2);ranking(pdf,k,3);result_page(pdf,S,"Full-suite results",k,4);heatmap(pdf,S,k,5);performance(pdf,S,k,6);recurrence(pdf,k,7);sigma_page(pdf,k,8);historical(pdf,k,9);incidents(pdf,k,10);recommendations(pdf,k,11)
print("PDF_RENDER_PASS",[(p.name,p.stat().st_size) for p in P.glob("*.pdf")])
