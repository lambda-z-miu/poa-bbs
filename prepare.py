"""Read a consistent local archive snapshot. Export display fields only."""
import datetime as dt
from phase_b import open_ro,catalog,describe,objpath
from contextlib import closing
import hashlib, html.parser, json, re, sqlite3
from pathlib import Path

BASELINE = (3571, 11451, 5370)
HASH = re.compile('[a-f0-9]{64}')
KNOWN = re.compile(r'\.(png|jpe?g|bmp|gif|webp|tiff?|pdf|docx?|pptx?|xlsx?|ppsx?|wps|txt|gpx|km[zl]|mp[34]|m4a|wav|avi|webm|mov|zip|rar|7z|ocd)$', re.I)
def sniff(path):
    with path.open('rb') as f: b = f.read(12)
    if b[:2] == b'MZ': return '.bin'
    if b[:8] == b'\x89PNG\r\n\x1a\n': return '.png'
    if b[:3] == b'\xff\xd8\xff': return '.jpg'
    if b[:6] in (b'GIF87a', b'GIF89a'): return '.gif'
    if b[:4] == b'RIFF' and b[8:12] == b'WEBP': return '.webp'
    if b[:2] == b'BM': return '.bmp'
    if b[:4] in (b'II*\x00', b'MM\x00*'): return '.tif'
    if b[:4] == b'%PDF': return '.pdf'
    if b[4:8] == b'ftyp':
        if b[8:12] in (b'M4A ', b'M4B '): return '.m4a'
        if b[8:12] == b'qt  ': return '.mov'
        return '.mp4'
    if b[:4] == b'\x1aE\xdf\xa3': return '.webm'
    if b[:3] == b'ID3' or b[:2] in (b'\xff\xfb', b'\xff\xf3', b'\xff\xf2'): return '.mp3'
    if b[:4] == b'RIFF' and b[8:12] == b'WAVE': return '.wav'
    if b[:4] == b'RIFF' and b[8:12] == b'AVI ': return '.avi'
    if b[:4] == b'PK\x03\x04': return '.zip'
    return ''
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024), b''): h.update(b)
    return h.hexdigest()

def need(ok,msg):
    if not ok: raise ValueError(msg)

