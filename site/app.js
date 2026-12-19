'use strict';
const $=s=>document.querySelector(s),list=$('#list'),dialog=$('dialog'),gate=$('#gate'),app=$('#app');
let me=null,mapData={};
try{mapData=JSON.parse($('#poa-data').textContent)}catch(e){}
const VEN=mapData.venues||[],LOGS=mapData.logs||{},VBY={},ZONE={};
for(const v of VEN)VBY[v.name]=v;
for(const z of mapData.zones||[])ZONE[z.name]=z;
function el(parent,tag,s,cls){
 const e=document.createElement(tag);e.textContent=s||'';if(cls)e.className=cls;parent.append(e);return e
}
function link(parent,s,url,cls){const a=el(parent,'a',s,cls);a.href=url;return a}
async function req(url,data){
 const res=await fetch(url,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{});
 let j={};try{j=await res.json()}catch{}
 if(!res.ok){const e=Error(j.error||'请求未成功');e.status=res.status;throw e}
 return j
}
function setUser(name){me=name;$('#who').textContent=name;$('#signer').textContent=name}
function showGate(){
 gate.hidden=false;app.hidden=true;$('#account').hidden=true;
 if(dialog.open)dialog.close();
 MS.sel.clear();MS.zone='';MS.authors=null;
 list.replaceChildren();urls.splice(0).forEach(URL.revokeObjectURL);$('#status').textContent='';
}
function showApp(){gate.hidden=true;app.hidden=false;$('#account').hidden=false}
function tab(login){
 $('#tabLogin').classList.toggle('active',login);$('#tabRegister').classList.toggle('active',!login);
 $('#loginForm').hidden=!login;$('#registerForm').hidden=login;
}
$('#tabLogin').onclick=()=>tab(true);$('#tabRegister').onclick=()=>tab(false);
$('#loginForm').onsubmit=async e=>{
 e.preventDefault();const b=$('#loginForm button');b.disabled=true;$('#loginErr').textContent='';
 try{
  const r=await req('/api/login',{name:$('#loginName').value.trim(),password:$('#loginPw').value});
  $('#loginPw').value='';setUser(r.name);showApp();render();
 }catch(err){$('#loginErr').textContent=err.message}finally{b.disabled=false}
};
$('#registerForm').onsubmit=async e=>{
 e.preventDefault();const b=$('#registerForm button');b.disabled=true;$('#regErr').textContent='';
 try{
  const r=await req('/api/register',{invite:$('#regCode').value.trim(),name:$('#regName').value.trim(),password:$('#regPw').value});
  $('#regCode').value='';$('#regPw').value='';setUser(r.name);showApp();render();
 }catch(err){$('#regErr').textContent=err.message}finally{b.disabled=false}
};
$('#logout').onclick=async()=>{
 try{await req('/api/logout',{})}catch{}
 setUser('');showGate();
};
/* ---------- 富文本正文：加粗 / 引用 / 文内图片 / 附件 ---------- */
const RICH_IMG=/^image\/(png|jpeg|gif|webp|bmp)$/;
function richEscT(s){return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')}
function richEscA(s){return richEscT(s).replace(/"/g,'&quot;')}
function richUnesc(s){return s.replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&quot;/g,'"').replace(/&#x27;/g,"'").replace(/&amp;/g,'&')}
function renderRichInto(box,html){
 box.replaceChildren();
 const st=[{el:box,tag:''}],top=()=>st[st.length-1].el;
 const re=/<(\/?)([a-z]+)([^<>]*)>|([^<]+)|(<)/g;let m;
 while((m=re.exec(html))){
  if(m[4]!==undefined){top().append(richUnesc(m[4]));continue}
  if(m[5]){top().append('<');continue}
  const close=m[1]==='/',tag=m[2],attrs=m[3]||'';
  if(tag==='br'){if(!close)top().append(document.createElement('br'));continue}
  if(tag==='img'){
   if(close)continue;
   const hm=/data-h="([a-f0-9]{64})"/.exec(attrs);if(!hm)continue;
   const nm=/data-n="([^"]*)"/.exec(attrs);
   const img=document.createElement('img');img.loading='lazy';img.src='/media/'+hm[1];img.alt=nm?richUnesc(nm[1]):'图片';top().append(img);continue
  }
  if(tag==='b'||tag==='blockquote'||tag==='div'){
   if(close){for(let i=st.length-1;i>0;i--)if(st[i].tag===tag){st.length=i;break}}
   else{const e=document.createElement(tag);top().append(e);st.push({el:e,tag})}
  }
 }
}
function richText(html){return richUnesc(html.replace(/<img [^>]*>/g,'').replace(/<[^>]+>/g,'')).trim()}
function serializeEditor(root){
 const inlineOf=(node,inB)=>{
  let o='';
  for(const ch of node.childNodes){
   if(ch.nodeType===3)o+=richEscT(ch.data);
   else if(ch.nodeType===1){
    const t=ch.tagName;
    if(t==='B'||t==='STRONG'){const inner=inlineOf(ch,true);if(inner&&inner!=='<br>')o+=inB?inner:'<b>'+inner+'</b>'}
    else if(t==='IMG'){const h=ch.getAttribute('data-h')||'';if(/^[a-f0-9]{64}$/.test(h))o+='<img data-h="'+h+'" data-n="'+richEscA(ch.getAttribute('data-n')||'图片')+'">'}
    else if(t==='BR')o+='<br>';
    else if(t==='DIV'||t==='P'||t==='BLOCKQUOTE')o+='<br>'+inlineOf(ch,inB);
    else o+=inlineOf(ch,inB);
   }
  }
  return o
 };
 const linesOf=bq=>{
  const lines=[];let line='',open=false;
  const fl=()=>{if(open){lines.push(line);line='';open=false}};
  for(const ch of bq.childNodes){
   if(ch.nodeType===1&&(ch.tagName==='DIV'||ch.tagName==='P')){fl();lines.push(inlineOf(ch,false))}
   else if(ch.nodeType===1){line+=inlineOf({childNodes:[ch]},false);open=true}
   else if(ch.nodeType===3&&ch.data){line+=richEscT(ch.data);open=true}
  }
  if(open||!lines.length)fl();
  return lines
 };
 const blocks=[],flush=(q,html)=>{blocks.push({q,html})};
 let cur=null;
 for(const ch of root.childNodes){
  if(ch.nodeType===3){if(ch.data)cur=(cur||'')+richEscT(ch.data);continue}
  if(ch.nodeType!==1)continue;
  const t=ch.tagName;
  if(t==='BLOCKQUOTE'){cur=null;for(const l of linesOf(ch))flush(1,l);continue}
  if(t==='DIV'||t==='P'){cur=null;flush(0,inlineOf(ch,false));continue}
  if(t==='BR'){cur=null;flush(0,'');continue}
  cur=(cur||'')+inlineOf({childNodes:[ch]},false);
 }
 if(cur!==null)flush(0,cur);
 while(blocks.length&&!blocks[blocks.length-1].q&&!blocks[blocks.length-1].html)blocks.pop();
 while(blocks.length&&!blocks[0].q&&!blocks[0].html)blocks.shift();
 let res='';
 for(let i=0;i<blocks.length;){
  if(blocks[i].q){
   let s='<blockquote>';
   while(i<blocks.length&&blocks[i].q){s+='<div>'+(blocks[i].html||'<br>')+'</div>';i++}
   res+=s+'</blockquote>'
  }else{res+='<div>'+(blocks[i].html||'<br>')+'</div>';i++}
 }
 return res
}
const editor=$('#editor');
const C={atts:[],mode:'split',gen:0,imgRange:null};
const fmtSize=n=>n<1024?n+' B':n<1048576?(n/1024).toFixed(1)+' KB':(n/1048576).toFixed(1)+' MB';
function inEditor(n){return !!n&&(n===editor||editor.contains(n))}
function editorRange(){
 const s=getSelection();
 if(s.rangeCount){const r=s.getRangeAt(0);if(inEditor(r.startContainer)&&inEditor(r.endContainer))return r}
 return null
}
function ensureLine(){
 if(editor.querySelector('div,p'))return;
 const d=document.createElement('div');
 while(editor.firstChild)d.append(editor.firstChild);
 if(!d.firstChild)d.append(document.createElement('br'));
 editor.append(d);
}
function firstLine(){ensureLine();return editor.querySelector('div,p')}
function fallbackRange(){
 let l=editor.lastElementChild;
 if(l&&l.tagName==='BLOCKQUOTE')l=l.lastElementChild;
 if(!l||(l.tagName!=='DIV'&&l.tagName!=='P')){ensureLine();l=firstLine()}
 const r=document.createRange();r.selectNodeContents(l);r.collapse(false);return r
}
function restoreRange(r){
 editor.focus();const s=getSelection();s.removeAllRanges();
 if(r&&inEditor(r.startContainer)){try{s.addRange(r.cloneRange());return}catch(err){}}
 s.addRange(fallbackRange());
}
function lineAt(node){
 let e=node&&node.nodeType===1?node:node&&node.parentElement;
 if(!e||!inEditor(e))return null;
 while(e&&e!==editor&&e.parentElement&&inEditor(e.parentElement)){
  const p=e.parentElement;
  if(p===editor)return (e.tagName==='DIV'||e.tagName==='P')?e:null;
  if(p.parentElement===editor&&p.tagName==='BLOCKQUOTE')return (e.tagName==='DIV'||e.tagName==='P')?e:null;
  e=p;
 }
 return null
}
function selInLine(line){
 const s=getSelection();if(!s.rangeCount||!line)return null;
 const r=s.getRangeAt(0);
 const path=n=>{const p=[];let x=n;while(x&&x!==line){if(!x.parentNode)return null;p.unshift([...x.parentNode.childNodes].indexOf(x));x=x.parentNode}return x===line?p:null};
 const sp=path(r.startContainer),ep=path(r.endContainer);
 return sp&&ep?{sp,so:r.startOffset,ep,eo:r.endOffset}:null
}
function applySelInLine(line,sv){
 if(!sv||!line||!line.isConnected)return;
 const res=p=>{let x=line;for(const i of p){if(!x||!x.childNodes[i])return null;x=x.childNodes[i]}return x};
 const a=res(sv.sp),b=res(sv.ep);if(!a||!b)return;
 try{const r=document.createRange();r.setStart(a,sv.so);r.setEnd(b,sv.eo);const s=getSelection();s.removeAllRanges();s.addRange(r)}catch(err){}
}
function quoteLine(line){
 const bq=document.createElement('blockquote');
 line.replaceWith(bq);bq.append(line);
 const prev=bq.previousElementSibling,next=bq.nextElementSibling;
 if(prev&&prev.tagName==='BLOCKQUOTE'){while(bq.firstChild)prev.append(bq.firstChild);bq.remove()}
 else if(next&&next.tagName==='BLOCKQUOTE'){while(next.firstChild)bq.append(next.firstChild);next.remove()}
}
function unquoteLine(line){
 const bq=line.parentElement;
 if(!bq||bq.tagName!=='BLOCKQUOTE')return;
 const kids=[...bq.children],idx=kids.indexOf(line);
 const frag=document.createDocumentFragment();
 const before=kids.slice(0,idx),after=kids.slice(idx+1);
 if(before.length){const b=document.createElement('blockquote');before.forEach(x=>b.append(x));frag.append(b)}
 frag.append(line);
 if(after.length){const b=document.createElement('blockquote');after.forEach(x=>b.append(x));frag.append(b)}
 bq.replaceWith(frag);
}
function doBold(){
 editor.focus();
 if(!editorRange()){const l=firstLine(),rr=document.createRange();rr.selectNodeContents(l);const s=getSelection();s.removeAllRanges();s.addRange(rr)}
 document.execCommand('styleWithCSS',false,false);
 document.execCommand('bold');
 onEditorChange();
}
function toggleQuote(){
 editor.focus();
 let r=editorRange();
 if(!r){const rr=document.createRange();rr.selectNodeContents(firstLine());const s=getSelection();s.removeAllRanges();s.addRange(rr);r=rr}
 const targets=[];
 if(r.collapsed){ensureLine();const l=lineAt(r.startContainer);if(l)targets.push(l)}
 else{
  for(const ch of [...editor.children]){
   if(!r.intersectsNode(ch))continue;
   if(ch.tagName==='BLOCKQUOTE'){for(const l of [...ch.children])if((l.tagName==='DIV'||l.tagName==='P')&&r.intersectsNode(l))targets.push(l)}
   else if(ch.tagName==='DIV'||ch.tagName==='P')targets.push(ch);
  }
 }
 if(!targets.length){const l=lineAt(r.startContainer)||firstLine();targets.push(l)}
 const uniq=[...new Set(targets)];
 const sv=uniq.length===1?selInLine(uniq[0]):null;
 if(uniq.every(l=>l.parentElement&&l.parentElement.tagName==='BLOCKQUOTE'))uniq.forEach(unquoteLine);
 else uniq.forEach(l=>{if(!(l.parentElement&&l.parentElement.tagName==='BLOCKQUOTE'))quoteLine(l)});
 if(uniq.length===1){
  if(sv)applySelInLine(uniq[0],sv);
  else{const rr=document.createRange();rr.selectNodeContents(uniq[0]);rr.collapse(false);const s=getSelection();s.removeAllRanges();s.addRange(rr)}
 }
 onEditorChange();
}
function insertImage(hash,name,range){
 restoreRange(range);
 const s=getSelection();let r=s.getRangeAt(0);
 ensureLine();
 let l=lineAt(r.startContainer);
 if(!l&&r.startContainer===editor&&r.startOffset<editor.childNodes.length){
  const n=editor.childNodes[r.startOffset];
  if(n&&n.nodeType===1&&(n.tagName==='DIV'||n.tagName==='P'))l=n;
 }
 if(!l){
  const fr=fallbackRange();s.removeAllRanges();s.addRange(fr);r=fr;l=lineAt(r.startContainer);
 }
 if(!l){
  const d=document.createElement('div');editor.append(d);
  r=document.createRange();r.setStart(d,0);r.collapse(true);s.removeAllRanges();s.addRange(r);l=d;
 }
 if(l.childNodes.length===1&&l.firstChild.nodeName==='BR')l.firstChild.remove();
 if(!r.collapsed)r.deleteContents();
 const img=document.createElement('img');
 img.className='cimg';img.setAttribute('data-h',hash);img.setAttribute('data-n',name);img.src='/media/'+hash;img.alt=name;
 img.contentEditable='false';img.title=name+'（点击可选中，按 Delete 删除）';
 r.insertNode(img);
 const after=document.createRange();after.setStartAfter(img);after.collapse(true);
 s.removeAllRanges();s.addRange(after);
 onEditorChange();
 return after.cloneRange();
}
function syncPreview(){
 const html=serializeEditor(editor),box=$('#previewRich');
 const empty=!richText(html)&&html.indexOf('<img ')<0;
 editor.classList.toggle('empty',empty);
 if(empty){box.replaceChildren();el(box,'p','（正文预览会显示在这里）','muted');return}
 renderRichInto(box,html);
}
function onEditorChange(){syncPreview()}
function setMode(m){
 C.mode=m;$('#cbody').dataset.mode=m;
 $('#mEdit').classList.toggle('on',m==='edit');$('#mSplit').classList.toggle('on',m==='split');$('#mPrev').classList.toggle('on',m==='prev');
}
function renderAtts(){
 const listEl=$('#attList');listEl.replaceChildren();
 $('#attHead').hidden=!C.atts.length;
 C.atts.forEach((a,i)=>{
  const chip=el(listEl,'span','','achip'+(a.uploading?' up':''));
  el(chip,'span',a.name+(a.uploading?'（上传中…）':' · '+fmtSize(a.size)));
  const x=el(chip,'button','×');x.type='button';x.title='移除附件';x.setAttribute('aria-label','移除附件 '+a.name);
  x.onclick=()=>{C.atts.splice(i,1);renderAtts()};
 });
 const pv=$('#previewAtt');pv.replaceChildren();
 const ready=C.atts.filter(a=>a.hash&&!a.uploading);
 if(ready.length){
  const box=el(pv,'div','','attPrev');
  for(const a of ready){const b=el(box,'button','下载　'+a.name,'file');b.type='button';b.onclick=()=>download(a,b)}
 }
}
const MAX_UP=10*1024*1024;
async function uploadFile(file){
 if(file.size>MAX_UP)throw Error('「'+(file.name||'文件')+'」超过 10 MB 上限，请压缩后再上传');
 let res;
 try{
  res=await fetch('/api/upload?name='+encodeURIComponent(file.name||'file'),{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:file});
 }catch(err){throw Error('上传失败：文件可能过大或网络中断，请重试')}
 let j={};try{j=await res.json()}catch(err){}
 if(!res.ok){const e=Error(j.error||'上传失败，请重试');e.status=res.status;throw e}
 return j
}
$('#bBold').onmousedown=e=>e.preventDefault();$('#bQuote').onmousedown=e=>e.preventDefault();$('#bImg').onmousedown=e=>e.preventDefault();
$('#bBold').onclick=doBold;$('#bQuote').onclick=toggleQuote;
$('#bImg').onclick=()=>{const r=editorRange();C.imgRange=r?r.cloneRange():null;$('#imgPick').click()};
$('#bAttach').onclick=()=>$('#attPick').click();
$('#mEdit').onclick=()=>setMode('edit');$('#mSplit').onclick=()=>setMode('split');$('#mPrev').onclick=()=>setMode('prev');
editor.addEventListener('keydown',e=>{
 if((e.ctrlKey||e.metaKey)&&!e.altKey&&e.key.toLowerCase()==='b'){e.preventDefault();doBold()}
});
editor.addEventListener('input',onEditorChange);
editor.addEventListener('paste',e=>{
 e.preventDefault();
 const t=((e.clipboardData||window.clipboardData).getData('text/plain')||'').replace(/\r\n?/g,'\n');
 if(t)document.execCommand('insertText',false,t);
 onEditorChange();
});
editor.addEventListener('click',e=>{
 if(e.target&&e.target.tagName==='IMG'){
  const r=document.createRange();r.selectNode(e.target);
  const s=getSelection();s.removeAllRanges();s.addRange(r);
 }
});
$('#imgPick').onchange=async e=>{
 const files=[...e.target.files];e.target.value='';if(!files.length)return;
 const gen=C.gen;let range=C.imgRange;
 for(const f of files){
  if(gen!==C.gen)return;
  $('#upStat').textContent='正在上传图片 '+f.name+' …';
  try{
   const r=await uploadFile(f);
   if(gen!==C.gen)return;
   if(!RICH_IMG.test(r.mime||''))throw Error('「'+f.name+'」不是可识别的图片（支持 PNG / JPEG / GIF / WebP / BMP）');
   range=insertImage(r.hash,r.name,range);
  }catch(err){if(gen===C.gen)$('#error').textContent=err.message}
 }
 if(gen===C.gen)$('#upStat').textContent='';
};
$('#attPick').onchange=async e=>{
 const files=[...e.target.files];e.target.value='';if(!files.length)return;
 const gen=C.gen;
 for(const f of files){
  if(gen!==C.gen)return;
  if(C.atts.length>=20){$('#error').textContent='附件最多 20 个';break}
  const ph={name:f.name||'file',size:f.size,uploading:true};C.atts.push(ph);renderAtts();
  $('#upStat').textContent='正在上传附件 '+ph.name+' …';
  try{
   const r=await uploadFile(f);
   if(gen!==C.gen)return;
   Object.assign(ph,{hash:r.hash,name:r.name,mime:r.mime,size:r.size,uploading:false});
  }catch(err){
   if(gen!==C.gen)return;
   const i=C.atts.indexOf(ph);if(i>=0)C.atts.splice(i,1);
   $('#error').textContent=err.message;
  }
  if(gen===C.gen)renderAtts();
 }
 if(gen===C.gen)$('#upStat').textContent='';
};
let seq=0,reply='';
function compose(tid=''){
 reply=tid;C.gen++;C.atts=[];C.imgRange=null;
 $('#compose').reset();$('#subject').hidden=!!tid;$('#subject').required=!tid;
 editor.replaceChildren();const d=document.createElement('div');d.append(document.createElement('br'));editor.append(d);
 $('#error').textContent='';$('#upStat').textContent='';$('h2').textContent=tid?'回复主题':'发起讨论';
 setMode('split');renderAtts();syncPreview();dialog.showModal();
 setTimeout(()=>{
  if(!dialog.open)return;
  editor.focus();const r=document.createRange();r.setStart(d,0);r.collapse(true);
  const s=getSelection();s.removeAllRanges();s.addRange(r);
 },0);
}
$('#new').onclick=()=>compose();$('#close').onclick=()=>dialog.close();
$('#compose').onsubmit=async e=>{
 e.preventDefault();
 if(C.atts.some(a=>a.uploading)){$('#error').textContent='附件仍在上传中，请稍候再发布';return}
 const html=serializeEditor(editor);
 if(!richText(html)&&html.indexOf('<img ')<0){$('#error').textContent='请填写正文';return}
 const b=$('#send');b.disabled=true;$('#error').textContent='';
 try{
  const files=C.atts.filter(a=>a.hash&&!a.uploading).map(a=>({hash:a.hash,name:a.name}));
  const r=await req('/post',{tid:reply,title:$('#subject').value,body:html,files});
  dialog.close();const h='#p?tid='+encodeURIComponent(r.tid);
  if(location.hash===h)await render();else location.hash=h;
 }catch(e){$('#error').textContent=e.message}finally{b.disabled=false}
};
function route(){return location.hash.slice(1).split('?')}
$('#search').onsubmit=e=>{e.preventDefault();location.hash=(route()[0]==='d'?'d':'p')+'?q='+encodeURIComponent($('#word').value.trim())};
async function download(f,b){
 b.disabled=true;
 try{
 const res=await fetch('/file/'+f.hash);
 if(!res.ok)throw Error('附件不可用，请重新登录后重试');
 const a=document.createElement('a');a.href=URL.createObjectURL(await res.blob());a.download=f.name;a.click();
 setTimeout(()=>URL.revokeObjectURL(a.href),30000);
 }catch(e){$('#status').textContent=e.message}finally{b.disabled=false}
}
const portraitLoads=new Map();
async function portrait(box,r){
 const name=r.author||'';
 const face=el(box,'div',Array.from(name.trim())[0]||'·','portrait');
 face.setAttribute('aria-hidden','true');
 if(!/^[a-f0-9]{64}$/.test(r.avatar||''))return;
 try{
  if(!portraitLoads.has(r.avatar))portraitLoads.set(r.avatar,fetch('/portrait/'+r.avatar).then(res=>{
   if(!res.ok)throw Error('unavailable');
   return res.blob()
  }));
  const blob=await portraitLoads.get(r.avatar);
  if(!face.isConnected)return;
  const img=document.createElement('img'),src=URL.createObjectURL(blob);
  img.alt='';
  img.onload=()=>{face.replaceChildren(img);URL.revokeObjectURL(src)};
  img.onerror=()=>URL.revokeObjectURL(src);
  face.title=r.avatar_source==='recent'?'后续补存的头像，可能与发帖时不同':'来自归档的头像，可能与发帖时不同';
  img.src=src;
 }catch(e){portraitLoads.delete(r.avatar)}
}
const IMG={png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',gif:'image/gif',bmp:'image/bmp',webp:'image/webp'};
const MEDIA={pdf:['pdf','application/pdf'],mp3:['audio','audio/mpeg'],m4a:['audio','audio/mp4'],mp4:['video','video/mp4'],mov:['video','video/quicktime']};
const TXT=new Set(['txt','gpx','kml']),urls=[];
function kindOf(name){
 const m=/\.([a-z0-9]+)$/i.exec(name),e=(m?m[1]:'').toLowerCase();
 if(IMG[e])return{kind:'img',mime:IMG[e]};
 if(MEDIA[e])return{kind:MEDIA[e][0],mime:MEDIA[e][1]};
 if(TXT.has(e))return{kind:'text'};
 return null
}
function attach(a,f){
 if(!f.hash){const b=el(a,'button','待补　'+f.name,'file');b.disabled=true;return}
 const info=kindOf(f.name);
 if(info){
  const box=el(a,'div','','previewBox');box.textContent='加载中…';
  const load=async()=>{
   try{
    const res=await fetch('/file/'+f.hash);
    if(!res.ok)throw Error();
    const buf=await res.arrayBuffer();
    box.textContent='';
    if(info.kind==='text'){const pre=el(box,'pre','','previewText');pre.textContent=new TextDecoder('utf-8').decode(buf);return}
    const url=URL.createObjectURL(new Blob([buf],{type:info.mime}));urls.push(url);
    let m;
    if(info.kind==='img'){m=el(box,'img','','previewImg');m.alt=f.name}
    else if(info.kind==='pdf'){m=el(box,'iframe','','previewPdf');m.title=f.name}
    else if(info.kind==='audio'){m=el(box,'audio','','previewAudio');m.controls=true}
    else{m=el(box,'video','','previewVideo');m.controls=true}
    m.src=url;
   }catch{box.textContent='';el(box,'span','附件加载失败，请重新登录后重试','previewErr')}
  };
  if('IntersectionObserver' in window){
   const io=new IntersectionObserver(es=>{if(es.some(e=>e.isIntersecting)){io.disconnect();load()}},{rootMargin:'300px'});
   io.observe(box);
  }else load();
 }
 const b=el(a,'button','下载　'+f.name,'file');b.onclick=()=>download(f,b);
}

/* ---------- 场地地图 ---------- */
const NS='http://www.w3.org/2000/svg';
const MS={zone:'',sel:new Set(),tr:{beijing:{k:1,x:0,y:0}},paint:()=>{},hash:'#m',authors:null,suppressClick:false};
const CNP=(()=>{const lon0=73.5,lat1=53.6,pad=10,w=760,c=Math.cos(35*Math.PI/180),s=(w-2*pad)/((135.1-lon0)*c);return{pad,s,c,lat1,w,h:Math.round((lat1-17.5)*s+2*pad)}})();
function cnProj(lon,lat){return [CNP.pad+(lon-73.5)*CNP.c*CNP.s,CNP.pad+(CNP.lat1-lat)*CNP.s]}
function bjView(){
 const bb=mapData.bbox||[115.42,39.44,117.52,41.07],pad=16,w=720;
 const c=Math.cos(40.2*Math.PI/180),s=(w-2*pad)/((bb[2]-bb[0])*c);
 return {bb,pad,s,c,w,h:Math.round((bb[3]-bb[1])*s+2*pad)};
}
function bjProj(P,lon,lat){return [P.pad+(lon-P.bb[0])*P.c*P.s,P.pad+(P.bb[3]-lat)*P.s]}
function sv(tag,attrs,parent){
 const e=document.createElementNS(NS,tag);for(const k in attrs)e.setAttribute(k,attrs[k]);if(parent)parent.append(e);return e
}
function ringD(rings,proj,nd){
 let d='';
 for(const r of rings){
  for(let i=0;i<r.length;i++){const q=proj(r[i][0],r[i][1]);d+=(i?'L':'M')+q[0].toFixed(nd)+','+q[1].toFixed(nd)}
  d+='Z';
 }
 return d
}
function toggleLock(name){if(MS.sel.has(name))MS.sel.delete(name);else MS.sel.add(name);MS.paint()}
function clearLock(){MS.sel.clear();MS.paint()}
function drawLocked(slot){
 slot.replaceChildren();
 if(!MS.sel.size)return;
 const posts=new Map();
 for(const name of MS.sel){
  const v=VBY[name];if(!v)continue;
  for(const pid of v.posts){let a=posts.get(pid);if(!a)posts.set(pid,a=[]);a.push(name)}
 }
 const key=pid=>{const L=LOGS[pid];return L?L[3]+'|'+L[0]:''};
 const order=[...posts.keys()].sort((a,b)=>key(b).localeCompare(key(a)));
 const box=el(slot,'div','','locked');
 const head=el(box,'div','','lockHead');
 el(head,'strong',`已锁定 ${MS.sel.size} 个场地 · ${order.length} 篇队记`);
 const clr=el(head,'button','清除','mini');clr.type='button';clr.onclick=clearLock;
 if(!order.length)el(box,'p','所选场地暂无关联队记。','muted');
 else{
  const tags=el(box,'div','','lockTags');
  for(const n of MS.sel){const t=el(tags,'button',n+' ×','lockTag');t.type='button';t.title='取消锁定 '+n;t.onclick=()=>toggleLock(n)}
 }
 for(const pid of order){
  const L=LOGS[pid];if(!L)continue;
  const a=link(box,'','#p?tid='+encodeURIComponent(L[0])+'&from=m','postItem');
  const line=el(a,'div','','piTitle');el(line,'span',L[1]||'无标题');
  const vs=posts.get(pid);if(vs&&vs.length)el(line,'em',vs.length>1?vs.length+' 个场地':vs[0]);
  el(a,'small',[L[2]||'原帖未署名',L[3]].filter(Boolean).join('　·　'));
 }
}
function venueList(parent,vs,reg){
 const box=el(parent,'div','','vlist');
 for(const v of [...vs].sort((a,b)=>b.posts.length-a.posts.length)){
  const b=el(box,'button','','vItem'+(MS.sel.has(v.name)?' on':''));b.type='button';
  el(b,'span',v.name);el(b,'i',v.posts.length+' 篇');
  if(v.zone==='京冀交界')el(b,'u','京冀');
  b.title=v.note||v.name;
  b.onclick=()=>toggleLock(v.name);
  if(reg)reg.set(v.name,b);
 }
 return box
}
function buildChina(stage,side){
 const svg=sv('svg',{viewBox:`0 0 ${CNP.w} ${CNP.h}`,'class':'mapSvg','role':'img','aria-label':'全国场地分布图'},stage);
 const paths=[],labels=[];
 for(const p of mapData.provinces||[]){
  const z=ZONE[p.name];
  const path=sv('path',{d:ringD(p.rings,cnProj,1),'class':'pv'+(z?' has':''),'data-name':p.name},svg);
  const t=sv('title',{},path);t.textContent=z?`${p.name}：${z.n} 篇队记 · ${z.venues+z.nodes} 个场地（点击查看）`:p.name;
  path.onclick=()=>{if(p.name==='北京'){location.hash='#m?view=bj'}else{MS.zone=MS.zone===p.name?'':p.name;render()}};
  paths.push(path);
  if(p.name!=='北京'&&z)labels.push([p,z]);
 }
 for(const [p,z] of labels){
  const [x,y]=cnProj(p.center[0],p.center[1]);
  const tx=sv('text',{x:x.toFixed(1),y:y.toFixed(1),'class':'pvLabel'},svg);tx.textContent=p.name+' '+z.n;
 }
 const bz=ZONE['北京'];
 if(bz){
  const [bx,by]=cnProj(116.40,39.90),[lx,ly]=cnProj(119.75,39.05);
  const g=sv('g',{'class':'bjCall'},svg);
  sv('line',{x1:bx.toFixed(1),y1:by.toFixed(1),x2:(lx+6).toFixed(1),y2:ly.toFixed(1)},g);
  sv('circle',{cx:bx.toFixed(1),cy:by.toFixed(1),r:5,'class':'bjPulse'},g);
  sv('rect',{x:lx.toFixed(1),y:(ly-12).toFixed(1),width:106,height:24,rx:12},g);
  const tt=sv('text',{x:(lx+12).toFixed(1),y:(ly+4.5).toFixed(1)},g);tt.textContent='北京 '+bz.n+' 篇 ›';
  const gt=sv('title',{},g);gt.textContent='点击放大查看北京场地分布';
  g.onclick=()=>{location.hash='#m?view=bj'};
 }
 const lockSlot=el(side,'div','','lockSlot'),reg=new Map();
 if(MS.zone){
  const z=ZONE[MS.zone];
  const head=el(side,'div','','sideHead');
  const back=el(head,'button','← 省区列表','mini');back.type='button';back.onclick=()=>{MS.zone='';render()};
  el(head,'h3',MS.zone+(z?` · ${z.n} 篇`:''));
  if(z)el(side,'p',`${z.venues} 个活动场地 · ${z.nodes} 个路线节点　·　点击场地锁定/取消锁定相关队记`,'muted');
  else el(side,'p','该省区暂无队记记录。','muted');
  const vs=VEN.filter(v=>v.zone===MS.zone);
  if(vs.length)venueList(side,vs,reg);
 }else{
  el(side,'h3','省区列表');
  el(side,'p','点击地图上的省份，或选择下方省区查看场地；点击「北京」进入放大图。','muted');
  for(const z of [...(mapData.zones||[])].sort((a,b)=>b.n-a.n)){
   const b=el(side,'button','','zoneRow');b.type='button';
   el(b,'span',z.name);
   el(b,'i',`${z.n} 篇 · ${z.venues+z.nodes} 个场地`);
   if(z.name==='北京')el(b,'u','放大图 ›');
   b.onclick=()=>{if(z.name==='北京')location.hash='#m?view=bj';else{MS.zone=z.name;render()}};
  }
  el(side,'p','京冀交界与待核省区的场地不能确定单一省份，单独列出。','muted');
 }
 MS.paint=()=>{
  for(const path of paths)path.classList.toggle('sel',path.getAttribute('data-name')===MS.zone);
  drawLocked(lockSlot);
  for(const [n,b] of reg)b.classList.toggle('on',MS.sel.has(n));
 };
 MS.paint();
}
function buildBeijing(stage,side){
 const P=bjView();
 const svg=sv('svg',{viewBox:`0 0 ${P.w} ${P.h}`,'class':'mapSvg','role':'img','aria-label':'北京场地分布图'},stage);
 const mz=sv('g',{'class':'mz'},svg);
 for(const d of mapData.districts||[]){
  const path=sv('path',{d:ringD(d.rings,(lon,lat)=>bjProj(P,lon,lat),1),'class':'pv'},mz);
  const t=sv('title',{},path);t.textContent=d.name;
 }
 for(const d of mapData.districts||[]){
  const [x,y]=bjProj(P,d.center[0],d.center[1]);
  const tx=sv('text',{x:x.toFixed(1),y:y.toFixed(1),'class':'dvLabel'},mz);tx.textContent=d.name.replace('区','');
 }
 const marks=[],vs=VEN.filter(v=>v.zone==='北京'||v.zone==='京冀交界').sort((a,b)=>b.posts.length-a.posts.length);
 for(const v of vs){
  const [x,y]=bjProj(P,v.coord[0],v.coord[1]);
  const cnt=v.posts.length,r=Math.max(4,Math.min(15,3+Math.sqrt(cnt)));
  const g=sv('g',{'class':'mk '+(v.zone==='京冀交界'?'k-border':v.kind==='路线节点'?'k-node':'k-ven'),'data-name':v.name},mz);
  const c=sv('circle',{cx:0,cy:0,r:r.toFixed(1)},g);
  const t=sv('title',{},g);t.textContent=v.name+'\n'+v.zone+' · '+v.kind+' · '+cnt+' 篇队记\n点击锁定/取消锁定';
  marks.push({g,c,x,y,r,cnt,big:cnt>=20,name:v.name});
  g.addEventListener('click',()=>{if(MS.suppressClick)return;toggleLock(v.name)});
 }
 const lz=sv('g',{'class':'lz'},mz);
 for(const o of marks){
  o.lbl=sv('text',{x:(o.r+3).toFixed(1),y:'3.5','class':'lbl'},lz);
  o.lbl.textContent=o.name.replace(/（.*?）/g,'');
 }
 const tr=MS.tr.beijing;
 const overlap=(a,b)=>a[0]<b[2]&&a[2]>b[0]&&a[1]<b[3]&&a[3]>b[1];
 const updateLabels=()=>{
  const placed=[],mboxes=marks.filter(o=>o.cnt>=30).map(o=>{const sx=tr.x+o.x*tr.k,sy=tr.y+o.y*tr.k;return [sx-o.r-1,sy-o.r-1,sx+o.r+1,sy+o.r+1]});
  const order=[...marks].sort((a,b)=>(MS.sel.has(b.name)-MS.sel.has(a.name))||(b.cnt-a.cnt));
  for(const o of order){
   const on=MS.sel.has(o.name),want=on||o.big||(o.cnt>=8&&tr.k>=2.2);
   let show=false,side='r';
   if(want){
    const sx=tr.x+o.x*tr.k,sy=tr.y+o.y*tr.k,w=o.lbl.textContent.length*11+8;
    const right=[sx+o.r+3,sy-7.5,sx+o.r+3+w,sy+7.5],left=[sx-o.r-3-w,sy-7.5,sx-o.r-3,sy+7.5];
    const cands=sx>P.w*0.72?[['l',left],['r',right]]:[['r',right],['l',left]];
    for(const strict of [true,false]){
     for(const [s,rect] of cands){
      if(rect[0]<2||rect[2]>P.w-2)continue;
      if(placed.some(b=>overlap(rect,b)))continue;
      if(strict&&mboxes.some(b=>overlap(rect,b)))continue;
      show=true;side=s;placed.push(rect);break;
     }
     if(show)break;
    }
    if(!show&&on){side=sx>P.w*0.72?'l':'r';show=true;placed.push(side==='l'?left:right)}
   }
   o.lbl.classList.toggle('show',show);
   if(show){o.lbl.setAttribute('x',(side==='l'?-(o.r+3):o.r+3).toFixed(1));o.lbl.setAttribute('text-anchor',side==='l'?'end':'start')}
  }
 };
 const apply=()=>{
  mz.setAttribute('transform','translate('+tr.x.toFixed(2)+' '+tr.y.toFixed(2)+') scale('+tr.k.toFixed(4)+')');
  const inv=(1/tr.k).toFixed(4);
  for(const o of marks){
   o.g.setAttribute('transform','translate('+o.x.toFixed(1)+' '+o.y.toFixed(1)+') scale('+inv+')');
   o.lbl.setAttribute('transform','translate('+o.x.toFixed(1)+' '+o.y.toFixed(1)+') scale('+inv+')');
  }
  updateLabels();
 };
 const clamp=()=>{tr.k=Math.max(1,Math.min(14,tr.k));tr.x=Math.max(P.w*(1-tr.k),Math.min(0,tr.x));tr.y=Math.max(P.h*(1-tr.k),Math.min(0,tr.y))};
 clamp();apply();
 const ctl=el(stage,'div','','mapCtl');
 const mkBtn=(s,title,fn)=>{const b=el(ctl,'button',s);b.type='button';b.title=title;b.onclick=fn;return b};
 const about=(px,py,ratio)=>{tr.x=px-(px-tr.x)*ratio;tr.y=py-(py-tr.y)*ratio;tr.k*=ratio;clamp();apply()};
 mkBtn('＋','放大',()=>about(P.w/2,P.h/2,1.4));
 mkBtn('－','缩小',()=>about(P.w/2,P.h/2,1/1.4));
 mkBtn('⟲','重置视图',()=>{tr.k=1;tr.x=0;tr.y=0;apply()});
 svg.addEventListener('wheel',e=>{
  e.preventDefault();
  const r=svg.getBoundingClientRect();if(!r.width||!r.height)return;
  const px=(e.clientX-r.left)/r.width*P.w,py=(e.clientY-r.top)/r.height*P.h;
  const k2=Math.max(1,Math.min(14,tr.k*Math.exp(-e.deltaY*0.0015)));
  if(k2===tr.k)return;
  const rr=k2/tr.k;
  tr.x=px-(px-tr.x)*rr;tr.y=py-(py-tr.y)*rr;tr.k=k2;clamp();apply();
 },{passive:false});
 let drag=null;
 svg.addEventListener('pointerdown',e=>{if(e.button!==0||!e.isPrimary)return;drag={sx:e.clientX,sy:e.clientY,ox:tr.x,oy:tr.y,moved:false,id:e.pointerId}});
 svg.addEventListener('pointermove',e=>{
  if(!drag||e.pointerId!==drag.id)return;
  const dx=e.clientX-drag.sx,dy=e.clientY-drag.sy;
  if(!drag.moved){
   if(Math.hypot(dx,dy)<5)return;
   drag.moved=true;
   try{svg.setPointerCapture(e.pointerId)}catch(err){}
  }
  const r=svg.getBoundingClientRect();
  tr.x=drag.ox+dx/r.width*P.w;tr.y=drag.oy+dy/r.height*P.h;clamp();apply();
 });
 const release=e=>{
  if(!drag||(e&&e.pointerId!==undefined&&e.pointerId!==drag.id))return;
  if(drag.moved){MS.suppressClick=true;setTimeout(()=>{MS.suppressClick=false},150)}
  drag=null;
 };
 svg.addEventListener('pointerup',release);svg.addEventListener('pointercancel',release);
 const lockSlot=el(side,'div','','lockSlot'),reg=new Map();
 el(side,'h3','场地列表');
 el(side,'p','点击地图标记或下方场地即可锁定/取消锁定它的全部队记；滚轮或右上角按钮缩放，拖动平移。','muted');
 const ven=vs.filter(v=>v.kind!=='路线节点'),nod=vs.filter(v=>v.kind==='路线节点');
 el(side,'h4',`活动场地（${ven.length}）`);venueList(side,ven,reg);
 el(side,'h4',`路线节点（${nod.length}）`);venueList(side,nod,reg);
 el(side,'p','标记：橙色＝活动场地，蓝色＝路线节点，紫色虚线＝京冀交界场地；圆点越大表示队记越多。','muted');
 MS.paint=()=>{
  drawLocked(lockSlot);
  for(const o of marks){const on=MS.sel.has(o.name);o.c.classList.toggle('on',on)}
  updateLabels();
  for(const [n,b] of reg)b.classList.toggle('on',MS.sel.has(n));
 };
 MS.paint();
}
function renderMap(id,params){
 const isBj=!!params&&params.get('view')==='bj';
 MS.hash=isBj?'#m?view=bj':'#m';
 if(!isBj&&MS.zone==='北京')MS.zone='';
 for(const k of ['p','d','m','a'])$('#'+k).classList.toggle('active',k==='m');
 $('#new').hidden=true;$('#hero').hidden=true;$('#search').hidden=true;
 list.replaceChildren();urls.splice(0).forEach(URL.revokeObjectURL);
 const wrap=el(list,'div','','mapWrap'),bar=el(wrap,'div','','mapBar'),body=el(wrap,'div','','mapBody');
 const stage=el(body,'div','','mapStage'),side=el(body,'div','','mapSide');
 const nAssoc=VEN.reduce((a,v)=>a+v.posts.length,0),nLog=Object.keys(LOGS).length;
 if(isBj){
  const bjN=VEN.filter(v=>v.zone==='北京'||v.zone==='京冀交界').length;
  $('#status').textContent=`北京放大图　·　${bjN} 个场地（含京冀交界）　·　点击标记或列表即可锁定/取消锁定相关队记`;
  const back=el(bar,'button','← 全国','mini');back.type='button';back.onclick=()=>{location.hash='#m'};
  el(bar,'div','北京 · 场地分布（放大图）','mapTitle');
  const lg=el(bar,'div','','mapLegend');
  const mkLg=(cls,txt)=>{const s=el(lg,'span');el(s,'i','','lg '+cls);s.append(txt)};
  mkLg('lgV','活动场地');mkLg('lgN','路线节点');mkLg('lgB','京冀交界');
  buildBeijing(stage,side);
 }else{
  $('#status').textContent=`全国场地分布　·　${(mapData.zones||[]).length} 个省区　·　${VEN.length} 个场地 · ${nAssoc} 条队记关联（${nLog} 篇队记）　·　点击「北京」放大查看`;
  el(bar,'div','全国 · 队记场地分布','mapTitle');
  const lg=el(bar,'div','','mapLegend');
  const s=el(lg,'span');el(s,'i','','lg lgZ');s.append('有队记的省区');
  const s2=el(lg,'span');s2.textContent='点击省份筛选场地；点击「北京」放大';
  buildChina(stage,side);
 }
}

/* ---------- 按发帖人查找 ---------- */
async function renderAuthor(id,params){
 for(const k of ['p','d','m','a'])$('#'+k).classList.toggle('active',k==='a');
 $('#new').hidden=true;$('#hero').hidden=true;$('#search').hidden=true;
 list.replaceChildren();urls.splice(0).forEach(URL.revokeObjectURL);$('#status').textContent='';
 const page=Math.max(1,parseInt(params.get('page'),10)||1),author=(params.get('author')||'').trim();
 let authors=MS.authors;
 if(!authors){
  try{const r=await req('/api/authors');authors=MS.authors=r.rows}
  catch(e){if(e.status===401){showGate();return}$('#status').textContent=e.message;return}
  if(id!==seq)return;
 }
 const card=el(list,'div','','authCard');
 const dl=document.createElement('datalist');dl.id='authorList';
 for(const a of authors){const o=document.createElement('option');o.value=a.name;dl.append(o)}
 card.append(dl);
 const form=el(card,'form','','authSearch');form.noValidate=true;
 const inp=el(form,'input');inp.type='search';inp.value=author;inp.maxLength=60;inp.placeholder='输入发帖人 ID（区分大小写）';inp.setAttribute('list','authorList');inp.setAttribute('aria-label','发帖人');
 el(form,'button','查找');
 form.onsubmit=e=>{
  e.preventDefault();const v=inp.value.trim(),h='#a'+(v?'?author='+encodeURIComponent(v):'');
  if(location.hash===h)render();else location.hash=h;
 };
 el(card,'p','输入 BBS 发帖人 ID 查找其发布的全部帖子；点击常用署名，或在帖子详情中点击署名也可直接查看。','muted');
 const hot=el(card,'div','','authChips');
 for(const a of authors.slice(0,12)){
  const c=link(hot,`${a.name} · ${a.n}`,'#a?author='+encodeURIComponent(a.name),'chip'+(a.name===author?' on':''));
  c.title=`主题 ${a.root} · 回复 ${a.rep} · ${a.first} 至 ${a.last}`;
 }
 if(!author){
  $('#status').textContent=`按发帖人查找　·　共 ${authors.length} 位署名（按帖子数排序）`;
  el(list,'h2','发帖人目录');
  const dir=el(list,'div','','authDir');
  authors.forEach((a,i)=>{
   const row=link(dir,'','#a?author='+encodeURIComponent(a.name),'authRow');
   el(row,'b',String(i+1));el(row,'span',a.name,'auName');el(row,'i',a.n+' 帖');
   el(row,'small',`主题 ${a.root} · 回复 ${a.rep} · ${a.first} 至 ${a.last}`);
  });
  return;
 }
 $('#status').textContent='读取中…';
 try{
  const data=await req('/api?author='+encodeURIComponent(author)+'&kind=p&page='+page);
  if(id!==seq)return;
  $('#status').textContent='';
  const info=data.author;
  const sum=el(list,'div','','authSum');
  const head=el(sum,'div','','by');
  portrait(head,{author:info.name,avatar:(data.rows[0]||{}).avatar,avatar_source:(data.rows[0]||{}).avatar_source});
  el(head,'h2','发帖人：'+info.name);
  el(sum,'p',`共 ${info.n} 帖（主题 ${info.root} · 回复 ${info.rep}）`+(info.first?`　·　首次 ${info.first}`:'')+(info.last?`　·　最近 ${info.last}`:''));
  if(!data.rows.length){el(list,'p','没有找到该署名发布的帖子。请检查大小写，或从上方常用署名 / 发帖人目录中选择。','muted');return}
  const cur=data.page,last=Math.max(1,Math.ceil(data.total/25));
  const box=el(list,'div','','authPosts');
  for(const r of data.rows){
   const a=link(box,'','#p?tid='+encodeURIComponent(r.tid)+'&from=a&au='+encodeURIComponent(author)+'&page='+cur,'apost');
   el(a,'h3',r.title||'无标题');
   el(a,'small',(r.stamp?r.stamp.slice(0,10)+'　·　':'')+(r.floor===1?'主帖':'第 '+r.floor+' 楼'));
   if(r.preview){const head=r.preview.replace(/\s+/g,' ').trim();el(a,'p',head+(r.chars>110?'…':''),'snippet')}
  }
  const base='#a?author='+encodeURIComponent(author)+'&page=';
  const bar=el(list,'div','','pages');
  if(cur>1)link(bar,'← 上一页',base+(cur-1));
  el(bar,'span',cur+' / '+last);
  if(cur*25<data.total)link(bar,'下一页 →',base+(cur+1));
  if(last>1){
   const jump=el(bar,'form','','jump'),num=el(jump,'input');
   jump.noValidate=true;num.type='number';num.min=1;num.max=last;num.value=cur;num.setAttribute('aria-label','跳转到页码');
   el(jump,'button','前往');
   jump.onsubmit=e=>{
    e.preventDefault();
    const n=Math.min(last,Math.max(1,parseInt(num.value,10)||1));
    num.value=n;
    if(n!==cur)location.hash=base+n;
   };
  }
 }catch(e){
  if(e.status===401){showGate();return}
  $('#status').textContent=e.message;
 }
}

async function render(){
 if(!me)return;
 portraitLoads.clear();
 const id=++seq,[view,qs]=route(),params=new URLSearchParams(qs);
 if(view==='m')return renderMap(id,params);
 if(view==='a')return renderAuthor(id,params);
 const kind=view==='d'?'d':'p';
 const tid=params.get('tid'),q=params.get('q')||'';
 params.set('kind',kind);
 $('#word').value=q;
 for(const k of ['p','d','m','a']) $('#'+k).classList.toggle('active',kind===k);
 $('#new').hidden=kind==='d';$('#hero').hidden=!!tid;$('#search').hidden=!!tid;
 list.replaceChildren();urls.splice(0).forEach(URL.revokeObjectURL);$('#status').textContent='读取中…';window.scrollTo(0,0);
 try{
 const data=await req('/api?'+params);
 if(id!==seq)return;
 $('#status').textContent='';
 const base='#'+kind+'?q='+encodeURIComponent(q)+'&page=';
 if(tid){
  const from=params.get('from');
  if(from==='m')link(list,'← 返回场地地图',MS.hash||'#m','back');
  else if(from==='a')link(list,'← 返回发帖人：'+(params.get('au')||''),'#a?author='+encodeURIComponent(params.get('au')||'')+(params.get('page')?'&page='+params.get('page'):''),'back');
  else link(list,'← 返回列表',base+(Number(params.get('page'))||1),'back');
  el(list,'h2',data[0].title||'无标题');
  for(const r of data){
  const a=el(list,'article');
  const by=el(a,'div','','by');portrait(by,r);
  const meta=el(by,'small');
  if(r.author)link(meta,r.author,'#a?author='+encodeURIComponent(r.author),'au');else meta.append('原帖未署名');
  if(r.avatar_source==='recent')meta.append('　·　头像后补');
  const parts=[r.stamp,kind==='p'?'第 '+r.floor+' 楼':r.folder].filter(Boolean);
  if(parts.length)meta.append('　·　'+parts.join('　·　'));
  if(r.fmt==='rich'){const rb=el(a,'div','','rich');renderRichInto(rb,r.body||'')}
  else el(a,'p',r.body||'（原文为空）');
  for(const f of r.files)attach(a,f);
  }
  if(kind==='p')el(list,'button','回复主题','reply').onclick=()=>compose(tid);return
 }
 const s=data.stats;
 $('#stats').textContent=s.topics.toLocaleString()+' 个主题　 /　 '+s.p.toLocaleString()+' 篇帖子　 /　 '+s.d.toLocaleString()+' 份精华';
 $('#status').textContent=(q?'搜索结果':'最近更新')+'　·　'+data.total+' 项';
 if(!data.total)el(list,'p','没有匹配的内容，试试其他关键词。');
 for(const r of data.rows){
 const a=link(list,'',base+data.page+'&tid='+encodeURIComponent(r.tid),'row');
 portrait(a,r);
 const box=el(a,'div');el(box,'h3',r.title||'无标题');el(box,'small',[r.author||'原帖未署名',r.folder||'',r.latest.slice(0,10)].filter(Boolean).join('　·　'));
 el(a,'span',kind==='p'?r.n+(q?' 条匹配':' 帖'):'阅读 ›');
 }
 const bar=el(list,'div','','pages');
 const last=Math.max(1,Math.ceil(data.total/25));
 if(data.page>1)link(bar,'← 上一页',base+(data.page-1));
 el(bar,'span',data.page+' / '+last);
 if(data.page*25<data.total)link(bar,'下一页 →',base+(data.page+1));
 if(last>1){
  const jump=el(bar,'form','','jump'),num=el(jump,'input');
  jump.noValidate=true;num.type='number';num.min=1;num.max=last;num.value=data.page;num.setAttribute('aria-label','跳转到页码');
  el(jump,'button','前往');
  jump.onsubmit=e=>{
   e.preventDefault();
   const n=Math.min(last,Math.max(1,parseInt(num.value,10)||1));
   num.value=n;
   if(n!==data.page)location.hash=base+n;
  };
 }
 }catch(e){
  if(e.status===401){showGate();return}
  $('#status').textContent=e.message
 }
}
window.onhashchange=render;
(async()=>{
 if(location.hash.startsWith('#auth='))history.replaceState(null,'','#p');
 try{
  const r=await req('/api/me');
  setUser(r.name);showApp();render();
 }catch(e){showGate()}
})();
