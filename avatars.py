"""Read POA archive only. Keep the separate portrait cache outside the source."""
import argparse,base64,datetime,gzip,hashlib,json,re,sqlite3,time,urllib.error,urllib.parse,urllib.request
from collections import Counter,defaultdict
from contextlib import closing
from pathlib import Path
from phase_b import DEFAULT,objpath,open_ro
from prepare import flat,get,norm,obj,quote,locate

LIMIT=2*1024*1024
HOST='bbs.pku.edu.cn'
URL='https://'+HOST+'/'
FIELDS=('avatar','avatarurl','avataruri','avatarpath','avatarimage','avatarlink','headimg','headimgurl','headimage','headurl','portrait','portraiturl','faceurl','profileimage','profileimageurl','profilepicture','userface','iconurl')
KEYS=tuple(pre+k for pre in ('','author','user','owner','poster') for k in FIELDS)
AUTH=('author','user','authorinfo','userinfo','authorjson','userjson','poster','publisher','owner')
def sha(b): return hashlib.sha256(b).hexdigest()
def image_type(b):
    if not b or len(b)>LIMIT: return ''
    if b.startswith(b'\x89PNG\r\n\x1a\n') and b[12:16]==b'IHDR' and b.endswith(b'IEND\xaeB\x60\x82'): return 'image/png'
    if b.startswith(b'\xff\xd8\xff') and b.endswith(b'\xff\xd9'): return 'image/jpeg'
    if b[:6] in (b'GIF87a',b'GIF89a') and b.endswith(b';'): return 'image/gif'
    if b[:4]==b'RIFF' and b[8:12]==b'WEBP' and b[12:16] in (b'VP8 ',b'VP8L',b'VP8X') and int.from_bytes(b[4:8],'little')+8==len(b): return 'image/webp'
    return ''
def canon(s):
    if not isinstance(s,str) or not s.strip():return ''
    s=s.strip()
    if re.fullmatch('data:image/(png|jpeg|gif|webp);base64,[A-Za-z0-9+/=]+',s,re.I) and len(s)<3*1024**2: return s
    if len(s)>2048 or any(ord(c)<33 or c=='\\' for c in s):return ''
    if not s.startswith(('/','http://','https://','./')):return ''
    try:
        u=urllib.parse.urlsplit(urllib.parse.urljoin(URL,s))
        if u.scheme not in ('http','https') or not u.hostname or u.username or u.password: return ''
        return u._replace(fragment='').geturl()
    except ValueError:return ''
def allowed(url):
    u=urllib.parse.urlsplit(url)
    return (u.scheme=='https' and u.netloc==HOST and u.path.startswith('/') and not u.query and
        bool(re.search(r'avatar|portrait|headimg|userface|\.(png|gif|webp|jpe?g)$',u.path,re.I)) and '..' not in urllib.parse.unquote(u.path))
def stable(s):
    return s if s and s.casefold() not in ('0','-1','null','none','anonymous','匿名','匿名用户','unknown','guest','deleted','无名氏') else ''
def identity(d):
    nested=[flat(obj(d.get(k))) for k in AUTH if obj(d.get(k))]
    uid=get(d,'author_user_id','author_uid','author_id','user_id','uid','source_user_id')
    if get(d,'isanonymous','anonymous','authoranonymous').lower() in ('1','true','yes'):
        return '',[]
    if not uid:
        for a in nested:
            uid=get(a,'source_user_id','uid','id','user_id')
            if uid: break
    return stable(uid),nested

def hints(d,nested,fields):
    result=set()
    if get(d,'isanonymous','anonymous','authoranonymous').lower() in ('1','true','yes'):
        return result
    for part in [d]+nested:
        for k in part:
            if 'avatar' in k or 'portrait' in k or k in KEYS:
                fields[k]+=1
        for k in KEYS:
            if k not in part:continue
            v=part[k]
            if obj(v): v=get(flat(obj(v)),'url','src','path','original','large','medium','small')
            url=canon(v)
            if url:result.add(url)
        aid=str(part.get('avatarid') or '').strip()
        if re.fullmatch('[0-9]{1,10}',aid) and int(aid)>0:
            result.add(URL+'media/avatars/'+aid)
    return result

def raw_pages(data,stats):
    folder=data/'raw'
    if not folder.is_dir():return
    for p in folder.rglob('*'):
        if not p.is_file() or p.is_symlink() or p.suffix.lower() not in ('.gz','.gzip','.json') or data.resolve() not in p.resolve().parents:continue
        try:
            with (p.open('rb') if p.suffix=='.json' else gzip.open(p,'rb')) as f:
                b=f.read(16*1024**2+1)
            if len(b)>16*1024**2:raise ValueError()
            decoded=json.loads(b)
            stats['raw_read']+=1
            if stats['raw_read']%2000==0:print('已检查源数据文件',stats['raw_read'],flush=True)
            yield decoded
        except (ValueError,OSError,EOFError,RecursionError):stats['raw_unread']+=1

