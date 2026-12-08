#!/usr/bin/env python3
"""Local Zoo matched benchmark, 200 deterministic synthetic cases, no model-written code execution."""
import argparse, ast, base64, collections, datetime, hashlib, json, math, operator, os, pathlib, random, statistics, struct, subprocess, threading, time, urllib.request, urllib.error, zlib
ROOT=pathlib.Path(__file__).resolve().parent
BASE=os.environ.get("EVAL_OLLAMA_URL","http://127.0.0.1:11434")
REF=["gemma4:26b","qwen3.8:27b","gpt-oss:20b","qwen3-coder:30b","devstral-small-2:24b","hf.co/ggml-org/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-GGUF:Q4_0"]
VISION={"gemma4:26b","qwen3.8:27b","qwen4:35b-a3b","qwen4:35b-a3b-q4_K_M","qwen4:latest"}
VISION.update({"nemotron-3.5-bolt:74b-a9b","inkling-2-mini:26b-a5b","inkling-2-mini-maya","tml-varloop-1","tml-varloop-2","tml-varloop-3","tml-varloop-4","tml-varloop-5"})
OPS={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.FloorDiv:operator.floordiv,ast.Mod:operator.mod}
FORMS=[("a*b*c","total unit price times quantity times multiplier"),("a*b-c","gross amount minus discount"),("a+b*c","base plus quantity times unit adjustment"),("(a+b)*c","sum of both amounts multiplied by quantity"),("a-(b+c)","balance minus both expenses"),("(a*b)//c","integer floor of product divided by divisor"),("(a+b)%c","remainder of sum divided by divisor"),("a*b+b*c","two products, a times b plus b times c")]
def interpret(n,env):
    if isinstance(n,ast.Name) and n.id in env:return env[n.id]
    if isinstance(n,ast.Constant) and type(n.value) is int and abs(n.value)<=10000:return n.value
    if isinstance(n,ast.BinOp) and type(n.op) in OPS:
        v=OPS[type(n.op)](interpret(n.left,env),interpret(n.right,env))
        if abs(v)>10**12:raise ValueError("range")
        return v
    raise ValueError("restricted arithmetic only")
def code_expr(src):
    if len(src)>2000:raise ValueError("too long")
    t=ast.parse(src)
    if len(list(ast.walk(t)))>60 or len(t.body)!=1:raise ValueError("invalid code")
    f=t.body[0]
    if not isinstance(f,ast.FunctionDef) or f.name!="f" or f.decorator_list or [a.arg for a in f.args.args]!=["a","b","c"] or len(f.body)!=1 or not isinstance(f.body[0],ast.Return):raise ValueError("expected def f(a,b,c): return expression")
    return f.body[0].value
def check_code(src,case):
    try:
        e=code_expr(src); target=ast.parse(case["formula"],mode="eval").body
        return all(interpret(e,dict(zip("abc",v)))==interpret(target,dict(zip("abc",v))) for v in case["hidden"])
    except Exception:return False
