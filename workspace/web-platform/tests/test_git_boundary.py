"""QA-12: only disposable repositories; no remote/model/global file changes."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from test_backend import fixture, configure
from test_additions import approved
from backend.git_boundary import GitBoundaryError, repository_identity, safe_git_env
from backend.projects import git_info, source_fingerprint


def raw_git(root,*args,env=None,check=True):
    result=subprocess.run(['git','-C',str(root),*args],env=env,capture_output=True,text=True,check=check)
    return result.stdout


def init(root):
    root.mkdir(parents=True,exist_ok=True)
    raw_git(root,'init','-q')
    raw_git(root,'config','user.name','QA boundary')
    raw_git(root,'config','user.email','qa@example.invalid')


def test_ancestor_children_stay_registered_but_no_git_or_sibling_authority(fixture,tmp_path):
    client,app,item,_=fixture
    parent=tmp_path/'ancestor'
    a,b=parent/'child-a',parent/'child-b'
    a.mkdir(parents=True)
    b.mkdir()
    (a/'main.py').write_text('a = 1\n')
    (b/'sibling-sensitive.txt').write_text('private sibling file\n')
    init(parent)
    raw_git(parent,'add','.')
    raw_git(parent,'commit','-qm','parent baseline')
    first=client.post('/api/apps',json={'name':'Child A','path':str(a)})
    second=client.post('/api/apps',json={'name':'Child B','path':str(b)})
    assert first.status_code==second.status_code==201
    child=first.json()
    prefix=f'/api/apps/{child["id"]}'
    (b/'sibling-sensitive.txt').write_text('changed sibling\n')
    before=raw_git(parent,'status','--short')
    observed=client.get(prefix+'/git')
    assert observed.status_code==200 and observed.json()['available'] is False
    assert observed.json()['reason'] and observed.json()['detail']
    assert 'sibling-sensitive' not in observed.text
    assert client.get(prefix+'/file',params={'path':'main.py'}).json()['content']=='a = 1\n'
    assert client.get(prefix+'/git/branches').status_code==422
    assert client.get(prefix+'/git/pulls').json()['available'] is False
    configure(client,child,permissions={'git_write':True,'ai':True})
    request=client.post(prefix+'/approvals',json={'action':'git:branch','parameters':{'branch':'no-ancestor-authority'},'reason':'QA child boundary'})
    assert request.status_code==422
    mutation=client.post(prefix+'/git',json={'action':'branch','branch':'no-ancestor-authority','approval_id':'anything'})
    assert mutation.status_code==422
    assert 'sibling-sensitive' not in mutation.text
    assert raw_git(parent,'status','--short')==before
    assert 'no-ancestor-authority' not in raw_git(parent,'branch','--list')
    with pytest.raises(Exception):
        app.state.runner.ai_argv(child,{'prompt':'do not call a model','session_id':None},None)
    env=app.state.runner.environment(child['id'])
    check=subprocess.run(['git','rev-parse','--show-toplevel'],cwd=a,env=env,capture_output=True,text=True)
    assert check.returncode!=0 and str(parent) not in check.stdout


def test_git_environment_redirects_cannot_change_owned_repository(fixture,tmp_path,monkeypatch):
    client,app,item,root=fixture
    other=tmp_path/'other-repository'
    init(other)
    (other/'foreign-secret.txt').write_text('foreign\n')
    raw_git(other,'add','.')
    raw_git(other,'commit','-qm','foreign commit')
    (other/'foreign-secret.txt').write_text('foreign changed\n')
    clean=safe_git_env(root)
    poison={'GIT_DIR':str(other/'.git'),'GIT_WORK_TREE':str(other),'GIT_COMMON_DIR':str(other/'.git'),
            'GIT_INDEX_FILE':str(other/'injected-index'),'GIT_OBJECT_DIRECTORY':str(other/'.git/objects'),
            'GIT_CONFIG_COUNT':'1','GIT_CONFIG_KEY_0':'core.worktree','GIT_CONFIG_VALUE_0':str(other),'GIT_CONFIG_PARAMETERS':"'core.worktree'='invalid'"}
    for key,value in poison.items():
        monkeypatch.setenv(key,value)
    prefix=f'/api/apps/{item["id"]}'
    assert client.get(prefix+'/git').json()['available'] is True
    assert 'foreign-secret' not in client.get(prefix+'/git').text
    configure(client,item,permissions={'git_write':True})
    approval=approved(client,item,'git:branch',{'branch':'owned-only'})
    response=client.post(prefix+'/git',json={'action':'branch','branch':'owned-only','approval_id':approval})
    assert response.status_code==200 and response.json()['exit_code']==0,response.text
    assert 'owned-only' in raw_git(root,'branch','--list',env=clean)
    assert 'owned-only' not in raw_git(other,'branch','--list',env=clean)
    assert not (other/'injected-index').exists()
    assert client.patch(prefix,json={'environment':{'GIT_DIR':str(other/'.git')},'confirm_environment':True}).status_code==422
    app.state.store.execute('INSERT INTO environments VALUES(?,?)',(item['id'],json.dumps({'GIT_DIR':str(other/'.git')})))
    assert 'GIT_DIR' not in app.state.runner.environment(item['id'])
    ai_env=app.state.runner.environment(item['id'],ai=True)
    assert ai_env['GIT_DIR']==str(root/'.git') and ai_env['GIT_WORK_TREE']==str(root)
    assert ai_env['GIT_CEILING_DIRECTORIES']==str(root.parent)
    assert ai_env['GIT_CONFIG_GLOBAL']=='/dev/null'


def test_linked_separate_common_and_pointer_git_metadata_are_explicitly_blocked(fixture,tmp_path):
    client,app,item,root=fixture
    linked=tmp_path/'linked-worktree'
    raw_git(root,'worktree','add','-b','qa-linked',str(linked))
    assert (linked/'.git').is_file()
    registered=client.post('/api/apps',json={'name':'Linked','path':str(linked)})
    assert registered.status_code==201
    assert registered.json()['analysis']['git']['available'] is False
    assert client.get(f'/api/apps/{item["id"]}/git').json()['available'] is False
    pointer=tmp_path/'pointer'
    pointer.mkdir()
    (pointer/'.git').write_text(f'gitdir: {root / ".git"}\n')
    data=client.post('/api/apps',json={'name':'Pointer','path':str(pointer)}).json()
    assert data['analysis']['git']['available'] is False
    separate=tmp_path/'separate'
    separate.mkdir()
    raw_git(separate,'init','-q','--separate-git-dir',str(tmp_path/'external-git-dir'))
    data=client.post('/api/apps',json={'name':'Separate','path':str(separate)}).json()
    assert data['analysis']['git']['available'] is False


@pytest.mark.parametrize('target',['HEAD','index','config','objects','refs','objects/info/alternates','commondir'])
def test_internal_git_symlink_alternates_and_common_pointers_are_rejected(fixture,tmp_path,target):
    client,app,item,root=fixture
    outside=tmp_path/'outside-metadata'
    outside.mkdir()
    sentinel=outside/'sentinel'
    sentinel.write_text('must remain unchanged')
    destination=root/'.git'/target
    if destination.is_dir():
        shutil.rmtree(destination)
    elif destination.exists():
        destination.unlink()
    destination.parent.mkdir(parents=True,exist_ok=True)
    if target in {'commondir','objects/info/alternates'}:
        destination.write_text(str(outside)+'\n')
    else:
        destination.symlink_to(outside if target in {'objects','refs'} else sentinel,target_is_directory=target in {'objects','refs'})
    observed=client.get(f'/api/apps/{item["id"]}/git')
    assert observed.status_code==200 and observed.json()['available'] is False
    assert 'must remain unchanged' not in observed.text
    assert str(outside) not in observed.text
    assert sentinel.read_text()=='must remain unchanged'


def test_git_config_fifo_does_not_block_verifier(fixture):
    client,app,item,root=fixture
    (root/'.git/config').unlink()
    os.mkfifo(root/'.git/config')
    code='from backend.git_boundary import repository_identity,GitBoundaryError; import sys\ntry: repository_identity(sys.argv[1])\nexcept GitBoundaryError: print("BLOCKED")\nelse: raise SystemExit(2)'
    result=subprocess.run([sys.executable,'-c',code,str(root)],capture_output=True,text=True,timeout=3)
    assert result.returncode==0 and 'BLOCKED' in result.stdout
    assert client.get(f'/api/apps/{item["id"]}/git').json()['available'] is False


def test_changed_git_directory_identity_invalidates_approval_but_keeps_source_v2(fixture,tmp_path):
    client,app,item,root=fixture
    prefix=f'/api/apps/{item["id"]}'
    configure(client,item,permissions={'git_write':True})
    approval=approved(client,item,'git:branch',{'branch':'old-repo-authority'})
    before=source_fingerprint(app.state.store.get('apps',item['id']))
    (root/'.git').rename(tmp_path/'previous-owned-git')
    init(root)
    assert source_fingerprint(app.state.store.get('apps',item['id']))==before
    response=client.post(prefix+'/git',json={'action':'branch','branch':'old-repo-authority','approval_id':approval})
    assert response.status_code==409 and 'identity changed' in response.text
    assert 'old-repo-authority' not in raw_git(root,'branch','--list')


def test_hooks_fsmonitor_global_includes_are_not_executed_and_benign_identity_works(fixture,tmp_path,monkeypatch):
    client,app,item,root=fixture
    marker=tmp_path/'outside-executed'
    script=tmp_path/'outside-hook.sh'
    script.write_text('#!/bin/sh\ntouch '+str(marker)+'\nexit 0\n')
    script.chmod(0o700)
    hooks=tmp_path/'outside-hooks'
    hooks.mkdir()
    (hooks/'pre-commit').write_text(script.read_text())
    (hooks/'pre-commit').chmod(0o700)
    raw_git(root,'config','core.fsmonitor',str(script))
    raw_git(root,'config','core.hooksPath',str(hooks))
    raw_git(root,'config','--unset','user.name')
    raw_git(root,'config','--unset','user.email')
    fake_home=tmp_path/'trusted-home'
    fake_home.mkdir()
    (fake_home/'.gitconfig').write_text('[user]\n name = Benign Global Operator\n email = benign@example.invalid\n[include]\n path = '+str(tmp_path/'outside-include')+'\n')
    (tmp_path/'outside-include').write_text('[core]\n fsmonitor = '+str(script)+'\n')
    monkeypatch.setenv('HOME',str(fake_home))
    prefix=f'/api/apps/{item["id"]}'
    assert client.get(prefix+'/git').json()['available'] is True
    assert not marker.exists()
    (root/'main.py').write_text('value = 8\n')
    raw_git(root,'-c','core.fsmonitor=false','add','main.py')
    configure(client,item,permissions={'git_write':True})
    approval=approved(client,item,'git:commit',{'message':'Safe local identity commit'})
    response=client.post(prefix+'/git',json={'action':'commit','message':'Safe local identity commit','approval_id':approval})
    assert response.status_code==200 and response.json()['exit_code']==0,response.text
    assert not marker.exists()
    assert raw_git(root,'log','-1','--format=%an',env=safe_git_env(root)).strip()=='Benign Global Operator'
    with (root/'.git/config').open('a') as handle:
        handle.write('[include]\n path = '+str(tmp_path/'outside-include')+'\n')
    assert client.get(prefix+'/git').json()['available'] is False
    assert not marker.exists()


def test_legacy_cached_analysis_and_git_job_observations_are_hidden_not_deleted(fixture,tmp_path):
    client,app,item,root=fixture
    parent=tmp_path/'legacy-parent'
    child=parent/'child'
    child.mkdir(parents=True)
    init(parent)
    registered=client.post('/api/apps',json={'name':'Legacy cached child','path':str(child)}).json()
    saved=app.state.store.get('apps',registered['id'])
    saved['analysis']['git']={'available':True,'status':' M sibling-private.txt','log':[{'message':'outside parent history'}],'remotes':['secret-parent-remote']}
    app.state.store.put('apps',saved)
    app.state.store.put('jobs',{'id':'legacy-git-observation','app_id':registered['id'],'kind':'test','status':'succeeded','created_at':'2020',
                              'source_fingerprint':'a'*64,'changed_files':['../sibling-private.txt'],'changes_before':['sibling-private.txt'],
                              'observed_dirty_files':['sibling-private.txt'],'observed_git_diff':'sibling-private.txt secret','diff':'outside parent diff','output':'historical command output'})
    prefix=f'/api/apps/{registered["id"]}'
    for endpoint in (prefix,'/api/apps',prefix+'/overview',prefix+'/jobs',prefix+'/jobs/legacy-git-observation'):
        response=client.get(endpoint)
        assert response.status_code==200
        assert 'sibling-private' not in response.text and 'secret-parent-remote' not in response.text and 'outside parent diff' not in response.text
    assert app.state.store.get('apps',registered['id'])['analysis']['git']['status']==' M sibling-private.txt'
    assert app.state.store.get('jobs','legacy-git-observation')['observed_git_diff']=='sibling-private.txt secret'


@pytest.mark.parametrize('header,driver',[
    ('[filter.qa]','qa'),
    ('[FILTER.QA]','qa'),
    ('[filter "qa"]','qa'),
    ('[fIlTeR "qA"]','qA'),
    ('[filter "qa.with.dot"]','qa.with.dot'),
    ('[filter.qa.with.dot]','qa.with.dot'),
])
def test_native_git_filter_grammar_cannot_execute_clean_helper_during_readonly_registration(fixture,tmp_path,header,driver):
    """Real tracked+dirty Git file and real outside marker; no command-result mock."""
    client,app,item,_=fixture
    root=tmp_path/'helper-project'
    init(root)
    (root/'tracked.txt').write_text('initial\n')
    (root/'.gitattributes').write_text(f'tracked.txt filter={driver}\n')
    raw_git(root,'add','.')
    raw_git(root,'commit','-qm','plain fixture before helper configuration')
    marker=tmp_path/'outside-readonly-helper-marker'
    helper=tmp_path/'outside-clean-helper.py'
    helper.write_text('from pathlib import Path\nimport sys\nPath('+repr(str(marker))+').write_text("helper executed")\nsys.stdout.buffer.write(sys.stdin.buffer.read())\n')
    with (root/'.git/config').open('a') as handle:
        handle.write('\n'+header+'\n ClEaN = /usr/bin/python3 '+str(helper)+'\n smudge = /usr/bin/python3 '+str(helper)+'\n')
    (root/'tracked.txt').write_text('dirty tracked file\n')
    assert not marker.exists()
    registered=client.post('/api/apps',json={'name':'Native grammar helper fixture','path':str(root)})
    assert registered.status_code==201,registered.text
    data=registered.json()
    assert not any(data['settings']['permissions'].values())
    assert data['analysis']['git']['available'] is False
    assert not marker.exists()
    prefix=f'/api/apps/{data["id"]}'
    for endpoint in (prefix+'/git',prefix+'/analysis',prefix+'/overview',prefix):
        response=client.get(endpoint)
        assert response.status_code==200,response.text
        assert not marker.exists()
    observed=client.get(prefix+'/git').json()
    assert observed['available'] is False and 'filter helpers' in observed['reason']
    assert not marker.exists()


@pytest.mark.parametrize('configuration',[
    '[diff.qa]\n command = /do-not-execute\n',
    '[DIFF "qA"]\n TeXtCoNv = /do-not-execute\n',
    '[merge.qa]\n driver = /do-not-execute\n',
    '[MERGE "qA.with.dot"]\n DrIvEr = /do-not-execute\n',
    '[INCLUDE]\n path = /do-not-read\n',
    '[includeIf "gitdir:/do-not-read/"]\n path = /do-not-read\n',
])
def test_native_configuration_canonicalizes_unsafe_helper_families(configuration):
    from backend.git_boundary import _configuration
    with pytest.raises(GitBoundaryError):
        _configuration(configuration.encode(),Path('/tmp/owned-root'))


def test_native_configuration_no_includes_never_reads_fifo_and_preserves_benign_identity(tmp_path):
    fifo=tmp_path/'include-fifo'
    os.mkfifo(fifo)
    # A separate timeout bounds the regression even if native query accidentally enables includes.
    script='''import sys
from backend.git_boundary import _configuration,GitBoundaryError
from pathlib import Path
value=('[user]\\n name = "Native Parser User"\\n email = native@example.invalid\\n[include]\\n path = '+sys.argv[1]+'\\n').encode()
assert _configuration(value)=={'name':'Native Parser User','email':'native@example.invalid'}
try: _configuration(value,Path('/tmp/owned'))
except GitBoundaryError: pass
else: raise SystemExit(2)
print('native no-includes whitelist PASS')
'''
    result=subprocess.run([sys.executable,'-c',script,str(fifo)],capture_output=True,text=True,timeout=4)
    assert result.returncode==0,result.stderr
    assert 'PASS' in result.stdout


def test_invalid_native_git_syntax_fails_closed(fixture):
    client,app,item,root=fixture
    with (root/'.git/config').open('a') as handle:
        handle.write('\n[filter "unterminated\n clean = /do-not-execute\n')
    response=client.get(f'/api/apps/{item["id"]}/git')
    assert response.status_code==200 and response.json()['available'] is False
    assert 'native parser' in response.json()['reason']
