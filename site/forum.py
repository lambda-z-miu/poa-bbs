import datetime, getpass, hashlib, hmac, html, json, os, re, secrets, shutil, socket, sqlite3, ssl, sys, threading, time
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit,parse_qs,quote
from contextlib import closing

HOME=Path(__file__).resolve().parent.parent
STATIC=Path(__file__).resolve().parent
PORT=18761
COOKIE='poa_session'
SESSION_TTL=7*24*3600
MAX_UPLOAD=10*1024*1024
UPLOAD_QUOTA=80*1024*1024
IMAGE_MIMES=('image/png','image/jpeg','image/gif','image/webp','image/bmp')
SCHEMA='''
CREATE TABLE IF NOT EXISTS live(kind TEXT,id TEXT,tid TEXT,floor INTEGER,author TEXT,stamp TEXT,title TEXT,body TEXT,parent TEXT,folder TEXT,PRIMARY KEY(kind,id), UNIQUE(kind,tid,floor));
CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY COLLATE NOCASE,pw TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS invites(code TEXT PRIMARY KEY,created TEXT NOT NULL,expires INTEGER NOT NULL,used_by TEXT,used_at TEXT);
CREATE TABLE IF NOT EXISTS sessions(sid TEXT PRIMARY KEY,user TEXT NOT NULL,expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS uploads(hash TEXT PRIMARY KEY,name TEXT NOT NULL,mime TEXT NOT NULL,size INTEGER NOT NULL,uploader TEXT NOT NULL,created INTEGER NOT NULL,used INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS livefiles(hash TEXT NOT NULL,post TEXT NOT NULL,name TEXT NOT NULL,mime TEXT NOT NULL,size INTEGER NOT NULL,kind TEXT NOT NULL,ord INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(post,hash,kind));
CREATE TABLE IF NOT EXISTS live_meta(id TEXT PRIMARY KEY,fmt INTEGER NOT NULL);
'''
attempts={}
attempts_lock=threading.Lock()

def token(key,ts):
    return ts+'.'+hmac.new(key,ts.encode(),hashlib.sha256).hexdigest()
def now_str():
    return (datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(hours=8)).strftime('%Y-%m-%d %H:%M:%S')
def connect():
    db=sqlite3.connect(HOME/'live.db',timeout=10,uri=True)
    db.row_factory=sqlite3.Row
    db.execute('ATTACH DATABASE ? AS hist',((STATIC/'archive.db').as_uri()+'?mode=ro&immutable=1',))
    db.execute('create temp view allitems as select * from hist.items union all select * from main.live')
    return db

def init():
    with closing(connect()) as db:
        db.executescript(SCHEMA)
        db.execute("select 1 from allitems limit 1").fetchone()
        db.execute('delete from sessions where expires<?',(int(time.time()),))
        db.commit()
        cleanup_uploads(db)
    return (HOME/'key').read_bytes()

def cleanup_uploads(db):
    old=db.execute('select hash from uploads where used=0 and created<?',(int(time.time())-86400,)).fetchall()
    for r in old:
        h=r[0]
        if db.execute('select 1 from livefiles where hash=? limit 1',(h,)).fetchone(): continue
        db.execute('delete from uploads where hash=?',(h,))
        try: (HOME/'uploads'/h).unlink()
        except OSError: pass
    if old: db.commit()

def clean_name(name):
    n=re.sub(r'[\x00-\x1f\x7f]','',str(name or '')).strip().replace('/','_').replace('\\','_')
    return (n or 'file')[:200]

def sniff(d):
    if d.startswith(b'\x89PNG\r\n\x1a\n'): return 'image/png'
    if d.startswith(b'\xff\xd8\xff'): return 'image/jpeg'
    if d.startswith((b'GIF87a',b'GIF89a')): return 'image/gif'
    if len(d)>=12 and d[:4]==b'RIFF' and d[8:12]==b'WEBP': return 'image/webp'
    if d.startswith(b'BM') and len(d)>14: return 'image/bmp'
    if d.startswith(b'%PDF-'): return 'application/pdf'
    if d.startswith(b'PK\x03\x04'): return 'application/zip'
    if d.startswith(b'ID3') or d[:2] in (b'\xff\xfb',b'\xff\xf3',b'\xff\xf2'): return 'audio/mpeg'
    if len(d)>=12 and d[4:8]==b'ftyp':
        b=d[8:12]
        if b==b'M4A ': return 'audio/mp4'
        if b==b'qt  ': return 'video/quicktime'
        return 'video/mp4'
    return 'application/octet-stream'

