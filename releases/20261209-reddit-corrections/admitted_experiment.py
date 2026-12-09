#!/usr/bin/env python3
"""Run a bounded experiment on an owned isolated Ollama server under GPU admission.

Linux only; stdlib. This never edits/restarts production services. The existing
process-bound admission API can preempt this controller; all owned children are
reaped before it exits, so the production gate cannot release a live GPU worker.
Usage: python3 admitted_experiment.py --root /D/... --tasks tasks.json --run-id NAME
"""
import argparse, ctypes, datetime, fcntl, json, os, pathlib, secrets, signal
import socket, subprocess, sys, time, urllib.error, urllib.request

ENVIRONMENT = {
 "OLLAMA_FLASH_ATTENTION":"1","OLLAMA_KV_CACHE_TYPE":"q8_0",
 "OLLAMA_LLM_LIBRARY":"cuda_v13","OLLAMA_KEEP_ALIVE":"15s",
 "OLLAMA_MAX_LOADED_MODELS":"1","OLLAMA_NUM_PARALLEL":"1",
 "OLLAMA_GPU_OVERHEAD":"8589934592",
}
class Aborted(Exception): pass

def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def request(base, path, payload=None, token=None, timeout=5):
    headers={"Content-Type":"application/json"}
    if token: headers["X-Training-Owner"]=token
    req=urllib.request.Request(base+path,data=None if payload is None else json.dumps(payload).encode(),headers=headers)
    with urllib.request.urlopen(req,timeout=timeout) as r:
        body=r.read()
        return json.loads(body) if body else None

def proc_table():
    out={}
    for p in pathlib.Path("/proc").iterdir():
        if not p.name.isdigit(): continue
        try:
            if p.stat().st_uid!=os.getuid(): continue
            raw=(p/"stat").read_text(); fields=raw[raw.rfind(")")+2:].split()
            out[int(p.name)]={"state":fields[0],"ppid":int(fields[1]),"pgrp":int(fields[2]),"start":fields[19]}
        except (OSError,ValueError,IndexError): continue
    return out

def descendants(root, table):
    owned=set()
    while True:
        more={pid for pid,item in table.items() if item["ppid"] in owned|{root}}-owned
        if not more:return owned
        owned |= more

