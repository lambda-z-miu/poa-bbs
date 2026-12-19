"""Windows / Linux client. Keep SSH credentials in OpenSSH."""
import argparse,contextlib,http.client,json,os,shutil,socket,subprocess,sys,tempfile,time,webbrowser
from pathlib import Path
from prepare import prepare,sha
HERE=Path(__file__).resolve().parent
DEFAULT=Path.home()/'Documents/Codex/2026-12-16/new-chat/poa-archive'
TARGET='ubuntu@10.129.241.110'

def send(proc,record):
    proc.stdin.write((json.dumps(record)+'\n').encode())
    proc.stdin.flush()
def recv(proc):
    while True:
        line=proc.stdout.readline()
        if not line: raise RuntimeError('SSH 连接关闭，请检查 VPN、主机指纹、密钥及服务器 Python 版本。')
        if not line.startswith(b'POA '): continue
        obj=json.loads(line[4:])
        if 'error' in obj: raise RuntimeError('服务器返回 '+obj['error'])
        return obj
def push(proc,path):
    with path.open('rb') as f: shutil.copyfileobj(f,proc.stdin,1024**2)
def transfer(proc,db,info,batches):
    files={name:HERE/'site'/name for name in ['forum.py','app.js','index.html','style.css']}
    files['archive.db']=db
    send(proc,dict(counts=info['counts'],files={k:[p.stat().st_size,sha(p)] for k,p in files.items()},objects={k:p.stat().st_size for k,p in batches.items()}))
    plan=recv(proc)
    print('需上传 %.1f MiB，远端可用 %.1f MiB'%(plan['bytes']/1024**2,plan['free']/1024**2))
    for i,h in enumerate(plan['missing']):
        push(proc,batches[h])
        if (i+1)%100==0: print('已发送附件',i+1,'/',len(plan['missing']))
    for name in sorted(files): push(proc,files[name])
    proc.stdin.flush()
    r=recv(proc)
    print('远端校验通过，主题 / 可见帖子 / 精华',r['verified'],'，附件对象',r['objects'])
def run(args,db,info,batches):
    key=args.key.expanduser().resolve()
    if not key.is_file(): raise ValueError('找不到本机私钥 '+str(key))
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        local=sock.getsockname()[1]
    cmd=['ssh','-T','-o','IdentitiesOnly=yes','-o','ForwardAgent=no','-o','ExitOnForwardFailure=yes','-o','ConnectTimeout=12','-o','StrictHostKeyChecking=ask','-o','ServerAliveInterval=25','-i',str(key),'-L',f'127.0.0.1:{local}:127.0.0.1:18761',TARGET,
        """python3 -I -u -c 'import sys;exec(sys.stdin.buffer.read(int(sys.stdin.buffer.readline())))'"""]
    print('连接',TARGET,'，请在本机 OpenSSH 提示时输入密钥口令。')
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    try:
        code=(HERE/'remote.py').read_bytes()
        proc.stdin.write(str(len(code)).encode()+b'\n'+code)
        proc.stdin.flush()
        hello=recv(proc)
        print('用户级 systemd' if hello['managed'] else '当前 SSH 会话内运行，退出后数据保留')
        send(proc,dict(mode=args.mode))
        if args.mode=='deploy': transfer(proc,db,info,batches)
        answer=recv(proc)
        c=http.client.HTTPConnection('127.0.0.1',local,timeout=10)
        c.request('GET','/ready',headers={'Authorization':'Bearer '+answer['token']})
        res=c.getresponse()
        if res.status!=200 or json.loads(res.read())!={'build':answer['build']}: raise RuntimeError('隧道复核失败')
        c.close()
        print('站点就绪，已核对 SSH 隧道和服务版本。')
        url='http://127.0.0.1:'+str(local)+'/#auth='+answer['token']
        if not webbrowser.open(url): print('自动打开失败，请在本机浏览器手动打开以下临时链接，不要分享：\n'+url)
        input('本窗口保持连接，按 Enter 关闭隧道。下次双击 Open.cmd 访问。')
    finally:
        with contextlib.suppress(OSError): proc.stdin.close()
        try: proc.wait(timeout=6)
        except subprocess.TimeoutExpired: proc.terminate()
        proc.stdout.close()

def main():
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=['deploy','open','rollback','check'])
    p.add_argument('source',nargs='?',type=Path,default=DEFAULT)
    p.add_argument('--key',type=Path,default=Path.home()/'.ssh/id_ed25519')
    p.add_argument('--allow-partial',action='store_true')
    args=p.parse_args()
    report=HERE/'check-local.json'
    with tempfile.TemporaryDirectory() as tmp:
        db=Path(tmp)/'archive.db'
        info=batches=None
        if args.mode in ('check','deploy'):
            print('只读核验并准备导入，目录',args.source)
            info,batches=prepare(args.source,db,report)
            print('主题 / 可见帖 / 精华',info['counts'],'已核验附件',len(batches),'暂不可用的引用资源',info['unavailable_keys'])
            print('本机报告',report)
            av=info['avatars']
            print('可显示头像的来源 ID / 帖子 / 精华',av['distinct_ids_with_image'],av['posts_with_image'],av['docs_with_image'])
            b=info['phase1b']
            print('1B 待处理 / 失败 / 站外',b['pending'],b['failed'],b['excluded'])
            if args.mode=='check': return
            if b['pending'] or b['failed']:
                if not args.allow_partial:raise ValueError('1B 有缺件。仅在接受内部预览缺件时用 --allow-partial')
                print('按已确认的部分归档模式部署，未下载项显示待补。')
        run(args,db,info,batches)
if __name__=='__main__':
    try: main()
    except KeyboardInterrupt: sys.exit(130)
    except Exception as exc:
        print('未完成：',exc)
        sys.exit(1)