class Plain(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts=[]
        self.hidden=0
    def handle_starttag(self,t,a):
        if t in ('style','script'): self.hidden+=1
        if t in ('br','p','div','li','tr','blockquote'): self.parts.append('\n')
    def handle_endtag(self,t):
        if t in ('style','script'): self.hidden=max(0,self.hidden-1)
    def handle_data(self,s):
        if not self.hidden: self.parts.append(s)

def norm(s): return re.sub('[^a-z0-9]','',str(s).lower())
def obj(x):
    if isinstance(x,str) and x.lstrip().startswith('{'):
        try: x=json.loads(x)
        except ValueError: pass
    return x if isinstance(x,dict) else {}
def flat(row):
    d={norm(k):v for k,v in dict(row).items()}
    for key in ('data','rawjson','datajson','json'):
        for k,v in obj(d.get(key)).items():
            if d.get(norm(k)) in (None,''): d[norm(k)]=v
    return d
def get(d,*keys):
    for k in keys:
        v=d.get(norm(k))
        if v is not None and not isinstance(v,(dict,list,bytes)) and str(v).strip(): return str(v).strip()
    return ''
def body(d):
    s=get(d,'body_text','content_text','text','plain_text')
    if s: return s
    p=Plain()
    p.feed(get(d,'html','content_html','body_html','body','content'))
    p.close()
    return ''.join(p.parts).strip()
def author(d):
    for k in ('author','user','owner','publisher','authorjson','authorinfo'):
        a=flat(obj(d.get(k)))
        v=get(a,'username','name','nickname','userid','id')
        if v: return v
    return get(d,'author_name','author_id_text','author_login','author_username','author_userid','author_display','author_display_name','author_nickname','author_label','author_text','author_raw','author_uid','username','author','poster','nickname','author_id','user_id','owner','writer','publisher','user')
def date(d):
    s=get(d,'created_at','time_created','posted_at','publish_time','created','time','date','post_time','posted','created_time','publish_at','published_at','created_ts','time_iso','created_at_iso','post_date','timestamp','updated_at','ctime')
    if not s: return ''
    z=dt.timezone(dt.timedelta(hours=8))
    try:
        if s.isdigit(): t=dt.datetime.fromtimestamp(int(s)/(1000 if len(s)>10 else 1),z)
        else: t=dt.datetime.fromisoformat(s.replace('Z','+00:00'))
        if t.tzinfo: t=t.astimezone(z)
        return t.strftime('%Y-%m-%d %H:%M:%S')
    except (ValueError,OverflowError,OSError): return s[:32]
def quote(n): return '"'+n.replace('"','""')+'"'
def locate(root):
    if root.is_file(): return root
    for suffix in ('database/poa.sqlite3','data/database/poa.sqlite3','poa.sqlite3','poa-archive/database/poa.sqlite3'):
        if (root/suffix).is_file(): return root/suffix
    raise ValueError('未找到 poa.sqlite3，请指定归档目录或数据库文件。')
def prepare(root,dest,report):
    src=locate(root).resolve()
    need(src.suffix in ('.sqlite','.sqlite3','.db'),'请选择 SQLite 文件')
    db=sqlite3.connect(src.as_uri()+'?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    db.execute('pragma trusted_schema=OFF')
    db.execute('begin')
    tables={norm(r[0]):r[0] for r in db.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'")}
    schema={n:[c[1] for c in db.execute('pragma table_info('+quote(n)+')')] for n in tables.values()}
    info={'schema':schema,'baseline':list(BASELINE)}
    def save(): report.write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf8')
    save()
    def table(*names, optional=False):
        for n in names:
            if norm(n) in tables: return tables[norm(n)]
        if not optional: raise ValueError('缺少表 '+names[0]+'，请查看本地核验报告中的表结构')
    def exact(n):
        return [name for name in tables.values() if set(map(norm,schema[name])) & {'title','subject','name','html','bodytext','contenthtml','data','datajson'} and db.execute('select count(*) from '+quote(name)).fetchone()[0]==n]
    def rows(t):
        if t:
            for row in db.execute('select * from '+quote(t)): yield flat(row)
    need(db.execute('pragma quick_check').fetchone()[0]=='ok','源库未通过 SQLite quick_check')
    posts=table('posts')
    topics=table('threads','topics','board_threads','board_topics')
    docs=table('documents','docs','collection_documents','collection_docs','digest_documents','digest_docs','featured_documents','collection_articles','elite_documents','articles','essence_documents','collection_files','collection_posts','digest_files','archive_documents','collection_contents','collection_texts','collection_document','collectiondocs','essence_docs','essence_articles','collection_pages_docs',optional=True)
    if not docs:
        choices=exact(BASELINE[2])
        need(len(choices)==1,'无法唯一定位精华表，请查看核验报告')
        docs=choices[0]
    info['tables']={'topics':topics,'posts':posts,'documents':docs}
    save()
    dirs=table('directories','collection_directories','collection_dirs','digest_directories','folders','dirs','collections',optional=True)
    refs=table('attachment_refs','attachment_references')
    att=table('files','attachments')
    need('status' in map(norm,schema[posts]),'缺少 posts.status')
    out=sqlite3.connect(dest)
    out.executescript('''
    CREATE TABLE items(kind TEXT,id TEXT,tid TEXT,floor INTEGER,author TEXT,stamp TEXT,title TEXT,body TEXT,parent TEXT,folder TEXT,PRIMARY KEY(kind,id));
    CREATE INDEX topic ON items(kind,tid,floor);
    CREATE INDEX bydate ON items(kind,stamp);
    CREATE TABLE files(kind TEXT,id TEXT,name TEXT,hash TEXT,unique(kind,id,name,hash));
    CREATE INDEX owner ON files(kind,id);
    ''')
    titles={}
    for d in rows(topics):
        tid=get(d,'id','thread_id','topic_id','tid')
        need(tid and tid not in titles,'主题 ID 缺失或重复')
        titles[tid]=get(d,'title','subject','name')
    folders={}
    for d in rows(dirs):
        folders[get(d,'directory_id','dir_id','id','key')]=(get(d,'name','title','path'),get(d,'parent_id','parent'))
    def folder(d):
        path=get(d,'directory_path','folder_path','collection_path')
        if path: return path
        k=get(d,'directory_id','dir_id','folder_id','parent_id','collection_id')
        parts=[]
        seen=set()
        while k and k!='root' and k in folders and k not in seen:
            seen.add(k)
            name,k=folders[k]
            if name: parts.insert(0,name)
        return ' / '.join(parts)
    from avatars import Collector,resolve
    portraits=Collector()
    seen=set()
    tids=set()
    skipped=0
    for kind,t in [('p',posts),('d',docs)]:
        for d in rows(t):
            if kind=='p' and get(d,'status')!='approved':
                skipped+=1
                continue
            if kind=='d' and get(d,'status').lower() in ('hidden','deleted','rejected','blocked','private','removed','invisible'): continue
            i=get(d,'id','post_id','source_post_id','pid') if kind=='p' else get(d,'id','document_id','doc_id','file_id','article_id','key')
            need(i and len(i)<512 and (kind,i) not in seen,'帖子或精华 ID 异常')
            portraits.add(kind,i,d)
            seen.add((kind,i))
            tid=get(d,'thread_id','topic_id','tid') if kind=='p' else i
            if kind=='p':
                need(tid in titles,'帖子与主题 ID 无法对应')
                tids.add(tid)
            floor=int(get(d,'floor','floor_number','number') or (1 if kind=='d' else 0))
            need(floor>0,'缺少楼层')
            title=(titles.get(tid) if kind=='p' else '') or get(d,'title','subject','name','filename')
            out.execute('insert into items values(?,?,?,?,?,?,?,?,?,?)',(kind,i,tid,floor,author(d),date(d),title,body(d),get(d,'reply_to_id','reply_to','reply_to_post_id','parent_post_id'),folder(d) if kind=='d' else ''))
    np=sum(k=='p' for k,i in seen)
    counts=(len(tids),np,len(seen)-np)
    info.update(counts=counts,skipped_posts=skipped,topics=len(titles))
    for field in ['body','author','stamp','title']:
        info['missing_'+field]=dict(out.execute("select kind,count(*) from items where "+field+"='' group by kind"))
    save()
    need(counts==BASELINE and len(titles)==counts[0] and skipped==50,'与 1A 快照数量不一致，已停止。请检查核验报告。')
    for t,expected in ((posts,19),(docs,31)):
        if 'html' in schema[t]:
            clause=" and status='approved'" if t==posts else ''
            need(db.execute("select count(*) from "+quote(t)+" where coalesce(html,'')=''"+clause).fetchone()[0]<=expected,'空 HTML 数超过 1A 基线')
    need(info['missing_body'].get('p',0)<np//10 and info['missing_body'].get('d',0)<counts[2]//10,'缺少过多正文，请检查来源字段')
    for field in ['author','stamp','title']: need(info['missing_'+field].get('p',0)<np//2,'无法可靠读取帖子 '+field)
    need(info['missing_title'].get('d',0)<counts[2]//2,'无法可靠读取精华标题')
    base=src.parent.parent if src.parent.name=='database' else src.parent
    phase=(base.parent if base.name=='data' else base)/'phase1b'
    with closing(open_ro(phase/'assets.sqlite3')) as db1:
        assets=catalog(db1)
    info['phase1b']=describe(assets)
    save()
    links={r['file_key']:r for r in assets}
    source={get(row,'file_key'):get(row,'url','source_url') for row in rows(att)}
    need(source.keys()==links.keys(),'1A 和 1B 的 file_key 集合不一致')
    need(all(not source[k] or source[k]==r['url'] for k,r in links.items()),'1A 和 1B 地址不一致')
    paths={}
    for r in assets:
        if r['state']!='ok':continue
        h=r['sha']
        path=objpath(phase,h)
        need(path.stat().st_size==r['actual'],'附件大小有误 '+h)
        if h not in paths:need(sha(path)==h,'本机附件哈希不符 '+h)
        paths[h]=path
    batches={}
    missing=set()
    types={}
    nrefs=0
    unlinked=0
    for d in rows(refs):
        typ=norm(get(d,'owner_type'))
        types[typ]=types.get(typ,0)+1
        kind='p' if typ in ('post','posts','threadpost','boardpost','mainpost') else 'd' if typ in ('doc','document','article','collection','file','digest','elite','collectionfile','collectiondoc','collectiondocument','digestdocument','collectionarticle','digestdoc','collectionpost','collectiondocumentfile','collectionentry','collectionitem','essence','elitearticle','digestarticle','digestfile','archivedocument') else ''
        i=get(d,'owner_id')
        key=get(d,'file_key')
        if (kind,i) not in seen or key not in links:
            unlinked+=1
            continue
        r=links[key]
        h=r['sha'] if r['state']=='ok' else ''
        name=get(flat(obj(d.get('metadata'))),'filename') or get(d,'filename','name') or r['filename'] or '附件'
        name=re.sub(r'[\x00-\x1f<>:"/\\|?*\u202a-\u202e\u2066-\u2069]','_',name).strip(' .')[:145] or 'file'
        if h:
            batches[h]=paths[h]
            ext=sniff(paths[h])
            if not KNOWN.search(name):name+=ext or '.bin'
            elif ext=='.bin' and not name.lower().endswith('.bin'):name+='.bin'
        else:missing.add(key)
        out.execute('insert or ignore into files values(?,?,?,?)',(kind,i,name,h))
        nrefs+=1
    info.update(cas_candidates=len(paths),ref_types=types,mapped_refs=nrefs,unlinked_refs=unlinked,verified_objects=len(batches),unavailable_keys=len(missing),object_bytes=sum(p.stat().st_size for p in batches.values()))
    save()
    need(not paths or batches,'发现附件文件，但没有匹配到哈希，请检查表结构')
    need(len(batches)==len(paths) and nrefs==13435 and unlinked==0,'附件引用未能完整匹配，已停止，详见核验报告')
    need(len(missing)==sum(r['state']!='ok' for r in assets),'引用资源键集合异常')
    info['avatars']=resolve(portraits,db,base,phase,out)
    save()
    out.commit()
    need(out.execute('pragma integrity_check').fetchone()[0]=='ok','导出库核验失败')
    out.close()
    db.close()
    return info,batches