def terminate_owned(children, log):
    """Only signal our launched sessions/descendants; reap before lease PID exits."""
    table=proc_table(); owned=descendants(os.getpid(),table)
    known_groups={p.pid for p in children}
    groups={table[pid]["pgrp"] for pid in owned if table[pid]["pgrp"] in known_groups}
    log("cleanup_started",owned_pids=sorted(owned),owned_groups=sorted(groups))
    for group in groups:
        try: os.killpg(group,signal.SIGTERM)
        except ProcessLookupError: pass
    for pid in owned:
        try: os.kill(pid,signal.SIGTERM)
        except ProcessLookupError: pass
    deadline=time.monotonic()+8
    while time.monotonic()<deadline:
        for p in children:p.poll()
        table=proc_table()
        live={pid for pid in descendants(os.getpid(),table) if table[pid]["state"]!="Z"}
        if not live:break
        time.sleep(.2)
    table=proc_table()
    for pid in descendants(os.getpid(),table):
        try:os.kill(pid,signal.SIGKILL)
        except ProcessLookupError:pass
    for p in children:
        try:p.wait(timeout=5)
        except subprocess.TimeoutExpired:raise RuntimeError("Owned child did not terminate; controller remains fail-closed")
    while True:
        try:
            pid,_=os.waitpid(-1,os.WNOHANG)
            if pid==0:
                time.sleep(.1)
                continue
        except ChildProcessError:break
    remaining=descendants(os.getpid(),proc_table())
    if remaining:raise RuntimeError("Owned descendants remain; cannot release reservation")
    log("cleanup_finished",remaining_owned_pids=[])

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=pathlib.Path,required=True)
    p.add_argument("--tasks",type=pathlib.Path,required=True)
    p.add_argument("--run-id",required=True)
    p.add_argument("--gate",default="http://127.0.0.1:11434")
    p.add_argument("--port",type=int,default=11475)
    p.add_argument("--ollama",default="/D/ollama-0.40.21/bin/ollama")
    a=p.parse_args()
    if not a.run_id or any(x not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for x in a.run_id):
        raise SystemExit("Invalid run-id")
    tasks=json.loads(a.tasks.read_text())
    if not isinstance(tasks,list) or not tasks:raise SystemExit("Empty task list")
    for t in tasks:
        if not isinstance(t.get("argv"),list) or not all(isinstance(v,str) for v in t["argv"]):raise SystemExit("Task argv must be a string list")
    out=a.root/"execution"/a.run_id
    out.mkdir(parents=True,exist_ok=False)
    journal=out/"execution.jsonl"
    def log(event,**fields):
        row={"utc":now(),"event":event,**fields}
        with journal.open("a") as f:f.write(json.dumps(row)+"\n");f.flush();os.fsync(f.fileno())
        print(json.dumps(row),flush=True)
    lock=(a.root.parent/"p0-p2-20261206"/"gpu-eval.lock").open("a")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    # Become subreaper so orphaned Ollama runner descendants remain ours to reap.
    if ctypes.CDLL(None).prctl(36,1,0,0,0)!=0:raise RuntimeError("Cannot enable child subreaper")
    aborted=[None]
    for sig in (signal.SIGTERM,signal.SIGINT):
        signal.signal(sig,lambda signum,frame:aborted.__setitem__(0,"signal:"+str(signum)))
    token=secrets.token_hex(32)
    base="http://127.0.0.1:"+str(a.port)
    children=[];claimed=False;last_heartbeat=0;server=None;exit_code=1
    def heartbeat():
        nonlocal last_heartbeat
        if aborted[0]:raise Aborted(aborted[0])
        if time.monotonic()-last_heartbeat>=4:
            try:
                r=request(a.gate,"/localzoo/training/heartbeat",{},token)
                if not r or not r.get("ok"):raise RuntimeError("Heartbeat not acknowledged")
            except Exception as e:
                log("admission_yield_or_error",kind=type(e).__name__,detail=str(e))
                raise Aborted("Admission preemption or heartbeat unavailable") from e
            last_heartbeat=time.monotonic()
        if server is not None and server.poll() is not None:
            raise Aborted("Owned Ollama server exited")
    try:
        log("preflight",controller_pid=os.getpid(),gate_health=request(a.gate,"/localzoo/healthz"),
            production_ps=request(a.gate,"/api/ps"),tasks=tasks)
        with socket.socket() as s:s.bind(("127.0.0.1",a.port))
        claim=request(a.gate,"/localzoo/training/claim",{"pid":os.getpid()},token)
        if not claim or not claim.get("ok"):raise Aborted("Admission claim not acknowledged")
        claimed=True;last_heartbeat=time.monotonic()
        log("admitted",coordination_version=claim.get("coordination_version"))
        env=os.environ.copy();env.update(ENVIRONMENT)
        env.update(OLLAMA_HOST="127.0.0.1:"+str(a.port),OLLAMA_MODELS=str(a.root/"models"))
        log("environment",ollama_binary=a.ollama,ollama_environment={k:env[k] for k in sorted(set(ENVIRONMENT)|{"OLLAMA_HOST","OLLAMA_MODELS"})},
            gpu=subprocess.run(["nvidia-smi","--query-gpu=name,driver_version,memory.total,memory.used,utilization.gpu,temperature.gpu,power.draw","--format=csv,noheader"],capture_output=True,text=True,timeout=5).stdout.strip(),
            cpu_platform=subprocess.run(["uname","-srvm"],capture_output=True,text=True,timeout=5).stdout.strip(),
            os_page_cache="uncontrolled; not dropped",shared_gpu_background_services="left running")
        with (out/"ollama-server.log").open("w") as server_log:
            server=subprocess.Popen([a.ollama,"serve"],env=env,stdout=server_log,stderr=subprocess.STDOUT,start_new_session=True)
            children.append(server)
            deadline=time.monotonic()+60
            while True:
                heartbeat()
                try:
                    version=request(base,"/api/version",timeout=1)
                    break
                except (OSError,ValueError):
                    if time.monotonic()>deadline:raise Aborted("Owned server did not become ready within readiness budget")
                    time.sleep(.25)
            log("server_ready",server_pid=server.pid,version=version,base=base)
            for task in tasks:
                heartbeat()
                log("task_started",name=task["name"],argv=task["argv"])
                with (out/(task["name"]+".log")).open("w") as task_log:
                    worker=subprocess.Popen(task["argv"],stdout=task_log,stderr=subprocess.STDOUT,start_new_session=True)
                    children.append(worker)
                    while worker.poll() is None:
                        heartbeat();time.sleep(.25)
                    heartbeat()
                    ps=request(base,"/api/ps")
                    heartbeat()
                    gpu=subprocess.run(["nvidia-smi","--query-gpu=memory.used,utilization.gpu,temperature.gpu,power.draw","--format=csv,noheader"],capture_output=True,text=True,timeout=5).stdout.strip()
                    heartbeat()
                    log("task_finished",name=task["name"],returncode=worker.returncode,isolated_ps=ps,gpu=gpu)
                    # Task artifacts distinguish model FAILs, infrastructure errors and SKIP.
                    if worker.returncode!=0:log("task_nonzero",name=task["name"],returncode=worker.returncode)
            exit_code=0
            log("tasks_finished",status="COMMANDS_FINISHED",note="Inspect each raw task artifact; exit code alone is not an experiment PASS")
    except Exception as e:
        log("experiment_aborted",kind=type(e).__name__,detail=str(e),claimed=claimed)
    finally:
        # Keep the controller PID alive until all owned runner processes are gone.
        while True:
            try:
                terminate_owned(children,log)
                break
            except Exception as e:
                log("cleanup_error",detail=str(e))
                exit_code=1
                # Retry kills and reaping, including children that became zombies.
                time.sleep(1)
        log("controller_exiting",returncode=exit_code,claimed=claimed,
            release="Existing gate automatically reaps the process-bound lease after this PID exits")
    return exit_code
if __name__=="__main__":sys.exit(main())