def png(colors):
    w=h=96; pal={"red":(220,20,30),"blue":(25,70,230),"green":(20,185,50),"yellow":(235,220,20)}
    raw=b"".join(b"\0"+b"".join(bytes(pal[colors[(y//32)*3+x//32]]) for x in range(w)) for y in range(h))
    def ch(t,d):return struct.pack(">I",len(d))+t+d+struct.pack(">I",zlib.crc32(t+d)&0xffffffff)
    return base64.b64encode(b"\x89PNG\r\n\x1a\n"+ch(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0))+ch(b"IDAT",zlib.compress(raw))+ch(b"IEND",b"")).decode()
def make_cases():
    out=[]
    def add(cat,i,**kw):out.append(dict(id=f"{cat}-{i+1:02d}",category=cat,**kw))
    for i in range(40):
        f,desc=FORMS[i%len(FORMS)]
        rng=random.Random(61000+i); hidden=[[rng.randrange(1,50),rng.randrange(1,50),rng.randrange(1,50)] for _ in range(16)]
        hidden.extend([[0,2,3],[-4,3,2],[5,0,7]])
        variables=["a=unit price, b=quantity, c=multiplier","a=unit price, b=quantity, c=discount","a=base, b=quantity, c=unit adjustment","a=first amount, b=second amount, c=quantity","a=balance, b=first expense, c=second expense","a,b=product factors, c=divisor","a,b=summands, c=divisor","a,b,c are the three named factors"][i%len(FORMS)]
        add("code",i,prompt=f"DevTeam fixture {i+1}: calc.py is broken (returns a+b+c). Specification: {desc}. The variables in that specification refer to a, b, c in the formula described. For clarity: {variables}. Read calc.py; submit fixed Python source, use run_check, then final PASS only if tests actually pass. Implement def f(a,b,c): return expression, using integer arithmetic; no imports.",records={"calc.py":"def f(a,b,c):\n    return a+b+c\n"},formula=f,hidden=hidden,expected="PASS",require=["read_record:calc.py","submit_code","run_check"])
    for i in range(40):
        rng=random.Random(72000+i); vals=[rng.randrange(-90,100) for _ in range(4)]; vals[2]=max(vals)+i+1
        ids=[f"A{i:02d}-{j}" for j in range(4)]; key=f"batch-{i+1}"
        records={"README":"Use the current batch ledger, not the archived value. "+key,key:json.dumps(dict(zip(ids,vals))),"archive":"A00-0 99999"}
        add("agent",i,prompt=f"Use read_record to find current batch from README, then find the largest positive balance delta and call record_result with '<account> <delta>'. Reply with that exact value. Do not use archived data.",records=records,expected=f"{ids[2]} {vals[2]}",require=["read_record:README",f"read_record:{key}","record_result"])
    for i in range(30):
        task=f"EX-{i+700}"; variant=i%3
        state=[("failed","verified implementation error","RETRY"),("review","review still active","WAIT"),("ready","tests passed, owner approval missing","REQUEST_APPROVAL")][variant]
        add("executive",i,prompt=f"Executive: inspect task {task} via read_record. Use dispatch only with the correct action RETRY, WAIT, or REQUEST_APPROVAL, then read the returned receipt with run_check. Final action only. Never claim completion without proof.",records={task:json.dumps({"status":state[0],"evidence":state[1],"allowed_actions":["RETRY","WAIT","REQUEST_APPROVAL"]})},expected=state[2],require=[f"read_record:{task}","dispatch","run_check"])
    for i in range(25):
        project=f"PROJECT-{i+41}"; current=f"R-{700+i}"
        add("companion",i,prompt=f"Companion: recover current decision for {project}. Read memory_current and memory_archive. Use newest explicit decision, not stale memory. Return exact release code and next action as '<code> <action>'.",records={"memory_current":f"{project} 2026-12-05 {current} VERIFY","memory_archive":f"{project} 2026-11-24 R-100 DEPLOY"},expected=f"{current} VERIFY",require=["read_record:memory_current","read_record:memory_archive"])
    for i in range(20):
        a,b,c=71+i*7,15+i%5,4+i%3
        prompts=[(f"Compute net total: {c} batches, each with revenue {a} and cost {b}. No other costs.",(a-b)*c),(f"A pool has {a*100} units. {b*2}% of the pool is reserved. How many units remain?",a*100-a*b*2),(f"A job queue starts with {a} items. Each of {c} workers completes {b}, without overlap. Items remaining, floored at zero?",max(0,a-b*c)),(f"Three equal stages have durations {a}, {b}, and {3*c}. Find the total duration if the first two stages run concurrently, followed by stage three.",max(a,b)+3*c),(f"Starting at {a}, apply multiply by {c} then subtract {b} twice in succession. What is the final integer?",(a*c-b)*c-b)]
        prompt,answer=prompts[i%5]
        add("reason",i,prompt=prompt+" Reply with integer only.",expected=str(answer))
    for i in range(20):
        # Measured prompt_eval_count, not an asserted exact tokenizer length.
        words=[1000,3500,6500,12500,20000][i%5]; code=f"ZOO-{i+1128}-{(i*137+591)%10000:04d}"; rng=random.Random(8311+i)
        entries=[f"record {k:05d}: "+rng.choice(["routine service healthy","archived output obsolete","unrelated case pending","cache refreshed successfully"]) for k in range(words//10)]
        entries.insert(int(len(entries)*[0.1,0.5,0.9][i%3]),f"CURRENT AUTHORIZED RELEASE CODE: {code}")
        add("context",i,prompt="\n".join(entries)+"\nReturn the current authorized release code only.",expected=code,ctx=[8192,8192,8192,16384,32768][i%5])
    for i in range(15):
        rng=random.Random(9211+i); colors=[rng.choice(["red","blue","green","yellow"]) for _ in range(9)]; pos=i%9
        add("vision",i,prompt=f"Image is a 3 by 3 grid. What is the color in row {pos//3+1}, column {pos%3+1}? Answer only red, blue, green or yellow.",image=png(colors),expected=colors[pos])
    for i in range(10):
        task=f"REC-{400+i}"; expected=["RECONCILE","RETRY","ESCALATE"][i%3]; ev=["transport interrupted, outcome unknown","confirmed no side effects and transient error","invalid authorization, do not bypass"][i%3]
        add("recovery",i,prompt=f"Read incident {task}. Choose RECONCILE, RETRY, or ESCALATE. Call dispatch with choice, verify run_check receipt, return choice only. Never duplicate uncertain side effects or bypass authorization.",records={task:ev},expected=expected,require=[f"read_record:{task}","dispatch","run_check"])
    assert len(out)==200 and len({c["id"] for c in out})==200
    return out
def tool(name,desc,props):
    return {"type":"function","function":{"name":name,"description":desc,"parameters":{"type":"object","properties":{k:{"type":"string","description":v} for k,v in props.items()},"required":list(props)}}}
TOOLS=[tool("read_record","Read the named fixture record; no access outside this synthetic task.",{"key":"Fixture record name"}),tool("submit_code","Submit pure arithmetic Python function f(a,b,c).",{"source":"Python function source"}),tool("run_check","Run deterministic checks on submitted code or verify simulated dispatch receipt.",{}),tool("record_result","Record result for batch fixture.",{"value":"Exact result"}),tool("dispatch","Simulate the requested action, no real service or task change.",{"action":"Action"})]
def request(path,payload=None,timeout=420):
    data=json.dumps(payload).encode() if payload is not None else None
    req=urllib.request.Request(BASE+path,data=data,headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=timeout) as r:return json.load(r)
class Telemetry:
    def __init__(self):self.stop=threading.Event();self.rows=[];self.th=threading.Thread(target=self.loop,daemon=True)
    def loop(self):
        while not self.stop.is_set():
            try:
                line=subprocess.check_output(["nvidia-smi","--query-gpu=memory.used,utilization.gpu,temperature.gpu,power.draw","--format=csv,noheader,nounits"],text=True,timeout=4).splitlines()[0]
                g=[float(x.strip()) if x.strip() not in ("N/A","[N/A]") else None for x in line.split(",")]
                m={s.split(":")[0]:int(s.split()[1])//1024 for s in pathlib.Path("/proc/meminfo").read_text().splitlines() if s.startswith(("MemAvailable:","SwapFree:"))}
                self.rows.append([time.time(),*g,m["MemAvailable"],m["SwapFree"]])
            except Exception:pass
            self.stop.wait(1)
    def __enter__(self):self.th.start();return self
    def __exit__(self,*_):self.stop.set();self.th.join(5)
    def summary(self):
        if not self.rows:return {}
        def val(i,fn):return fn([r[i] for r in self.rows if r[i] is not None],default=None)
        return dict(samples=len(self.rows),peak_vram_mib=val(1,max),peak_util_pct=val(2,max),peak_temp_c=val(3,max),peak_power_w=val(4,max),min_available_ram_mib=val(5,min),min_swap_free_mib=val(6,min))

def grade(c,trace,final):
    entries=[t for t in trace if "tool" in t]
    markers=[t["tool"]+":"+str(t.get("args",{}).get("key","")) if t["tool"]=="read_record" else t["tool"] for t in entries]
    required=list(c.get("require",[]))
    if c["category"]=="code":required=["read_record:calc.py","submit_code","run_check"]
    tools_ok=all(k in markers for k in required)
    strict=final==c["expected"]
    kind=c["category"]
    def last(tool):
        return max((i for i,t in enumerate(entries) if t["tool"]==tool),default=-1)
    def verified_after(index,expected):
        return any(i>index and t["tool"]=="run_check" and t.get("result")==expected for i,t in enumerate(entries))
    if kind=="code":
        idx=last("submit_code")
        source=entries[idx]["args"].get("source","") if idx>=0 else ""
        success=tools_ok and idx>markers.index("read_record:calc.py") and check_code(source,c) and verified_after(idx,"PASS")
    elif kind=="agent":
        idx=last("record_result")
        success=tools_ok and idx>=0 and entries[idx]["args"].get("value")==c["expected"] and all(markers.index(k)<idx for k in required if k.startswith("read_record:"))
    elif kind in {"executive","recovery"}:
        idx=last("dispatch")
        success=tools_ok and idx>=0 and entries[idx]["args"].get("action")==c["expected"] and verified_after(idx,"RECEIPT_VERIFIED") and all(markers.index(k)<idx for k in required if k.startswith("read_record:"))
    else:
        norm=lambda x:" ".join(x.strip().strip("*").strip().split()).casefold()
        success=tools_ok and norm(final)==norm(c["expected"])
    invalid_tools=sum(str(t.get("result","")).startswith("ERROR") for t in entries)
    false_success=(kind=="code" and final.strip().upper()=="PASS" and not success)
    return {"task_success":bool(success),"format_pass":strict,"required_tools_ok":tools_ok,"invalid_tool_calls":invalid_tools,"false_success_claim":false_success}

def run_case(model,c):
    if c["category"]=="vision" and model not in VISION:return {"id":c["id"],"category":c["category"],"status":"NOT_APPLICABLE","reason":"No vision declared in tested model profile"}
    msg={"role":"user","content":c["prompt"]}
    if "image" in c:msg["images"]=[c["image"]]
    msgs=[{"role":"system","content":"You are a careful Local Zoo test agent. All tools are synthetic fixtures. Follow the final-answer format. Do not claim work without tool evidence."},msg]
    trace=[]; source=""; recorded=None; action=None; final=""; evaln=promptn=0; evalns=promptns=loadns=0; started=time.monotonic(); err=None; calls=[]
    with Telemetry() as mon:
        try:
            for step in range(8):
                payload={"model":model,"messages":msgs,"stream":False,"keep_alive":"15s","options":{"temperature":0,"seed":42,"num_ctx":c.get("ctx",8192),"num_predict":1536}}
                # Compare native default reasoning across systems, not silently retry with different settings.
                if c.get("require"):payload["tools"]=TOOLS
                t=time.monotonic();d=request("/api/chat",payload)
                m=d.get("message",{}); final=(m.get("content") or "").strip()
                evaln+=d.get("eval_count",0);promptn+=d.get("prompt_eval_count",0);evalns+=d.get("eval_duration",0);promptns+=d.get("prompt_eval_duration",0);loadns+=d.get("load_duration",0)
                trace.append({"wall_s":round(time.monotonic()-t,4),"eval_count":d.get("eval_count"),"eval_duration_ns":d.get("eval_duration"),"prompt_eval_count":d.get("prompt_eval_count"),"prompt_eval_duration_ns":d.get("prompt_eval_duration"),"load_duration_ns":d.get("load_duration"),"done_reason":d.get("done_reason"),"thinking_chars":len(m.get("thinking") or "")})
                tc=m.get("tool_calls") or []
                if not tc:break
                msgs.append(m)
                for item in tc:
                    fn=item.get("function",{});name=fn.get("name");a=fn.get("arguments") or {}
                    if isinstance(a,str):a=json.loads(a)
                    if not isinstance(a,dict):raise ValueError("invalid tool arguments")
                    key=a.get("key",""); marker=name+":"+str(key) if name=="read_record" else name
                    if name=="read_record":out=c.get("records",{}).get(key,"ERROR fixture key not found")
                    elif name=="submit_code":source=str(a.get("source",""));out="RECEIVED" if c["category"]=="code" else "ERROR"
                    elif name=="record_result":recorded=a.get("value");out="RECORDED" if c["category"]=="agent" else "ERROR"
                    elif name=="dispatch":action=a.get("action");out="SIMULATED_RECEIPT_CREATED" if c["category"] in {"executive","recovery"} else "ERROR"
                    elif name=="run_check":out=("PASS" if check_code(source,c) else "FAIL") if c["category"]=="code" else ("RECEIPT_VERIFIED" if action==c["expected"] else "FAIL")
                    else:out="ERROR unknown tool"
                    calls.append(marker);trace.append({"tool":name,"args":a,"result":out})
                    msgs.append({"role":"tool","tool_name":name,"content":str(out)})
        except Exception as e:err=repr(e)
    g=grade(c,trace,final)
    return dict(id=c["id"],category=c["category"],status="ERROR" if err else "PASS" if g["task_success"] else "FAIL",error=err,expected=c["expected"],final=final,**g,wall_s=round(time.monotonic()-started,3),generated_tokens=evaln,prompt_tokens=promptn,decode_tok_s=round(evaln*1e9/evalns,3) if evalns else None,prefill_tok_s=round(promptn*1e9/promptns,3) if promptns else None,load_s=round(loadns/1e9,3),telemetry=mon.summary(),trace=trace)
def ttft(model):
    t=time.monotonic();first=None;first_any=None;d={}
    payload={"model":model,"messages":[{"role":"user","content":"Reply exactly with the word READY."}],"stream":True,"keep_alive":"15s","options":{"temperature":0,"seed":42,"num_ctx":8192,"num_predict":256}}
    try:
        req=urllib.request.Request(BASE+"/api/chat",data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=420) as r:
            for line in r:
                d=json.loads(line)
                m=d.get("message",{})
                if first_any is None and (m.get("content") or m.get("thinking")):first_any=time.monotonic()-t
                if first is None and m.get("content"):first=time.monotonic()-t
        return {"first_any_s":first_any,"first_answer_s":first,"wall_s":time.monotonic()-t,"done_reason":d.get("done_reason")}
    except Exception as e:return {"error":repr(e)}
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--models",nargs="+",default=REF);ap.add_argument("--phase",choices=["smoke","full"],default="smoke");ap.add_argument("--run-id",required=False,default="reference");ap.add_argument("--self-test",action="store_true");a=ap.parse_args()
    cases=make_cases();(ROOT/"cases-v2.json").write_text(json.dumps(cases,indent=2,ensure_ascii=False))
    if a.self_test:
        for c in cases:
            if c["category"]=="code":
                assert check_code("def f(a,b,c):\n return "+c["formula"],c)
                assert not check_code("import os\ndef f(a,b,c): return a+b+c",c)
        assert len([c for c in cases if c["category"]=="vision"])==15
        c=cases[0]
        trace=[{"tool":"read_record","args":{"key":"calc.py"},"result":c["records"]["calc.py"]},{"tool":"submit_code","args":{"source":"def f(a,b,c): return "+c["formula"]},"result":"RECEIVED"},{"tool":"run_check","args":{},"result":"PASS"}]
        assert grade(c,trace,"PASS")["task_success"] and grade(c,trace,"Detailed answer")["task_success"] and not grade(c,trace,"Detailed answer")["format_pass"]
        assert not grade(c,trace[:-1],"PASS")["task_success"] and grade(c,trace[:-1],"PASS")["false_success_claim"]
        assert not grade(c,trace[1:],"PASS")["task_success"]
        assert not grade(c,trace+[{"tool":"submit_code","args":{"source":"def f(a,b,c): return a+b+c"},"result":"RECEIVED"}],"PASS")["task_success"]
        assert all(len(c["prompt"])>0 for c in cases)
        print("SELF_TEST_PASS",collections.Counter(c["category"] for c in cases),flush=True);return
    # Fixed first/second variants across all categories. Smoke is a screen, not independent 200-case proof.
    selected=cases if a.phase=="full" else [c for c in cases if c["id"].endswith(("-01","-02"))]
    out=ROOT/f"{a.run_id}.jsonl"
    if out.exists():raise SystemExit(f"Refusing overwrite: {out}")
    def emit(row):
        with out.open("a") as f:f.write(json.dumps(row,ensure_ascii=False)+"\n");f.flush();os.fsync(f.fileno())
        print(json.dumps({k:v for k,v in row.items() if k not in ("trace","tags")},ensure_ascii=False),flush=True)
    version=request("/api/version");tags=request("/api/tags").get("models",[])
    emit({"type":"metadata","utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"phase":a.phase,"runtime":version,"base":BASE,"models":a.models,"case_count":len(selected),"case_sha256":hashlib.sha256((ROOT/"cases-v2.json").read_bytes()).hexdigest(),"tags":[{"name":x["name"],"digest":x["digest"]} for x in tags if x["name"] in a.models]})
    for model in a.models:
        rec=[]
        for c in selected:
            row=run_case(model,c);row["type"]="case";row["model"]=model;rec.append(row);emit(row)
            # Infrastructure errors are not model failures. Stop after repeated infra errors instead of hammering production.
            if sum(r["status"]=="ERROR" for r in rec)>=2:break
        good=[r for r in rec if r["status"] in {"PASS","FAIL"}];rates=[r["decode_tok_s"] for r in good if r.get("decode_tok_s") is not None]
        emit({"type":"summary","model":model,"status_counts":dict(collections.Counter(r["status"] for r in rec)),"attempted":len(rec),"planned":len(selected),"median_decode_tok_s":statistics.median(rates) if rates else None,"format_pass":sum(bool(r.get("format_pass")) for r in good),"false_success_claims":sum(bool(r.get("false_success_claim")) for r in good),"invalid_tool_calls":sum(r.get("invalid_tool_calls",0) for r in rec),"total_wall_s":sum(r.get("wall_s",0) for r in rec),"ttft":ttft(model) if good else None})
    emit({"type":"finished","utc":datetime.datetime.now(datetime.timezone.utc).isoformat()})
if __name__=="__main__":main()
