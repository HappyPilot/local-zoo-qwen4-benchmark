"""Public offline replay of December extension, run from this directory or any cwd."""
import collections,csv,hashlib,json,pathlib,statistics,sys
P=pathlib.Path(__file__).resolve().parent
ROOT=P
while not (ROOT/'eval_v2.py').is_file() and ROOT!=ROOT.parent:ROOT=ROOT.parent
sys.path.insert(0,str(ROOT))
import eval_v2 as e
fixture=ROOT/'cases-v2.json'
assert hashlib.sha256(fixture.read_bytes()).hexdigest()=='b3c68aadce5fae3ad4e76aa746b64db1ce24b6349f224bdadc0ecb7ff7562bef'
cases={r['id']:r for r in json.loads(fixture.read_text())}
assert list(cases.values())==e.make_cases()
records=[json.loads(l) for l in (P/'case_records.jsonl').read_text().splitlines()]
summary=json.loads((P/'summary.json').read_text())
cat=json.loads((P/'categories.json').read_text())
profiles=collections.defaultdict(dict)
for r in records:
    c=cases[r['id']];assert c['category']==r['category']
    assert r['id'] not in profiles[r['profile']]
    profiles[r['profile']][r['id']]=r
    if r['status']=='NOT_APPLICABLE':
        assert r['category']=='vision';continue
    assert r['status'] in ('PASS','FAIL') and r['expected']==c['expected']
    g=e.grade(c,r['trace'],r['final'])
    assert all(r[k]==v for k,v in g.items())
    assert r['status']==('PASS' if g['task_success'] else 'FAIL')
assert len(records)==3400 and len(profiles)==len(summary)==17 and len(cat)==136
exclude={'context-03','context-08','context-18'}
for s in summary:
    r=list(profiles[s['profile']].values());assert set(profiles[s['profile']])==set(cases)
    good=[x for x in r if x['status'] in ('PASS','FAIL')]
    t=[x for x in good if x['category']!='vision']
    m=[x for x in t if x['id'] not in exclude]
    n=collections.Counter(x['status'] for x in r)
    assert (n['PASS'],n['FAIL'],n['NOT_APPLICABLE'],len(good),len(t),len(m))==(s['passed'],s['failed'],s['na'],s['scored'],185,182)
    assert round(100*n['PASS']/len(good),3)==s['score_pct']
    assert sum(x['status']=='PASS' for x in t)==s['text_pass']
    assert sum(x['status']=='PASS' for x in m)==s['common182_pass']
    assert round(100*s['common182_pass']/182,3)==s['common182_pct']
    ext=[x for x in good if x.get('context_override')]
    assert (len(ext),sum(x['status']=='PASS' for x in ext))==(s['extended_scored'],s['extended_pass'])
    assert round(statistics.median(x['decode_tok_s'] for x in good if isinstance(x.get('decode_tok_s'),(int,float)) and x['decode_tok_s']>0),3)==s['median_decode_tok_s']
    assert abs(sum(x.get('wall_s',0) or 0 for x in good)-s['summed_scored_wall_s'])<.001
    assert sum(x.get('invalid_tool_calls',0) for x in good)==s['invalid_tool_calls']
    assert sum(bool(x.get('false_success_claim')) for x in good)==s['false_success_claims']
    assert sum(bool(x.get('format_pass')) for x in good)==s['exact_format']
    for z in [x for x in cat if x['profile']==s['profile']]:
        c=collections.Counter(x['status'] for x in r if x['category']==z['category'])
        assert (c['PASS'],c['FAIL'],c['NOT_APPLICABLE'],c['ERROR'],sum(c.values()))==(z['passed'],z['failed'],z['na'],z['error'],z['planned'])
d=json.loads((P/'sigma.json').read_text())
stops=('<|im_end|>','<|im_start|>','</s>','<extra_id_1>')
for version,expected in [('v3',{'FAIL':28,'CONTEXT_UNSUPPORTED':12}),('v4',{'PASS':11,'FAIL':17,'CONTEXT_UNSUPPORTED':12})]:
    rr=[r for r in d['instruct'] if r['version']==version]
    assert len(rr)==40 and len({r['id'] for r in rr})==40
    assert collections.Counter(r['status'] for r in rr)==expected
    for r in rr:
        if r['status']=='CONTEXT_UNSUPPORTED':assert r['input_tokens']+128>8192;continue
        assert r['status']==('PASS' if e.grade(cases[r['id']],[],r['final'])['task_success'] else 'FAIL')
        if version=='v4':
            raw=r['raw_final'];hits=[(raw.index(s),s) for s in stops if s in raw]
            if hits:
                i,s=min(hits,key=lambda h:h[0]);assert r['final']==raw[:i].strip() and r['stop_delimiter']==s
            else:assert r['final']==raw.strip() and r['stop_delimiter'] is None
            assert len(r['raw_token_ids'])==r['output_tokens']
assert len(d['base'])==3 and {r['steps'] for r in d['base']}=={8,16,32}
print('PUBLIC_REPLAY_PASS: 17 profiles, 3400 case records, 136 category rows; 80 Sigma records; 3 Base probes')
