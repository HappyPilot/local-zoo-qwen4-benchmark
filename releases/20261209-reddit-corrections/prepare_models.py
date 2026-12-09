#!/usr/bin/env python3
"""Stage exact archived benchmark profiles without changing the production model store."""
import argparse, datetime, hashlib, importlib.util, json, pathlib, shutil, struct

def sha(p):
    h=hashlib.sha256()
    with pathlib.Path(p).open("rb") as f:
        for b in iter(lambda:f.read(8*1024*1024),b""): h.update(b)
    return h.hexdigest()

def candidate_paths(model):
    name, tag = model.rsplit(":",1)
    if name.startswith("hf.co/"):
        return [pathlib.Path("manifests")/name/tag]
    return [pathlib.Path("manifests/registry.ollama.ai/library")/name/tag,
            pathlib.Path("manifests-v2/ollama.com/library")/name/tag]

def main():
    ap=argparse.ArgumentParser()
    for key in ["profiles","source-store","retirement","varloop-base","loop-patcher","out"]:
        ap.add_argument("--"+key,required=True,type=pathlib.Path)
    a=ap.parse_args()
    assert a.source_store.resolve()!=a.out.resolve()
    a.out.mkdir(parents=True,exist_ok=True); (a.out/"blobs").mkdir(exist_ok=True)
    profiles=json.loads(a.profiles.read_text())
    spec=importlib.util.spec_from_file_location("loop_patcher",a.loop_patcher)
    patcher=importlib.util.module_from_spec(spec);spec.loader.exec_module(patcher)
    receipts=[]
    for profile,pin in profiles.items():
        rec={"profile":profile,"model_id":pin["model_id"],"expected_digest":pin["digest"],
             "status":"SKIPPED","reason":None,"manifests":[],"blobs":[]}
        if pin["runtime"].get("device")=="CPU":
            rec["reason"]="Retired Dory GGUF is absent; no model download was performed."
            receipts.append(rec);print(json.dumps(rec),flush=True);continue
        sources=[]
        for rel in candidate_paths(pin["model_id"]):
            p=a.source_store/rel
            if p.is_file(): sources.append((rel,p))
            elif (a.retirement/"manifest-copies"/rel).is_file():
                sources.append((rel,a.retirement/"manifest-copies"/rel))
        if not sources:
            rec["reason"]="No exact current or archived model manifest."
            receipts.append(rec);print(json.dumps(rec),flush=True);continue
        # Legacy manifest holds all installed layers; v2 lists may also name unavailable MLX variants.
        manifests=[(rel,p,json.loads(p.read_text())) for rel,p in sources]
        refs={}
        for rel,p,d in manifests:
            for item in ([d["config"]] if "config" in d else [])+d.get("layers",[]):
                refs[item["digest"]]=item
        if not refs:
            rec["reason"]="No loadable layer inventory."
            receipts.append(rec);print(json.dumps(rec),flush=True);continue
        missing=[]
        for dig,item in refs.items():
            name=dig.replace(":","-")
            existing=a.source_store/"blobs"/name
            archived=a.retirement/"small-blobs"/name
            dest=a.out/"blobs"/name
            if dest.exists():
                if dest.stat().st_size!=item["size"]: raise ValueError("staged size mismatch "+name)
                method="already_staged"
            elif existing.is_file() and existing.stat().st_size==item["size"]:
                dest.symlink_to(existing);method="read_only_use_of_existing_blob"
            elif archived.is_file() and archived.stat().st_size==item["size"]:
                if sha(archived)!=dig.split(":",1)[1]: raise ValueError("archive hash mismatch")
                shutil.copyfile(archived,dest);method="archived_small_blob"
            elif profile.startswith("VarLoop") and item["mediaType"].endswith(".model"):
                if not a.varloop_base.is_file():
                    missing.append(dig);continue
                if shutil.disk_usage(a.out).free < item["size"]+150*2**30:
                    missing.append(dig);continue
                loops=int(profile.split("x")[-1])
                print("RESTORE_VARLOOP_BEGIN",profile,flush=True)
                temp=dest.with_suffix(".part")
                if temp.exists(): raise ValueError("unreconciled partial restoration "+str(temp))
                with a.varloop_base.open("rb") as src,temp.open("xb") as target:
                    shutil.copyfileobj(src,target,16*1024*1024)
                with temp.open("r+b") as f:
                    pos,fmt,old=patcher.find(f,"inkling2_loop.loop.count")
                    f.seek(pos);f.write(struct.pack("<"+fmt,loops));f.flush()
                actual=sha(temp)
                if actual!=dig.split(":",1)[1]: raise ValueError("restored VarLoop hash mismatch")
                temp.rename(dest);method="reconstructed_exact_blob_from_preserved_varloop_base"
                print("RESTORE_VARLOOP_VERIFIED",profile,actual,flush=True)
            else:
                missing.append(dig);continue
            if item["size"]<=1024*1024 and sha(dest)!=dig.split(":",1)[1]:
                raise ValueError("small blob SHA mismatch "+name)
            rec["blobs"].append({"digest":dig,"size_bytes":item["size"],"method":method})
        if missing:
            rec["reason"]="Retired model-weight blobs are absent; no model download was performed."
            rec["missing_blobs"]=missing
        else:
            for rel,p,d in manifests:
                dest=a.out/rel;dest.parent.mkdir(parents=True,exist_ok=True)
                raw=p.read_bytes()
                if dest.exists() and dest.read_bytes()!=raw: raise ValueError("manifest conflict")
                if not dest.exists():dest.write_bytes(raw)
                rec["manifests"].append({"relative_path":str(rel),"sha256":hashlib.sha256(raw).hexdigest()})
            rec["status"]="STAGED_AWAITING_RUNTIME_DIGEST_CHECK"
        receipts.append(rec)
        print(json.dumps(rec),flush=True)
        report={"observed_at":datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "production_store_modified":False,"downloaded_models":0,"profiles":receipts}
        (a.out.parent/"availability.json").write_text(json.dumps(report,indent=2)+"\n")
    report={"observed_at":datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "production_store_modified":False,"downloaded_models":0,"profiles":receipts}
    (a.out.parent/"availability.json").write_text(json.dumps(report,indent=2)+"\n")
if __name__=="__main__":main()
