"""Executed by python3 on the target via SSH. No elevated permissions."""
import contextlib, fcntl, hashlib, hmac, http.client, json, os, secrets, shutil, socket, sqlite3, subprocess, sys, time, uuid
from pathlib import Path

base=Path.home()/'.local/share/poa-new-bbs'
unit='poa-new-bbs.service'
config=Path.home()/'.config/systemd/user'/unit
port=18761
names={'archive.db','index.html','style.css','app.js','forum.py'}
def send(**values):
    print('POA '+json.dumps(values),flush=True)
def read():
    line=sys.stdin.buffer.readline()
    if not line: raise EOFError('SSH disconnected')
    return json.loads(line)
def check(v,s):
    if not v: raise RuntimeError(s)
def digest(file):
    h=hashlib.sha256()
    with file.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''): h.update(b)
    return h.hexdigest()
def receive(path,n,h):
    temp=path.with_name('.incoming')
    with temp.open('wb') as f:
        while n:
            b=sys.stdin.buffer.read(min(n,1048576))
            if not b: raise EOFError('transfer interrupted')
            f.write(b)
            n-=len(b)
        f.flush()
        os.fsync(f.fileno())
    check(digest(temp)==h,'SHA-256 mismatch')
    temp.replace(path)
def valid(h):
    return len(h)==64 and all(c in '0123456789abcdef' for c in h)
def ctl(*args,required=True):
    p=subprocess.run(['systemctl','--user',*args],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=35)
    if required: check(p.returncode==0,p.stderr.decode(errors='replace')[:400])
    return p.returncode==0
def mint():
    ts=str(int(time.time()))
    return ts+'.'+hmac.new((base/'key').read_bytes(),ts.encode(),hashlib.sha256).hexdigest()
def ready(build):
    try:
        c=http.client.HTTPConnection('127.0.0.1',port,timeout=2)
        c.request('GET','/ready',headers={'Authorization':'Bearer '+mint()})
        result=c.getresponse()
        return result.status==200 and json.loads(result.read())=={'build':build}
    except Exception: return False
    finally: c.close()
def swap(target):
    link=base/'switch'
    link.unlink(missing_ok=True)
    link.symlink_to(target.name)
    link.replace(base/'current')
def deploy(old):
    plan=read()
    files=plan['files']
    blobs=plan['objects']
    check(set(files)==names and all(valid(k) for k in blobs),'invalid transfer plan')
    check(all(valid(h) and n>=0 for n,h in files.values()) and all(n>=0 for n in blobs.values()),'invalid file spec')
    obj=base/'objects'
    obj.mkdir(exist_ok=True)
    missing=[]
    for h,n in blobs.items():
        path=obj/h
        if not path.is_file() or path.stat().st_size!=n or digest(path)!=h: missing.append(h)
    total=sum(blobs[h] for h in missing)+sum(n for n,h in files.values())
    free=shutil.disk_usage(base).free
    check(free>total+128*1024**2,'insufficient disk space')
    send(missing=missing,bytes=total,free=free)
    for h in missing: receive(obj/h,blobs[h],h)
    release=base/('rev-'+uuid.uuid4().hex)
    release.mkdir()
    try:
        for name in sorted(files): receive(release/name,*files[name])
        with contextlib.closing(sqlite3.connect((release/'archive.db').as_uri()+'?mode=ro',uri=True)) as db:
            check(db.execute('pragma integrity_check').fetchone()==('ok',),'invalid archive')
            counts=list(db.execute("select count(distinct case when kind='p' then tid end),sum(kind='p'),sum(kind='d') from items").fetchone())
            check(counts==plan['counts'],'row count mismatch')
            check({x[0] for x in db.execute("select distinct hash from files where hash!=''")}==set(blobs),'object index mismatch')
        compile((release/'forum.py').read_bytes(),'forum.py','exec')
        if old:
            with contextlib.closing(sqlite3.connect((old/'archive.db').as_uri()+'?mode=ro',uri=True)) as db:
                hashes={x[0] for x in db.execute("select distinct hash from files where hash!=''")}
                check(hashes.issubset(set(blobs)),'refusing to lose previously imported files')
        send(verified=counts,objects=len(blobs))
        return release
    except BaseException:
        shutil.rmtree(release)
        raise
def main():
    os.umask(0o077)
    check(sys.version_info>=(3,8) and os.getuid()!=0,'use an ordinary Linux account and Python 3.8+')
    check(not base.is_symlink(),'unexpected symlink')
    marker=base/'.poa-v1'
    if not marker.is_file():
        check(not base.exists() or not any(base.iterdir()),'existing directory is unmanaged')
        base.mkdir(mode=0o700,parents=True,exist_ok=True)
        marker.touch()
    base.chmod(0o700)
    lock=(base/'install.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    link=base/'current'
    old=link.resolve() if link.is_symlink() else None
    if old: check(old.parent==base and old.name.startswith('rev-') and old.is_dir(),'invalid current release')
    else: check(not link.exists(),'unmanaged current path')
    managed=bool(shutil.which('systemctl') and ctl('show-environment',required=False))
    service="""# POA managed v1
[Unit]
Description=POA private forum
[Service]
WorkingDirectory=%h/.local/share/poa-new-bbs
ExecStart=/usr/bin/python3 -I -B %h/.local/share/poa-new-bbs/current/forum.py
Restart=on-failure
RestartSec=3
UMask=0077
NoNewPrivileges=yes
[Install]
WantedBy=default.target
"""
    if config.exists(): check(config.read_text()==service,'existing service is unmanaged')
    if managed and not config.exists():
        check(not ctl('cat',unit,required=False),'conflicting service')
    if not (base/'key').exists(): (base/'key').write_bytes(secrets.token_bytes(32))
    running=bool(old and ready(old.name))
    if not running:
        with socket.socket() as s:
            s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            s.bind(('127.0.0.1',port))
    elif not managed: raise RuntimeError('close previous SSH preview session first')
    send(hello=True,managed=managed,existing=bool(old))
    mode=read()['mode']
    check(mode in ('open','deploy','rollback'),'unknown mode')
    if mode=='deploy': new=deploy(old)
    elif mode=='rollback':
        new=(base/'previous').resolve()
        check(old and new.parent==base and new.is_dir() and new.name.startswith('rev-'),'no previous release')
    else:
        check(old,'deploy first')
        new=old
    child=None
    try:
        if managed:
            if not config.exists():
                config.parent.mkdir(parents=True,exist_ok=True)
                with config.open('x') as f: f.write(service)
                ctl('daemon-reload')
                ctl('enable',unit)
        if new!=old: swap(new)
        if managed:
            ctl('restart' if new!=old else 'start',unit)
        else:
            child=subprocess.Popen([sys.executable,'-I','-B',str(new/'forum.py')],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL)
        for _ in range(60):
            if ready(new.name): break
            time.sleep(.2)
        else: raise RuntimeError('readiness check failed')
        if old and old!=new:
            prev=base/'previous'
            prev.unlink(missing_ok=True)
            prev.symlink_to(old.name)
    except BaseException:
        if managed: ctl('stop',unit,required=False)
        if child: child.terminate()
        if old:
            swap(old)
            if managed and running: ctl('start',unit,required=False)
        else:
            link.unlink(missing_ok=True)
            if managed: ctl('disable',unit,required=False)
        raise
    try:
        fcntl.flock(lock,fcntl.LOCK_UN)
        send(ready=True,build=new.name,token=mint())
        sys.stdin.buffer.readline()
    finally:
        if child: child.terminate(); child.wait()
try: main()
except Exception as e:
    send(error=str(e))
    sys.exit(1)
