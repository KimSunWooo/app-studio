#!/usr/bin/env python3
import argparse, json, re, shutil, subprocess, sys
from pathlib import Path
from datetime import datetime, timezone
ROOT = Path(__file__).resolve().parents[1]
STAGES = ['research','decision','design','build','qa','release','growth']
REQ = {'decision':['market.md','business.md'],'design':['market.md','business.md'],'build':['prd.md','design.md'],'qa':['development.md'],'release':['qa.md'],'growth':['release.md','launch-evidence.md']}
APPROVAL = {'design','build','growth'}
def now(): return datetime.now(timezone.utc).isoformat()
def path(slug):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}',slug): raise SystemExit('Invalid slug: use lowercase letters, digits, hyphen')
    base=ROOT/'workspace'; p=base/slug
    if base.is_symlink() or p.is_symlink(): raise SystemExit('Symlink workspace not allowed')
    return p
def load(p):
    if not (p/'project.json').is_file(): raise SystemExit('Project not initialized')
    return json.loads((p/'project.json').read_text())
def save(p,data):
    f=p/'project.json'; tmp=p/'project.json.tmp'; tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n'); tmp.replace(f)
def main():
    parser=argparse.ArgumentParser(); sub=parser.add_subparsers(dest='cmd',required=True)
    sub.add_parser('doctor')
    for name in ('init','status','advance','rework'):
        sp=sub.add_parser(name); sp.add_argument('slug')
        if name=='advance': sp.add_argument('--to',choices=STAGES,required=True); sp.add_argument('--approved',action='store_true')
    a=parser.parse_args()
    if a.cmd=='doctor':
        import tomllib
        agents=list((ROOT/'.codex/agents').glob('*.toml')); names=set()
        for f in agents:
            obj=tomllib.loads(f.read_text()); assert all(isinstance(obj.get(k),str) and obj[k] for k in ('name','description','developer_instructions')); assert obj['name'] not in names; names.add(obj['name'])
        print(f'TOML PASS: {len(agents)} agents'); assert len(agents)==9
        for cmd in ('codex','git','node','npm'):
            loc=shutil.which(cmd); print(cmd,loc or 'NOT FOUND')
        print('Runtime agent invocation, web access, router and app build: NOT TESTED by doctor')
        return
    p=path(a.slug)
    if a.cmd=='init':
        p.mkdir(parents=True,exist_ok=False); (p/'docs').mkdir()
        save(p,{'slug':a.slug,'stage':'research','history':[{'stage':'research','time':now()}]})
        (p/'STATE.md').write_text('# 현재 상태\n- 단계: research\n- 목표: 수익형 앱 조사\n- 완료: 없음\n- 다음: 시장 조사\n- 블로커: 미확인\n',encoding='utf-8'); print(p); return
    d=load(p)
    if a.cmd=='status': print(json.dumps(d,ensure_ascii=False,indent=2)); print((p/'STATE.md').read_text()); return
    if a.cmd=='rework':
        if d['stage']!='qa': raise SystemExit('Rework only from qa')
        target='build'
    else:
        target=a.to
        if STAGES.index(target)!=STAGES.index(d['stage'])+1: raise SystemExit('Only next stage allowed')
        if target in APPROVAL and not a.approved: raise SystemExit('Explicit user approval required')
        missing=[n for n in REQ.get(target,[]) if not (p/'docs'/n).is_file() or not (p/'docs'/n).stat().st_size]
        if missing: raise SystemExit('Missing evidence files: '+', '.join(missing))
    d['stage']=target; d['history'].append({'stage':target,'time':now(),'approval_attested':getattr(a,'approved',False)}); save(p,d)
    print('Stage:',target,'— PM must update STATE.md and validate evidence quality.')
if __name__=='__main__': main()