class _RichSanitizer(HTMLParser):
    BLOCKS=('b','blockquote','div')
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out=[]; self.stack=[]; self.size=0
    def _put(self,s):
        self.size+=len(s)
        if self.size>140000: raise ValueError('正文过长')
        self.out.append(s)
    def handle_starttag(self,tag,attrs):
        if tag in self.BLOCKS:
            self._put('<'+tag+'>'); self.stack.append(tag)
        elif tag=='br': self._put('<br>')
        elif tag=='img':
            a=dict(attrs); h=a.get('data-h') or ''
            if re.fullmatch('[a-f0-9]{64}',h):
                self._put('<img data-h="'+h+'" data-n="'+html.escape(clean_name(a.get('data-n') or '图片'),quote=True)+'">')
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag in self.BLOCKS: self.handle_endtag(tag)
    def handle_endtag(self,tag):
        if tag in self.stack:
            while self.stack:
                t=self.stack.pop(); self._put('</'+t+'>')
                if t==tag: break
    def handle_data(self,data):
        self._put(html.escape(data,quote=False))
    def finish(self):
        while self.stack: self._put('</'+self.stack.pop()+'>')
        return ''.join(self.out)

def sanitize_rich(raw):
    p=_RichSanitizer()
    try:
        p.feed(raw); p.close()
    except ValueError: raise
    except Exception: raise ValueError('正文格式有误')
    return p.finish()

def tidy_preview(db,item):
    i=str(item.get('id',''))
    if not i.startswith('new-') or not db.execute('select 1 from live_meta where id=?',(i,)).fetchone(): return
    p=item.get('preview') or ''
    p=re.sub(r'<img [^>]*>','［图片］',p)
    p=re.sub(r'</?(?:div|blockquote|b|br)[^>]*>',' ',p)
    p=re.sub(r'<[^>]*$','',p)
    p=re.sub(r'<[^>]*>','',p)
    item['preview']=re.sub(r'\s+',' ',html.unescape(p)).strip()

def hash_pw(pw):
    salt=os.urandom(16)
    return 'scrypt$16384$8$1$'+salt.hex()+'$'+hashlib.scrypt(pw.encode(),salt=salt,n=16384,r=8,p=1,dklen=32).hex()
def check_pw(pw,stored):
    try:
        alg,n,r,p,salt,h=stored.split('$')
        if alg!='scrypt': return False
        got=hashlib.scrypt(pw.encode(),salt=bytes.fromhex(salt),n=int(n),r=int(r),p=int(p),dklen=len(bytes.fromhex(h)))
        return hmac.compare_digest(got.hex(),h)
    except Exception: return False
def sid_hash(raw): return hashlib.sha256(raw.encode()).hexdigest()
def new_session(db,user):
    raw=secrets.token_urlsafe(32)
    db.execute('insert into sessions(sid,user,expires) values(?,?,?)',(sid_hash(raw),user,int(time.time())+SESSION_TTL))
    return raw
def cookie_for(raw,max_age=SESSION_TTL,secure=False):
    return f'{COOKIE}={raw}; Path=/; HttpOnly; SameSite=Strict; Max-Age={max_age}'+('; Secure' if secure else '')
def too_many(k,limit=20,window=600):
    with attempts_lock:
        t=time.time()
        q=[x for x in attempts.get(k,[]) if x>t-window]
        if q: attempts[k]=q
        else: attempts.pop(k,None)
        return len(q)>=limit
def record_fail(k):
    with attempts_lock:
        attempts.setdefault(k,[]).append(time.time())
        if len(attempts)>2000: attempts.clear()

def attach_portrait(db,item,kind):
    link=db.execute('select hash,origin from hist.portrait_ref where kind=? and id=?',(kind,item['id'])).fetchone()
    if link:
        item.update(avatar=link['hash'],avatar_source=link['origin'])