class Collector:
    def __init__(self):
        self.ids={}
        self.refs=defaultdict(set)
        self.profiles=defaultdict(set)
        self.fields=Counter()
        self.stats=Counter(raw_read=0,raw_unread=0)
        self.thread={}
        self.suppressed=set()
    def add(self,kind,i,d):
        uid,sub=identity(d)
        k=(kind,i)
        if get(d,'isanonymous','anonymous','authoranonymous').lower() in ('1','true','yes'):self.suppressed.add(k)
        self.ids[k]=uid
        if kind=='p': self.thread[i]=get(d,'thread_id','topic_id','tid')
        self.refs[k].update(hints(d,sub,self.fields))
    def user(self,d):
        uid=stable(get(d,'id','source_user_id','user_id','uid','author_id'))
        if uid and uid in self.valid:
            self.profiles[uid].update(hints(d,[],self.fields))
    def walk(self,value,label='',depth=0):
        if depth>22:return
        if isinstance(value,list):
            for v in value:self.walk(v,label,depth+1)
        elif isinstance(value,dict):
            d={norm(k):v for k,v in value.items()}
            i=get(d,'id','post_id','pid')
            if i in self.thread and (label in ('posts','post','postlist','replies','reply') or 'postid' in d or 'floor' in d):
                tid=get(d,'thread_id','topic_id','tid')
                if ('p',i) not in self.suppressed and (not tid or tid==self.thread[i]) and get(d,'status') in ('','approved'):
                    k=('p',i)
                    uid,sub=identity(d)
                    if not (uid and self.ids[k] and uid!=self.ids[k]):
                        self.refs[k].update(hints(d,sub,self.fields))
            for k,v in d.items():
                if isinstance(v,(dict,list)) and k not in ('quotedpost','parent','replyto','quote','currentuser','session'):
                    self.walk(v,k,depth+1)
    def finish(self,db,data):
        self.valid=set(self.ids.values())-{''}
        for t, in db.execute("select name from sqlite_master where type='table'"):
            if norm(t) in ('authors','users','profiles','userprofiles'):
                for row in db.execute('select * from '+quote(t)):self.user(flat(row))
        for name in ('authors','users','posts'):
            p=data/'export'/(name+'.jsonl')
            if p.is_file() and not p.is_symlink() and data.resolve() in p.resolve().parents:
                with p.open(encoding='utf-8-sig') as f:
                    for line in f:
                        if not line.strip():continue
                        d=flat(json.loads(line))
                        if name=='posts':self.walk(d,'posts')
                        else:self.user(d)
        for page in raw_pages(data,self.stats):self.walk(page)
        # Only use a matching account if the source has a single unambiguous URL.
        for k,uid in self.ids.items():
            if uid:self.profiles[uid].update(self.refs[k])
        picks={}
        for k,uid in self.ids.items():
            urls=self.refs[k] or (self.profiles[uid] if uid else set())
            if len(urls)==1:picks[k]=next(iter(urls))
            elif urls:self.stats['ambiguous_items']+=1
        self.stats.update({'visible_items':len(self.ids),'distinct_source_ids':len(self.valid),'items_with_reference':len(picks),
          'items_without_id':sum(not x for x in self.ids.values()),'distinct_references':len(set(picks.values()))})
        return picks

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):return None

def download(url):
    if not allowed(url):raise ValueError('scope')
    req=urllib.request.Request(url,headers={'Accept':'image/png,image/jpeg,image/gif,image/webp','User-Agent':'POA-Archive/1.0'})
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=12) as r:
        if r.status!=200:raise ValueError('status')
        b=r.read(LIMIT+1)
        if not image_type(b) or r.headers.get_content_type()!=image_type(b):raise ValueError('image')
        return b

def catalogue(phase):
    results={}
    if (phase/'assets.sqlite3').is_file():
        with closing(open_ro(phase/'assets.sqlite3')) as db:
            for url,h in db.execute("select url,sha from assets where state='ok'"):
                if canon(url):results[canon(url)]=h
    elif (phase/'assets.jsonl').is_file():
        with (phase/'assets.jsonl').open(encoding='utf8') as f:
            for line in f:
                a=json.loads(line)
                if a.get('state')=='ok' and canon(a.get('url')):results[canon(a['url'])]=a.get('sha') or a.get('sha256')
    return results

