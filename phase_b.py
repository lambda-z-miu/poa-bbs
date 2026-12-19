"""Read a consistent view of the Windows 1B catalogue. No web access."""
import sqlite3, re, hashlib, os, json, sys, zipfile, datetime, tempfile
from pathlib import Path
from collections import Counter
from contextlib import closing
DEFAULT=Path.home()/'Documents/Codex/2026-12-16/new-chat/poa-archive'
SCOPE={'attachment':7405,'inline':1059,'legacy':23,'external':478,'outbound':12}
def check(ok,msg):
    if not ok: raise ValueError(msg)
def open_ro(p):
    db=sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True,timeout=12)
    db.row_factory=sqlite3.Row
    db.execute('pragma trusted_schema=off')
    db.execute('begin')
    return db
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1024**2),b''):h.update(block)
    return h.hexdigest()
def catalog(db):
    check(db.execute('pragma quick_check').fetchone()[0]=='ok','1B 数据库损坏')
    rows=[dict(r) for r in db.execute('select * from assets order by id')]
    check(Counter(r['category'] for r in rows)==SCOPE,'1B 分类计数偏离 12 月 16 日清单，需核对')
    check(len(set(r['file_key'] for r in rows))==len(rows),'1B 键重复')
    for r in rows:
        check((r['state']=='excluded')==(r['category'] in ('outbound','external')) and r['state'] in ('excluded','pending','ok','failed'),'1B 状态异常')
        if r['state']=='ok':
            check(r['http']==200 and re.fullmatch('[0-9a-f]{64}',r['sha'] or '') and r['actual']>0 and r['expected'] in (None,r['actual']),'1B 大小或摘要错误 '+str(r['id']))
    return rows
def describe(rows):
    states=Counter(r['state'] for r in rows)
    good=[r for r in rows if r['state']=='ok']
    unique={r['sha']:r['actual'] for r in good}
    return dict(saved=len(good),pending=states['pending'],failed=states['failed'],excluded=states['excluded'],
        categories={k:dict(Counter(r['state'] for r in rows if r['category']==k)) for k in SCOPE},
        failures=dict(Counter(r['reason'] for r in rows if r['state']=='failed')),
        unique_files=len(unique),unique_bytes=sum(unique.values()),last_utc=max((r['checked'] or '' for r in rows),default=''))
def objpath(base,h):
    check(bool(re.fullmatch('[0-9a-f]{64}',h)),'非法摘要')
    p=base/'objects'/h[:2]/h[2:4]/h
    check(not p.is_symlink() and p.is_file() and base.resolve() in p.resolve().parents,'缺少或非法文件 '+h)
    return p
def snapshot(root,base):
    dest=root.parent/'outputs'
    dest.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        local=Path(tmp)/'assets.sqlite3'
        with closing(open_ro(base/'assets.sqlite3')) as src, closing(sqlite3.connect(local)) as dst:
            src.backup(dst)
            dst.execute('pragma journal_mode=delete')
            rows=catalog(dst_with_rows(dst))
        info=describe(rows)
        tag='partial' if info['failed']+info['pending'] else 'all-internal'
        path=dest/('POA-1B-'+tag+'-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.zip')
        work=path.with_suffix('.zip.part')
        check(not path.exists() and not work.exists(),'目标已存在')
        files={'phase1b/assets.sqlite3':(local,digest(local))}
        for r in rows:
            if r['state']!='ok': continue
            h=r['sha']
            p=objpath(base,h)
            check(p.stat().st_size==r['actual'],'长度不符 '+h)
            files[p.relative_to(root).as_posix()]=(p,h)
        meta=json.dumps(info,indent=2).encode()
        sums=''.join(h+'  '+n+'\n' for n,(p,h) in files.items()).encode()
        with zipfile.ZipFile(work,'x',allowZip64=True) as z:
            z.writestr('snapshot.json',meta)
            z.writestr('SHA256SUMS',sums)
            for n,(p,h) in files.items(): z.write(p,n)
        with zipfile.ZipFile(work) as z:
            check(z.read('SHA256SUMS')==sums and z.read('snapshot.json')==meta,'清单复检失败')
            for n,(p,h) in files.items():
                calc=hashlib.sha256()
                with z.open(n) as f:
                    for b in iter(lambda:f.read(1024**2),b''):calc.update(b)
                check(calc.hexdigest()==h,'快照校验失败 '+n)
        work.rename(path)
        with path.with_suffix('.zip.sha256').open('x',encoding='ascii') as f: f.write(digest(path)+'  '+path.name+'\n')
        print('已复算快照内每份文件，保存于',path)
        print(json.dumps(info,ensure_ascii=False,indent=2))
def dst_with_rows(db):
    db.row_factory=sqlite3.Row
    return db
if __name__=='__main__':
    try:
        root=(Path(sys.argv[2]) if len(sys.argv)>2 else DEFAULT).resolve()
        base=root/'phase1b'
        if sys.argv[1:2]==['snapshot']: snapshot(root,base)
        else:
            with closing(open_ro(base/'assets.sqlite3')) as db: info=describe(catalog(db))
            print(json.dumps(info,ensure_ascii=False,indent=2))
            print('仍有待处理或失败项' if info['failed']+info['pending'] else '站内清单均已标记成功')
            print('此处只查数据库，文件实体验证请运行 Check.cmd。')
    except Exception as e:
        print('未完成，请检查归档根目录和磁盘空间。',e)
        sys.exit(1)