def handle(db,q):
    kind=q.get('kind','p')
    if kind not in ('p','d'): raise ValueError('版面不存在')
    if 'tid' in q:
        tid=q['tid']
        rows=[dict(r) for r in db.execute('select * from allitems where kind=? and tid=? order by floor',(kind,tid))]
        if not rows: raise ValueError('未找到主题')
        for r in rows:
            attach_portrait(db,r,kind)
            r['files']=[dict(f) for f in db.execute('select name,hash from hist.files where kind=? and id=?',(kind,r['id']))]
            if str(r['id']).startswith('new-'):
                r['fmt']='rich' if db.execute('select 1 from live_meta where id=?',(r['id'],)).fetchone() else 'plain'
                r['files']+=[dict(f) for f in db.execute("select name,hash from livefiles where post=? and kind='attach' order by ord",(r['id'],))]
        return rows
    page=max(1,min(100000,int(q.get('page','1'))))
    author=q.get('author','').strip()[:60]
    if author:
        total=db.execute('select count(*) from allitems where kind=? and author=?',(kind,author)).fetchone()[0]
        page=min(page,max(1,(total+24)//25))
        rows=[dict(r) for r in db.execute("select id,tid,floor,title,stamp,substr(body,1,110) as preview,length(body) as chars from allitems where kind=? and author=? order by stamp desc,floor desc,id desc limit 25 offset ?",(kind,author,(page-1)*25))]
        for item in rows: attach_portrait(db,item,kind); tidy_preview(db,item)
        a=db.execute("select count(*) n,coalesce(sum(floor=1),0) root,min(substr(stamp,1,10)) first,max(substr(stamp,1,10)) last from allitems where kind='p' and author=?",(author,)).fetchone()
        info=dict(name=author,n=a['n'],root=a['root'],rep=a['n']-a['root'],first=a['first'] or '',last=a['last'] or '')
        return dict(rows=rows,page=page,total=total,author=info)
    word=q.get('q','').strip()[:100]
    args=[kind]
    where='kind=?'
    if word:
        where+=' and (instr(lower(title),lower(?)) or instr(lower(body),lower(?)) or instr(lower(author),lower(?)) or instr(lower(folder),lower(?)))'
        args.extend([word]*4)
    total=db.execute('select count(distinct tid) from allitems where '+where,args).fetchone()[0]
    sql='''with hits as (select tid,max(stamp) as latest,min(floor) as first,count(*) as n from allitems where '''+where+''' group by tid order by latest desc,tid desc limit 25 offset ?)
    select i.id,i.tid,i.title,i.author,i.folder,substr(i.body,1,110) as preview,h.latest,h.n from hits h join allitems i on i.tid=h.tid and i.floor=h.first and i.kind=? order by h.latest desc,i.tid desc'''
    rows=[dict(r) for r in db.execute(sql,args+[(page-1)*25,kind])]
    for item in rows:attach_portrait(db,item,kind);tidy_preview(db,item)
    stats=dict(db.execute('select kind,count(*) from allitems group by kind'))
    stats['topics']=db.execute("select count(distinct tid) from allitems where kind='p'").fetchone()[0]
    return dict(rows=rows,stats=stats,page=page,total=total)

def authors(db):
    rows=[dict(r) for r in db.execute("select author as name,count(*) n,coalesce(sum(floor=1),0) root,min(substr(stamp,1,10)) first,max(substr(stamp,1,10)) last from allitems where kind='p' and author<>'' group by author order by n desc,author")]
    for r in rows: r['rep']=r['n']-r['root']
    return dict(total=len(rows),rows=rows)

def post(db,data,author):
    title=str(data.get('title','')).strip()
    tid=str(data.get('tid',''))
    raw=str(data.get('body',''))
    if len(title)>120 or len(raw)>120000: raise ValueError('请检查标题与正文长度')
    body=sanitize_rich(raw.strip())
    plain=html.unescape(re.sub(r'<[^>]+>','',body)).replace('\xa0',' ').strip()
    if not plain and '<img ' not in body: raise ValueError('请填写正文')
    if len(body)>60000: raise ValueError('正文过长（请控制在约 3 万字以内）')
    inline=set(re.findall(r'<img data-h="([a-f0-9]{64})"',body))
    files=data.get('files') or []
    if not isinstance(files,list) or len(files)>20: raise ValueError('附件最多 20 个')
    atts=[];seen=set()
    for f in files:
        if not isinstance(f,dict): raise ValueError('附件格式有误')
        h=str(f.get('hash','')); name=clean_name(f.get('name',''))
        if not re.fullmatch('[a-f0-9]{64}',h): raise ValueError('附件无效，请重新上传')
        if h in seen: continue
        seen.add(h); atts.append((h,name))
    need=inline|seen
    if len(need)>40: raise ValueError('图片和附件总数最多 40 个')
    rows={}
    if need:
        rows={r['hash']:r for r in db.execute('select hash,name,mime,size from uploads where hash in ('+','.join('?'*len(need))+')',list(need))}
        if need-set(rows): raise ValueError('部分图片或附件不存在或已过期，请重新上传')
        for h in inline:
            if rows[h]['mime'] not in IMAGE_MIMES: raise ValueError('正文中只能插入图片（PNG/JPEG/GIF/WebP/BMP）')
    i='new-'+secrets.token_hex(16)
    db.execute('begin immediate')
    try:
        if tid:
            row=db.execute("select title,floor from allitems where kind='p' and tid=? order by floor desc limit 1",(tid,)).fetchone()
            if not row: raise ValueError('找不到原帖')
            title,floor=row[0],row[1]+1
        else:
            if not title: raise ValueError('请填写标题')
            tid,floor=i,1
        db.execute("insert into live values('p',?,?,?,?,?,?,?,'','')",(i,tid,floor,author,now_str(),title,body))
        db.execute('insert or replace into live_meta(id,fmt) values(?,1)',(i,))
        for h in sorted(inline):
            r=rows[h]
            db.execute('insert or replace into livefiles(hash,post,name,mime,size,kind,ord) values(?,?,?,?,?,?,?)',(h,i,r['name'],r['mime'],r['size'],'inline',0))
        for k,(h,name) in enumerate(atts):
            r=rows[h]
            db.execute('insert or replace into livefiles(hash,post,name,mime,size,kind,ord) values(?,?,?,?,?,?,?)',(h,i,name,r['mime'],r['size'],'attach',k))
        if need:
            db.execute('update uploads set used=1 where hash in ('+','.join('?'*len(need))+')',list(need))
        db.commit()
    except BaseException:
        db.rollback(); raise
    return dict(tid=tid)

class Server(ThreadingHTTPServer):
    def __init__(self,addr,handler,ctx):
        self.ctx=ctx
        super().__init__(addr,handler)
    def get_request(self):
        sock,addr=super().get_request()
        try:
            sock.settimeout(10)
            if sock.recv(1,socket.MSG_PEEK)==b'\x16':
                if not self.ctx: raise OSError('TLS not configured')
                sock=self.ctx.wrap_socket(sock,server_side=True)
            sock.settimeout(None)
            return sock,addr
        except OSError:
            sock.close()
            raise

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def tls(self): return isinstance(self.connection,ssl.SSLSocket)
    def headers_for(self,typ,n,status=200,name=None,cookie=None,cache=None):
        self.send_response(status)
        self.send_header('Content-Type',typ)
        self.send_header('Content-Length',str(n))
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cache-Control',cache or 'no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' blob:; media-src 'self' blob:; frame-src 'self' blob:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if name: self.send_header('Content-Disposition',"attachment; filename*=UTF-8''"+quote(name,safe=''))
        if cookie: self.send_header('Set-Cookie',cookie)
        self.end_headers()
    def send(self,obj,status=200,typ='application/json; charset=utf-8',cookie=None):
        b=obj if isinstance(obj,bytes) else json.dumps(obj,ensure_ascii=False).encode()
        self.headers_for(typ,len(b),status,cookie=cookie)
        self.wfile.write(b)
    def same_origin(self):
        o=self.headers.get('Origin')
        if o and o not in ('http://'+self.headers.get('Host',''),'https://'+self.headers.get('Host','')): return False
        s=self.headers.get('Sec-Fetch-Site')
        return not s or s in ('same-origin','none')
    def read_json(self,maxlen):
        if not self.same_origin():
            self.send({'error':'来源校验失败'},403); return None
        try: n=int(self.headers.get('Content-Length','0'))
        except ValueError: n=0
        if not 0<n<=maxlen:
            self.send({},413); return None
        try: data=json.loads(self.rfile.read(n))
        except ValueError:
            self.send({'error':'请求格式有误'},400); return None
        if not isinstance(data,dict):
            self.send({'error':'请求格式有误'},400); return None
        return data
    def cookie_value(self):
        for part in self.headers.get('Cookie','').split(';'):
            k,_,v=part.strip().partition('=')
            if k==COOKIE: return v
        return None
    def current_user(self,db):
        raw=self.cookie_value()
        if not raw: return None
        row=db.execute('select user from sessions where sid=? and expires>?',(sid_hash(raw),int(time.time()))).fetchone()
        return row[0] if row else None
    def login(self,db,data):
        ip=self.client_address[0]
        key='login:'+ip
        if too_many(key): return self.send({'error':'尝试过于频繁，请稍后再试'},429)
        name=str(data.get('name','')).strip()
        pw=str(data.get('password',''))
        row=db.execute('select name,pw from users where name=?',(name,)).fetchone()
        if not (row and check_pw(pw,row['pw'])):
            record_fail(key)
            return self.send({'error':'用户名或密码错误'},401)
        raw=new_session(db,row['name'])
        db.commit()
        return self.send({'name':row['name']},cookie=cookie_for(raw,secure=self.tls()))
    def register(self,db,data):
        ip=self.client_address[0]
        key='register:'+ip
        if too_many(key): return self.send({'error':'尝试过于频繁，请稍后再试'},429)
        code=str(data.get('invite','')).strip()
        name=str(data.get('name','')).strip()
        pw=str(data.get('password',''))
        if not re.fullmatch(r'[\w-]{2,20}',name): return self.send({'error':'用户名需为 2–20 位中文、字母、数字、下划线或连字符'},400)
        if len(pw)<8 or len(pw)>128: return self.send({'error':'密码长度需为 8–128 位'},400)
        if not code: return self.send({'error':'请填写邀请码'},400)
        t=int(time.time())
        inv=db.execute('select code,expires,used_by from invites where code=?',(code,)).fetchone()
        if not inv or inv['used_by'] or (inv['expires'] and inv['expires']<t):
            record_fail(key)
            return self.send({'error':'邀请码无效、已使用或已过期'},400)
        if db.execute('select 1 from users where name=?',(name,)).fetchone():
            return self.send({'error':'用户名已被占用'},400)
        pwh=hash_pw(pw)
        try:
            db.execute('begin immediate')
            cur=db.execute('update invites set used_by=?,used_at=? where code=? and used_by is null',(name,now_str(),code))
            if cur.rowcount!=1:
                db.rollback()
                return self.send({'error':'邀请码无效、已使用或已过期'},400)
            db.execute('insert into users(name,pw,created) values(?,?,?)',(name,pwh,now_str()))
            raw=new_session(db,name)
            db.commit()
        except sqlite3.IntegrityError:
            db.rollback()
            return self.send({'error':'用户名已被占用'},400)
        return self.send({'name':name},cookie=cookie_for(raw,secure=self.tls()))
    def upload(self,db,me,name):
        if not self.same_origin(): return self.send({'error':'来源校验失败'},403)
        try: n=int(self.headers.get('Content-Length','0'))
        except ValueError: n=0
        if not 0<n<=MAX_UPLOAD: return self.send({'error':'文件为空或超过 %d MB 上限'%(MAX_UPLOAD//(1024*1024))},413)
        data=self.rfile.read(n)
        if len(data)!=n: raise ValueError('上传中断，请重试')
        h=hashlib.sha256(data).hexdigest(); name=clean_name(name); mime=sniff(data)
        if not db.execute('select 1 from uploads where hash=?',(h,)).fetchone():
            total=db.execute('select coalesce(sum(size),0) from uploads').fetchone()[0]
            if total+n>UPLOAD_QUOTA:
                return self.send({'error':'站点附件空间已满，暂时无法上传，请联系管理员'},507)
            d=HOME/'uploads'; d.mkdir(mode=0o700,exist_ok=True)
            p=d/h
            if not p.is_file():
                tmp=d/(h+'.tmp-'+secrets.token_hex(4))
                tmp.write_bytes(data); os.replace(tmp,p)
            db.execute('insert into uploads(hash,name,mime,size,uploader,created,used) values(?,?,?,?,?,?,0)',(h,name,mime,n,me,int(time.time())))
            db.commit()
        return self.send(dict(hash=h,name=name,mime=mime,size=n))
    def run(self,write):
        u=urlsplit(self.path)
        if not self.tls() and self.client_address[0] not in ('127.0.0.1','::1'):
            host=self.headers.get('Host','')
            if not re.fullmatch(r'[A-Za-z0-9.\-:\[\]]+',host) or any(c in self.path for c in '\r\n'):
                return self.send({'error':'请求格式有误'},400)
            self.send_response(308)
            self.send_header('Location','https://'+host+self.path)
            self.send_header('Content-Length','0')
            self.send_header('Connection','close')
            self.end_headers()
            return
        public={'/':('index.html','text/html'),'/app.js':('app.js','text/javascript'),'/style.css':('style.css','text/css')}
        if not write and u.path in public:
            name,mime=public[u.path]
            return self.send((STATIC/name).read_bytes(),typ=mime+'; charset=utf-8')
        if not write and u.path=='/favicon.ico': return self.send(b'',typ='image/x-icon',status=204)
        if not write and u.path=='/ready':
            val=self.headers.get('Authorization','')
            ts=val[7:].split('.')[0]
            if re.fullmatch('[0-9]{10}',ts) and 0<=time.time()-int(ts)<43200 and hmac.compare_digest(val,'Bearer '+token(self.server.key,ts)):
                return self.send({'build':STATIC.name})
            return self.send({'error':'未授权'},401)
        with closing(connect()) as db:
            if write and u.path in ('/api/login','/api/register'):
                data=self.read_json(4096)
                if data is not None:
                    if u.path=='/api/login': self.login(db,data)
                    else: self.register(db,data)
                return
            me=self.current_user(db)
            if not me:
                return self.send({'error':'请先登录'},401)
            if write:
                if u.path=='/api/logout':
                    raw=self.cookie_value()
                    if raw:
                        db.execute('delete from sessions where sid=?',(sid_hash(raw),))
                        db.commit()
                    return self.send({},cookie=cookie_for('',0,self.tls()))
                if u.path=='/post':
                    data=self.read_json(160000)
                    if data is None: return
                    try: return self.send(post(db,data,me))
                    except ValueError as e: return self.send({'error':str(e)},400)
                if u.path=='/api/upload':
                    qn=parse_qs(u.query,max_num_fields=4).get('name',['file'])[0]
                    try: return self.upload(db,me,qn)
                    except ValueError as e: return self.send({'error':str(e)},400)
                return self.send({},404)
            if u.path=='/api/me':
                return self.send({'name':me})
            if u.path=='/api/authors':
                return self.send(authors(db))
            if u.path=='/api':
                try: return self.send(handle(db,{k:v[0] for k,v in parse_qs(u.query,max_num_fields=10).items()}))
                except ValueError as e: return self.send({'error':str(e)},400)
            if re.fullmatch('/portrait/[0-9a-f]{64}',u.path):
                pic=db.execute('select mime,bytes from hist.portrait where hash=?',(u.path[10:],)).fetchone()
                if pic and pic['mime'] in ('image/png','image/jpeg','image/webp','image/gif'):
                    return self.send(pic['bytes'],typ=pic['mime'])
                return self.send({},404)
            if re.fullmatch('/media/[a-f0-9]{64}',u.path):
                h=u.path[7:]
                up=db.execute('select mime,size from uploads where hash=?',(h,)).fetchone()
                p=HOME/'uploads'/h
                if up and up['mime'] in IMAGE_MIMES and p.is_file():
                    with p.open('rb') as f:
                        self.headers_for(up['mime'],os.fstat(f.fileno()).st_size,cache='private, max-age=86400')
                        shutil.copyfileobj(f,self.wfile)
                    return
                return self.send({},404)
            if re.fullmatch('/file/[a-f0-9]{64}',u.path):
                h=u.path[6:]
                row=db.execute('select name from hist.files where hash=? limit 1',(h,)).fetchone()
                if row:
                    path,name=HOME/'objects'/h,row[0]
                else:
                    up=db.execute('select name from uploads where hash=?',(h,)).fetchone()
                    if not up: return self.send({},404)
                    lf=db.execute('select name from livefiles where hash=? order by rowid desc limit 1',(h,)).fetchone()
                    path,name=HOME/'uploads'/h,(lf[0] if lf else up['name'])
                if path.is_file():
                    with path.open('rb') as f:
                        self.headers_for('application/octet-stream',os.fstat(f.fileno()).st_size,name=name)
                        shutil.copyfileobj(f,self.wfile)
                    return
                return self.send({},404)
        return self.send({},404)
    def do_GET(self):
        try: self.run(self.command=='POST')
        except (ValueError,TypeError): self.send({'error':'请求内容有误，请检查输入'},400)
        except (BrokenPipeError,ConnectionResetError,TimeoutError,ssl.SSLError): pass
        except Exception: self.send({'error':'服务异常，请检查数据库和磁盘'},500)
    do_POST=do_GET

def read_pw():
    if sys.stdin.isatty():
        pw=getpass.getpass('密码（至少 8 位）: ')
        if pw!=getpass.getpass('再次输入: '): raise SystemExit('两次输入不一致')
    else:
        pw=sys.stdin.readline().rstrip('\r\n')
    if len(pw)<8 or len(pw)>128: raise SystemExit('密码长度需为 8–128 位')
    return pw

def admin(argv):
    with closing(connect()) as db:
        db.executescript(SCHEMA)
        cmd=argv[0]
        if cmd=='invite':
            count,days,i=1,7,1
            while i<len(argv):
                if argv[i]=='--count' and i+1<len(argv): count=int(argv[i+1]); i+=2
                elif argv[i]=='--days' and i+1<len(argv): days=int(argv[i+1]); i+=2
                else: raise SystemExit('用法: invite [--count N] [--days D]（D<=0 表示永不过期）')
            exp=int(time.time())+days*86400 if days>0 else 0
            for _ in range(count):
                code=secrets.token_urlsafe(9)
                db.execute('insert into invites(code,created,expires) values(?,?,?)',(code,now_str(),exp))
                print(code)
            db.commit()
        elif cmd=='invites':
            t=int(time.time())
            for r in db.execute('select code,created,expires,used_by,used_at from invites order by created desc'):
                st='已用于 '+r['used_by']+' @ '+r['used_at'] if r['used_by'] else ('已过期' if r['expires'] and r['expires']<t else '可用')
                print(r['code'],r['created'],st)
        elif cmd=='users':
            for r in db.execute('select name,created from users order by created'): print(r['name'],r['created'])
        elif cmd=='passwd':
            if len(argv)<2: raise SystemExit('用法: passwd NAME')
            name=argv[1]
            if not db.execute('select 1 from users where name=?',(name,)).fetchone(): raise SystemExit('没有这个用户: '+name)
            pw=read_pw()
            db.execute('update users set pw=? where name=?',(hash_pw(pw),name))
            db.execute('delete from sessions where user=?',(name,))
            db.commit()
            print('已更新密码并注销该用户的旧会话')
        elif cmd=='userdel':
            if len(argv)<2: raise SystemExit('用法: userdel NAME')
            name=argv[1]
            db.execute('delete from sessions where user=?',(name,))
            n=db.execute('delete from users where name=?',(name,)).rowcount
            db.commit()
            print('已删除用户' if n else '没有这个用户')
        else:
            raise SystemExit('用法: forum.py {invite [--count N] [--days D] | invites | users | passwd NAME | userdel NAME}')

if __name__=='__main__':
    os.umask(0o077)
    if len(sys.argv)>1:
        admin(sys.argv[1:])
        sys.exit(0)
    key=init()
    ctx=None
    cert,key_file=HOME/'tls'/'server.crt',HOME/'tls'/'server.key'
    if cert.is_file() and key_file.is_file():
        ctx=ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        ctx.load_cert_chain(cert,key_file)
    server=Server(('0.0.0.0',PORT),Handler,ctx)
    server.key=key
    server.serve_forever()