def resolve(collector,db,data,phase,out=None,fetch=False):
    picks=collector.finish(db,data)
    stats=collector.stats
    urls=set(picks.values())
    found={}
    index=catalogue(phase)
    cache=phase.parent.parent/'outputs'/(phase.parent.name+'-avatars.sqlite3')
    if out is not None:
        out.executescript('''
          create table portrait(hash text primary key,mime text not null,bytes blob not null);
          create table portrait_ref(kind text,id text,hash text not null,origin text not null,primary key(kind,id));
        ''')
    if fetch:
        cache.parent.mkdir(exist_ok=True)
        if cache.is_symlink():raise ValueError('头像缓存路径异常')
    seen=set()
    stop=False
    with contextlib_cache(cache,fetch) as c:
        if fetch:
            c.execute('create table if not exists saved(ref text primary key,hash text,bytes blob,utc text)')
            c.commit()
        for url in sorted(urls):
            b=None
            src=''
            key=sha(url.encode())
            if url.startswith('data:'):
                try:b=base64.b64decode(url.split(',',1)[1],validate=True)
                except ValueError:pass
                src='embedded'
            elif url in index:
                try:
                    p=objpath(phase,index[url])
                    if p.stat().st_size<=LIMIT:
                        b=p.read_bytes()
                        if sha(b)!=index[url]:raise ValueError('1B 头像文件摘要不符')
                    src='matched_1b'
                except (OSError,TypeError):stats['unreadable_assets']+=1
            if not image_type(b) and c is not None:
                row=c.execute('select hash,bytes from saved where ref=?',(key,)).fetchone()
                if row:
                    if sha(row[1])!=row[0] or not image_type(row[1]):raise ValueError('头像缓存损坏，请检查独立副本')
                    b=row[1];src='cache'
            if not image_type(b):
                if not allowed(url):
                    stats['outside_fetch_scope']+=1
                    continue
                stats['eligible_missing_before_fetch']+=1
                if not fetch or stop:continue
                time.sleep(1)
                try:b=download(url)
                except urllib.error.HTTPError as e:
                    stats['http_'+str(e.code)]+=1
                    if e.code in (401,403,429):stop=True
                    continue
                except (OSError,ValueError):
                    stats['invalid_or_unavailable']+=1
                    continue
                c.execute('insert into saved values(?,?,?,?)',(key,sha(b),b,datetime.datetime.now(datetime.timezone.utc).isoformat()))
                c.commit()
                src='fetched_now'
                if (stats[src]+1)%20==0:print('已补存',stats[src]+1,flush=True)
            h=sha(b)
            found[url]=(h,"recent" if src in ("cache","fetched_now") else "archive")
            stats[src]+=1
            if out is not None and h not in seen:
                out.execute('insert into portrait values(?,?,?)',(h,image_type(b),b))
            seen.add(h)
    covered=set()
    for k,url in picks.items():
        if url not in found:continue
        if collector.ids[k]:covered.add(collector.ids[k])
        stats['posts_with_image' if k[0]=='p' else 'docs_with_image']+=1
        if out is not None:out.execute('insert into portrait_ref values(?,?,?,?)',(*k,*found[url]))
    stats['distinct_images']=len(seen)
    stats['distinct_ids_with_image']=len(covered)
    stats['unresolved_references']=len(urls)-len(found)
    for k in ('embedded','matched_1b','cache','fetched_now','posts_with_image','docs_with_image','eligible_missing_before_fetch','ambiguous_items'):stats[k]+=0
    return dict(**stats,field_counts=dict(collector.fields),stopped_for_access_or_rate_limit=stop)

def contextlib_cache(path,fetch):
    from contextlib import nullcontext
    if fetch:return closing(sqlite3.connect(path))
    return closing(open_ro(path)) if path.is_file() else nullcontext(None)

def audit(root,fetch=False):
    src=locate(root).resolve()
    data=src.parent.parent if src.parent.name=='database' else src.parent
    phase=(data.parent if data.name=='data' else data)/'phase1b'
    tracker=Collector()
    with closing(open_ro(src)) as db:
        names={norm(t):t for t, in db.execute("select name from sqlite_master where type='table'")}
        if 'posts' not in names:raise ValueError('找不到 posts 表')
        for kind,keys in [('p',['posts']),('d',['documents','docs','collectiondocuments','collectiondocs','digestdocuments','collectionarticles','digestdocs','collectionfiles','collectionposts','essencedocuments','articles'])]:
            t=next((names[k] for k in keys if k in names),None)
            if not t:continue
            for row in db.execute('select * from '+quote(t)):
                d=flat(row)
                if kind=='p' and get(d,'status')!='approved':continue
                if kind=='d' and get(d,'status').lower() in ('hidden','deleted','rejected','blocked','private','removed','invisible'):continue
                i=get(d,'id','post_id','source_post_id','pid') if kind=='p' else get(d,'id','document_id','doc_id','file_id','article_id','key')
                if i:tracker.add(kind,i,d)
        if not tracker.thread:raise ValueError('未能识别可见帖子')
        return resolve(tracker,db,data,phase,fetch=fetch)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path,nargs='?',default=DEFAULT)
    p.add_argument('--fetch',action='store_true')
    a=p.parse_args()
    print('检查本机归档。'+('会尝试补存公开站内头像。' if a.fetch else '仅离线读取，不联网。'))
    report=audit(a.root,a.fetch)
    path=Path(__file__).resolve().parent/'avatar-report.json'
    path.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
    for k,label in [('distinct_source_ids','识别的来源 ID'),('distinct_references','头像引用'),('embedded','内嵌图像引用'),('matched_1b','在 1B 匹配的引用'),('cache','命中补存缓存'),('fetched_now','本次补存'),('distinct_images','去重头像图像'),('distinct_ids_with_image','已匹配图像的来源 ID'),('posts_with_image','可以显示头像的主版帖子'),('eligible_missing_before_fetch','运行前可尝试补存的引用'),('unresolved_references','仍缺图片的引用')]:
        print(label,report[k])
    print('汇总报告',path)
