'use strict';

const $ = id => document.getElementById(id);
const icons = {
  minus:'M5 12H19',
  phone:'M7 2.5H17Q19 2.5 19 5V19Q19 21.5 17 21.5H7Q5 21.5 5 19V5Q5 2.5 7 2.5 M10 18.5H14',
  go:'M6 18L18 6 M6.5 6H18V17.5',
  close:'M6 6L18 18 M18 6L6 18', plus:'M12 5V19 M5 12H19', search:'M17 10a7 7 0 1 1-14 0a7 7 0 1 1 14 0 M15 15L21 21',
  shelf:'M4 4H20Q21 4 21 5V19Q21 20 20 20H4Q3 20 3 19V5Q3 4 4 4 M9 4V20',
  refresh:'M20 4V10H14 M20 10A8 8 0 1 0 19 16', back:'M10 5L3 12L10 19 M3 12H21',
  help:'M21 12a9 9 0 1 1-18 0a9 9 0 1 1 18 0 M9 9a3 3 0 1 1 4.5 2.6Q12 12.5 12 14 M12 17h.01',
  code:'M7 7L2 12L7 17 M17 7L22 12L17 17 M14 4L10 20',
  history:'M3 4V10H9 M3 10A9 9 0 1 1 4 17 M12 7V12L16 14', pen:'M4 16L17 3L21 7L8 20L3 21Z M14 6L18 10',
  list:'M8.5 5.5H21M8.5 12H21M8.5 18.5H21 M3 5.5h.7M3 12h.7M3 18.5h.7',
  up:'M6 15L12 9L18 15',down:'M6 9L12 15L18 9',
  more:'M5 12h.1M12 12h.1M19 12h.1',
  file:'M14 3H6A2 2 0 0 0 4 5V19A2 2 0 0 0 6 21H18A2 2 0 0 0 20 19V9ZM14 3V9H20M8 13H16M8 17H13',
  folder:'M3 7V6Q3 4 5 4H10L12 7H19Q21 7 21 9V17Q21 20 19 20H5Q3 20 3 18Z M3 10H21',
  person:'M16 8A4 4 0 1 1 8 8A4 4 0 1 1 16 8 M4 20Q4.5 14.5 12 14.5T20 20',
  spark:'M10 4Q11 12 18 13Q11 14 10 22Q9 14 2 13Q9 12 10 4Z M18 2V9M14.5 5.5H21.5',
  arrow:'M12 19V5M5.5 11.5L12 5L18.5 11.5',
  tick:'M4 12L9 17L20 6',
  trash:'M3 6H21 M6 6L7 20H17L18 6 M9 6V3H15V6 M10 10V16 M14 10V16',
  wrap:'M3 5H21M3 10H17A4 4 0 1 1 17 18H11M14 15L11 18L14 21 M3 15H7',
  expand:'M14 4H20V10M20 4L13 11M10 20H4V14M4 20L11 13',
  chat:'M7 18.5L3.5 21V6A2 2 0 0 1 5.5 4H18.5A2 2 0 0 1 20.5 6V16.5A2 2 0 0 1 18.5 18.5Z M8 9H16 M8 13H13',
  eye:'M2 12Q12-3 22 12Q12 27 2 12 M15 12a3 3 0 1 1-6 0a3 3 0 1 1 6 0',
  link:'M10 14L14 10 M8 11L5 14a4 4 0 0 0 5 5l3-3 M16 13L19 10a4 4 0 0 0-5-5l-3 3',
  copy:'M11 8H17Q20 8 20 11V17Q20 20 17 20H11Q8 20 8 17V11Q8 8 11 8M4 15Q3 14 3 12V7Q3 3 7 3H13Q16 3 16 5'
};
function icon(node,name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const path = document.createElementNS(svg.namespaceURI, 'path');
  svg.setAttribute('viewBox','0 0 24 24');
  svg.setAttribute('aria-hidden','true');
  path.setAttribute('d', icons[name]);
  svg.append(path);
  node.prepend(svg);
  return node;
}
for (const node of document.querySelectorAll('[data-icon]')) icon(node,node.dataset.icon);
const brandTitle=document.querySelector('.brand>span');
function appearance(value){
  const style=value==='claude'?'claude':'codex';
  document.documentElement.dataset.style=style;
  for(const b of $('appearance').children)b.setAttribute('aria-pressed',String(b.dataset.style===style));
  brandTitle.querySelector('.theme-icon')?.remove();
  brandTitle.prepend($('appearance').querySelector('[aria-pressed=true] .theme-icon').cloneNode(true));
}
try{
  appearance(window.Handset?nativeRead('appearance',{}).style:localStorage.getItem('notebook.style'));
}catch{appearance('codex');}
for(const b of $('appearance').children)b.onclick=()=>{
  const style=b.dataset.style;
  const item=[...document.querySelectorAll('#text .turn')].find(n=>n.getBoundingClientRect().bottom>70);
  const y=item?.getBoundingClientRect().top;
  appearance(style);
  if(item)window.scrollBy(0,item.getBoundingClientRect().top-y);
  try{
    if(window.Handset)nativeRead('appearance',{style});
    else localStorage.setItem('notebook.style',style);
  }catch{if(!state.exited)notify('当前外观仅在本次打开时有效。');}
};

const state = { notes: [], id:null, trail:[], editor:null, busy:false, showProgress:false, search:null };
const el = (tag, text, style) => {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent=text;
  if (style) item.className=style;
  return item;
};
function button(text, run, style) {
  const item=el('button',text,style);
  item.type='button';
  item.onclick=run;
  return item;
}
let timeout;
function notify(text) {
  clearTimeout(timeout);
  $('toast').textContent=text;
  $('toast').hidden=false;
  timeout=setTimeout(()=>{ $('toast').hidden=true; },3600);
}
async function api(route,data) {
  if(window.Handset)return mobileRequest(route,data);
  let response;
  try {
    response=await fetch('/api/'+route,data===undefined ? {} : {
      method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)
    });
  } catch {
    throw new Error('未连接到本机手记。请双击「对话手记.exe」后重试。');
  }
  const result=await response.json();
  if (!response.ok) throw Object.assign(new Error(result.error || '操作失败，请重试。'),{status:response.status});
  return result;
}
const shortDate=(iso,time=false)=>new Date(iso).toLocaleString('zh-CN',{
  year:'numeric', month:'2-digit', day:'2-digit',
  ...(time ? {hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false}: {})
});
function firstMessageAt(note){
  let earliest=null;
  for(const m of note.messages){
    if(m.hidden||m.role==='progress'||!m.at)continue;
    const at=Date.parse(m.at);
    if(Number.isFinite(at)&&(earliest===null||at<earliest))earliest=at;
  }
  return earliest;
}
function conversationTime(at){
  return new Date(at).toLocaleString('zh-CN',{
    year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false
  });
}

function chosen(id=state.id) {return state.notes.find(n=>n.id===id);}
const order=['notes','cost','memory','focus','fork','green','score','retry'];
function sortNotes(a,b){
  return order.indexOf(a.id)-order.indexOf(b.id)||b.updated.localeCompare(a.updated);
}
const speaker={user:'我',assistant:'助手',progress:'进度'};
const norm=s=>s.toLowerCase().replace(/\s/g,'');
const cache=new WeakMap();

// Search what the reader sees, even when a phrase crosses Markdown emphasis.
// Store offsets into the original text so spaces and newlines stay intact.
function indexText(text){
  let plain='';
  const offsets=[];
  for(let i=0;i<text.length;){
    const ch=String.fromCodePoint(text.codePointAt(i));
    if(!/\s/.test(ch)){
      const lower=ch.toLowerCase();
      plain+=lower;
      for(let j=0;j<lower.length;j++)offsets.push(i);
    }
    i+=ch.length;
  }
  return {text,plain,offsets};
}
function matches(note,query){
  const hits=[];
  note.messages.forEach((m,i)=>{
    if(m.hidden)return;
    if(!cache.has(m))cache.set(m,indexText(paper(m.html).textContent));
    const visible=cache.get(m);
    // A Markdown delimiter or a link destination may exist only in the raw message.
    const raw=!visible.plain.includes(query);
    if(raw&&!norm(m.text).includes(query))return;
    const data=raw?indexText(m.text):visible;
    for(let at=data.plain.indexOf(query);at>=0;at=data.plain.indexOf(query,at+query.length)){
      const pos=data.offsets[at+query.length-1];
      const end=pos+(data.text.codePointAt(pos)>0xffff?2:1);
      hits.push({i,start:data.offsets[at],end,raw});
    }
  });
  return hits;
}
function snippet(note,hit){
  const m=note.messages[hit.i];
  const text=hit.raw?m.text:cache.get(m).text;
  const row=el('small');
  const before=text.slice(0,hit.start).replace(/\s+/g,' ').trimStart();
  const match=text.slice(hit.start,hit.end).replace(/\s+/g,' ');
  const after=text.slice(hit.end).replace(/\s+/g,' ');
  row.append((before.length>9?'…':'')+before.slice(-9),el('mark',match),after.slice(0,32)+(after.length>32?'…':''));
  return row;
}
function nav(){
  const query=norm($('lookup').value);
  const list=$('list');
  list.replaceChildren();
  const groups=new Map();
  for(const note of state.notes){
    const hits=query?matches(note,query):[];
    if(query&&!hits.length&&!norm(note.title+' '+note.group).includes(query))continue;
    const group=query?'搜索结果':note.group;
    if(!groups.has(group))groups.set(group,[]);
    const b=button('',async()=>{
      if(!await openNote(note.id))return;
      if(hits.length){
        state.search={hits,at:0};
        showMatch(0);
      }
    });
    b.dataset.id=note.id;
    const title=el('span',note.title);
    b.append(title);
    if(note.id===state.id&&(!state.editor||state.editor.base))b.setAttribute('aria-current','page');
    if(hits.length){
      b.append(el('span',String(hits.length),'count'),snippet(note,hits[0]));
    }
    b.title=note.title;
    groups.get(group).push(b);
  }
  for(const [name,rows] of groups)list.append(el('h3',name),...rows);
  if(!list.children.length)list.append(el('p',query?'没找到，试试更短的词。':'还没有对话'));
}
function removeMark(){
  $('text').querySelector('.search-visible')?.classList.remove('search-visible');
  for(const formula of $('text').querySelectorAll('.formula.match'))formula.classList.remove('match');
  for(const mark of $('text').querySelectorAll('mark.match')){
    const parent=mark.parentNode;
    mark.replaceWith(...mark.childNodes);
    parent.normalize();
  }
}
function resetMatch(){
  state.search=null;
  removeMark();
  $('findBar').hidden=true;
}
function endSearch(){
  $('lookup').value='';
  resetMatch();
  nav();
}
// Treat a typeset expression as its single original text run. KaTeX adds
// separate visual and accessibility trees that must not shift search offsets.
function* readingNodes(body){
  const walker=document.createTreeWalker(body,NodeFilter.SHOW_TEXT|NodeFilter.SHOW_ELEMENT,{
    acceptNode(node){
      if(node.parentElement?.hasAttribute('data-tex'))return NodeFilter.FILTER_REJECT;
      return node.nodeType===Node.TEXT_NODE||node.hasAttribute('data-tex')
        ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_SKIP;
    }
  });
  while(walker.nextNode()){
    const node=walker.currentNode;
    yield [node,node.dataset?.tex??node.data];
  }
}
function readingText(body){
  if(!body.querySelector('[data-tex]'))return body.textContent;
  return Array.from(readingNodes(body),([,text])=>text).join('');
}
function highlight(body,start,end){
  const spans=[];
  let pos=0;
  for(const [node,text] of readingNodes(body)){
    if(pos>=end)break;
    if(pos+text.length>start)spans.push([node,Math.max(start-pos,0),Math.min(text.length,end-pos)]);
    pos+=text.length;
  }
  for(const [node,from,to] of spans){
    if(node.nodeType===Node.ELEMENT_NODE){node.classList.add('match');continue;}
    const range=new Range();
    range.setStart(node,from);range.setEnd(node,to);
    range.surroundContents(el('mark',undefined,'match'));
  }
  body.querySelector('mark.match,.formula.match')?.scrollIntoView({block:'center',inline:'nearest'});
}
function showMatch(delta){
  const s=state.search;
  if(!s)return;
  const n=s.hits.length;
  s.at=(s.at+n+delta)%n;
  const {i,start,end,raw}=s.hits[s.at];
  const message=chosen().messages[i];
  removeMark();
  $('findBar').hidden=false;
  $('findTerm').textContent=$('lookup').value.trim();
  $('findCount').textContent=(s.at+1)+' / '+n;
  $('prevHit').disabled=$('nextHit').disabled=n===1;
  if(message.role==='progress')$('turn-'+i).closest('.turn').classList.add('search-visible');
  if(raw){
    jump(i);
    const area=copyView('消息原文','这处文字仅在原文中出现。',message.text);
    area.setSelectionRange(start,end);
    area.blur();area.focus();
    return;
  }
  highlight($('turn-'+i),start,end);
}
$('prevHit').onclick=()=>showMatch(-1);
$('nextHit').onclick=()=>showMatch(1);
$('clearSearch').onclick=endSearch;
function jump(i){
  const entry=$('turn-'+i);
  if(entry)entry.scrollIntoView({block:'start'});
}
function setProgress(show){
  state.showProgress=show;
  $('text').classList.toggle('with-progress',show);
  $('progressToggle').querySelector('span').textContent=show?'隐藏进度消息':'显示进度消息';
}
const wide=matchMedia('(min-width:1320px)');
function action(name,label,run){
  const b=icon(button('',run,'icon'),name);
  b.title=label;
  b.setAttribute('aria-label',label);
  return b;
}
async function copyText(text,label){
  try{await navigator.clipboard.writeText(text);notify('已复制'+label);}
  catch{copyView(label,'已选中，可以按 Ctrl C 复制。',text);}
}

// Preserve text nodes verbatim. Only add spans for presentation.
function colorize(code,lang){
  const src=code.textContent;
  if(!/^(yaml|yml|json|python|java|bash|sql|js|javascript|ts|typescript)$/.test(lang))return;
  const output=document.createDocumentFragment();
  const token=(kind,s)=>{if(s)output.append(kind?el('span',s,'syntax-'+kind):s);};
  if(lang==='yaml'||lang==='yml'){
    for(const line of src.split(/(?<=\n)/)){
      const parts=/^([ \t]*(?:-[ \t]+)?)(?:([^#:\n]+)(:(?=\s|$)))?([\s\S]*)$/.exec(line);
      const [,prefix,key,colon,value]=parts;
      token('',prefix);token('key',key);token('',colon);
      token(value.trimStart().startsWith('#')?'comment':'string',value);
    }
  }else{
    const tokens=/(?:\/\/|#|--)[^\n]*|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|\b\d+(?:\.\d+)?\b|\b[a-z_]\w*\b/gi;
    const keyword=/^(?:true|false|none|null|try|except|catch|finally|throw|throws|new|public|private|protected|static|final|class|import|from|void|def|function|const|let|as|return|if|then|else|for|while|select|update|insert|delete|into|set|where|order|group|by|join|and|or|on|limit|in|is|not|values|end|begin|commit|rollback)$/i;
    let offset=0;
    for(const m of src.matchAll(tokens)){
      const s=m[0],end=m.index+s.length;
      const kind=/^(#|--|\/\/)/.test(s)?'comment':/^["']/.test(s)?
        (lang==='json'&&src[end]===':'?'key':'string'):
        /^\d/.test(s)?'number':keyword.test(s)?'keyword':src[end]==='('?'key':'';
      if(!kind)continue;
      token('',src.slice(offset,m.index));
      token(kind,s);
      offset=end;
    }
    token('',src.slice(offset));
  }
  code.replaceChildren(output);
}

function codeBlock(pre){
  const code=pre.querySelector('code');
  if(!code)return;
  const lang=(code.className.match(/language-([\w.+#-]+)/)?.[1]||'text').toLowerCase();
  if(lang==='math'){
    const formula=el('span',code.textContent,'formula');
    if(typeset(formula,true)){pre.replaceWith(formula);return;}
  }
  const names={text:'Plain text',plaintext:'Plain text',txt:'Plain text',yaml:'YAML',yml:'YAML',json:'JSON',
    sql:'SQL',js:'JavaScript',ts:'TypeScript',javascript:'JavaScript',typescript:'TypeScript'};
  const box=el('div',undefined,'code-box');
  // The visual label is CSS-generated, so it never shifts search offsets.
  const head=el('div',undefined,'row code-head');
  const label=icon(el('span'),'code');
  label.dataset.language=names[lang]||lang[0].toUpperCase()+lang.slice(1);
  label.setAttribute('aria-label',label.dataset.language);
  const wrap=action('wrap','自动换行',()=>{
    wrap.setAttribute('aria-pressed',pre.classList.toggle('wrap'));
  });
  wrap.setAttribute('aria-pressed','false');
  head.append(label,wrap,action('copy','复制代码',()=>copyText(code.textContent,'代码')));
  colorize(code,lang);
  pre.replaceWith(box);
  box.append(head,pre);
  if(window.Handset)mobileCode(box,pre,code,lang,wrap);
}
function tableBlock(table){
  const frame=el('div',undefined,'table-frame');
  const scroll=el('div',undefined,'table-scroll');
  const actions=el('div',undefined,'row table-actions');
  const copy=()=>copyText(Array.from(table.rows,row=>Array.from(row.cells,readingText).join('\t')).join('\n'),'表格');
  const expand=()=>{
    const view=el('article',undefined,'prose full-table');
    view.append(table.cloneNode(true));
    modal('表格',[view],[button('复制表格',copy),button('完成',done,'primary')]);
  };
  actions.append(action('copy','复制表格',copy),action('expand','放大表格',expand));
  table.replaceWith(frame);
  scroll.append(table);
  frame.append(actions,scroll);
}
function typeset(node,fenced=false){
  const raw=node.textContent;
  const block=fenced||raw.startsWith('$$')||raw.startsWith('\\[');
  const size=raw.startsWith('$')&&!block?1:2;
  const tex=(fenced?raw:raw.slice(size,-size)).trim();
  if(!tex||tex.length>8192||!window.katex)return false;
  try{
    window.katex.render(tex,node,{displayMode:block,throwOnError:true,trust:false,
      strict:'ignore',maxExpand:500,maxSize:20});
    node.dataset.tex=raw;
    node.classList.toggle('formula-block',block);
    return true;
  }catch{
    node.textContent=raw;
    return false;
  }
}
function messageBody(m){
  const view=paper(m.html);
  view.querySelectorAll('.formula').forEach(node=>typeset(node));
  view.querySelectorAll('pre').forEach(codeBlock);
  view.querySelectorAll('table').forEach(tableBlock);
  for(const link of view.querySelectorAll('a[href="#"]')){
    icon(link,'file');
    link.title='查看原话中的引用';
    link.onclick=e=>{
      e.preventDefault();
      const raw=copyView('原文引用','保留当时记录的文件路径和行号。',m.text);
      const pos=m.text.indexOf('['+readingText(link)+']');
      if(pos>=0){
        const line=m.text.indexOf('\n',pos);
        raw.setSelectionRange(pos,line===-1?m.text.length:line);
        raw.blur();raw.focus();
      }
    };
  }
  return view;
}

// Recorder keys carry the original thread, message handle and [start,end) offsets.
// Two records with the same timestamp alone are not evidence of one message.
function excerpt(m){
  const hit=/^([\w.-]+:excerpt-[a-f0-9]{16})\.(\d+)\.(\d+)$/.exec(m.source||'');
  return hit&&{key:hit[1],start:Number(hit[2]),end:Number(hit[3])};
}
function isExcerpt(m){return !!excerpt(m);}
function readingGroups(note,progress=false){
  const groups=[];
  note.messages.forEach((m,i)=>{
    if(m.hidden||(!progress&&m.role==='progress'))return;
    const ref=excerpt(m),previous=groups.at(-1);
    if(ref&&previous?.ref?.key===ref.key&&previous.role===m.role&&previous.ref.end<=ref.start){
      previous.indices.push(i);
      previous.ref=ref;
    }else groups.push({indices:[i],role:m.role,ref});
  });
  return groups;
}
function editGroup(indices){
  if(indices.length===1){editMessage(indices[0]);return;}
  const note=chosen();
  const rows=indices.map((i,n)=>{
    const m=note.messages[i];
    const pick=button('',()=>editMessage(i),'pick');
    pick.append(el('small',String(n+1).padStart(2,'0')),el('span',(m.display??m.text).trim().slice(0,120)));
    return pick;
  });
  modal('编辑哪一段？',rows,[button('取消',done)]);
}
function draw(note){
  const host=$('text');
  host.replaceChildren();
  $('removed').hidden=!note.messages.some(m=>m.hidden);
  $('progressToggle').hidden=!note.messages.some(m=>m.role==='progress'&&!m.hidden);
  setProgress(false);
  for(const {indices,role} of readingGroups(note,true)){
    const messages=indices.map(i=>note.messages[i]);
    const m=messages[0],entry=el('section',undefined,'turn '+role);
    entry.setAttribute('aria-label',speaker[role]);
    if(role==='progress')entry.append(el('small','进度'));
    const view=el('div',undefined,'turn-body');
    for(const i of indices){
      const part=messageBody(note.messages[i]);
      part.id='turn-'+i;
      view.append(part);
    }
    const bar=el('div',undefined,'row message-bar');
    if(m.at)bar.append(el('time',shortDate(m.at,true)));
    const raw=button(isExcerpt(m)?'原文节选':'原文',()=>{
      const info=messages.length>1?' · '+messages.length+' 段节选，按原文顺序排列':'';
      copyView(isExcerpt(m)?'原文节选':'消息原文',speaker[role]+(m.at?' · '+shortDate(m.at,true):'')+info,
        messages.map(p=>p.text).join('\n\n'));
    });
    const copy=action('copy',messages.length>1?'复制合并正文':'复制这条原话',()=>{
      if(messages.length===1)copyText(m.text,'这条原话');
      else copyText(messages.map(p=>p.display??p.text).join('\n\n'),'合并正文');
    });
    if(messages.some(p=>p.edit!==undefined))bar.append(el('span','已编辑'));
    bar.append(raw,action('pen','编辑正文',()=>editGroup(indices)),copy);
    entry.append(view,bar);
    host.append(entry);
  }
  // Search, anchors and back navigation can run before the first ResizeObserver.
  if(window.Handset)host.querySelectorAll('.diagram pre').forEach(fitDiagram);
}
function transcript(note){
  return note.messages.map(m=>speaker[m.role]+(isExcerpt(m)?' · 原文节选':'')+(m.at?'  '+shortDate(m.at,true):'')+'\n'+m.text).join('\n\n');
}
function relations(note){
  return state.notes.filter(n=>n.id!==note.id&&(note.links.includes(n.id)||n.links.includes(note.id)));
}
function conversationTimeline(note,headingTag){
  const related=relations(note);
  if(!related.length)return [];
  // Only compare directly linked notes. A back-link does not imply a reading direction.
  const entries=[note,...related].map(n=>({n,at:firstMessageAt(n)}));
  const currentAt=entries[0].at;
  const dated=entries.filter(e=>e.at!==null).sort((a,b)=>a.at-b.at);
  const undated=entries.filter(e=>e.at===null);
  const heading=el(headingTag,dated.length>1?'话题顺序':'相关对话','timeline-heading');
  const parts=[heading];
  function labelFor(at,current){
    if(dated.length>1&&at===dated[0].at){
      const first=dated[1].at===at?'并列最早':'本组最早';
      return current?first+' · 正在阅读':first;
    }
    if(current)return '正在阅读';
    if(at===null||currentAt===null)return '相关讨论';
    if(at===currentAt)return '同时开始';
    return at<currentAt?'此前讨论':'后来讨论';
  }
  function row({n,at}){
    const current=n.id===note.id;
    const item=el('li',undefined,'timeline-step');
    if(current)item.setAttribute('aria-current','page');
    const meta=el('div',undefined,'timeline-meta');
    meta.append(el('span',labelFor(at,current)));
    if(at!==null){
      const time=el('time',conversationTime(at));
      time.dateTime=new Date(at).toISOString();
      time.title=shortDate(at,true);
      meta.append(time);
    }
    const title=current?el('span',n.title):button(n.title,()=>{done();openNote(n.id);});
    title.className='relation';
    title.dataset.id=n.id;
    item.append(meta,title);
    return item;
  }
  if(dated.length){
    heading.append(el('small','按原话时间'));
    const list=el('ol',undefined,'conversation-timeline');
    list.append(...dated.map(row));
    parts.push(list);
  }
  if(undated.length){
    const list=el('ul',undefined,'undated-relations');
    list.append(...undated.map(row));
    parts.push(el('p','顺序未定 · 缺少原话时间','timeline-note'),list);
  }
  return parts;
}
function display(){
  const note=chosen();
  state.editor=null;
  resetMatch();
  layout(note?'read':'empty');
  nav();
  if(!note){
    $('subject').textContent=$('subject').title='';
    $('text').replaceChildren();
    $('related').replaceChildren();
    $('related').hidden=true;
    document.title='对话手记';
    history.replaceState(null,'',location.pathname+location.search);
    $('emptyMessage').textContent=window.Handset?'从电脑带来已有笔记，或在这里记下第一段对话。':'新建对话，粘贴你想保留的原话。';
    $('first').hidden=false;
    $('pairFirst').hidden=!window.Handset;
    return;
  }
  document.title=note.title+' · 对话手记';
  history.replaceState(null,'','#note/'+encodeURIComponent(note.id));
  $('subject').textContent=note.title;
  $('subject').title=note.title;
  draw(note);
  window.scrollTo(0,0);
  refreshRelations(note);
}
function refreshRelations(note){
  const parts=conversationTimeline(note,'h2');
  $('related').replaceChildren(...parts);
  $('related').hidden=!parts.length;
  syncOutline();
}
function directory(){
  const note=chosen();
  const items=[];
  let count=0,current;
  for(const {role,indices} of readingGroups(note)){
    const i=indices[0],entry=$('turn-'+i);
    if(role==='user'){
      const text=indices.map(index=>{
        const copy=$('turn-'+index).cloneNode(true);
        // For annotations, use the question rather than the long passage it quotes.
        copy.querySelectorAll('blockquote').forEach(q=>q.remove());
        const m=note.messages[index];
        return readingText(copy).trim()||(m.display||m.text).trim();
      }).join(' … ');
      const pick=button('',()=>{done();jump(i);},'pick');
      pick.append(el('small',String(++count).padStart(2,'0')),el('span',text));
      pick.title=text;
      if(entry.getBoundingClientRect().top<innerHeight*.4)current=pick;
      items.push(pick);
    }else if(indices.reduce((n,k)=>n+note.messages[k].text.length,0)>4000){
      const headings=indices.flatMap(k=>Array.from($('turn-'+k).querySelectorAll(':scope > :is(h1,h2)')));
      if(!headings.length)continue;
      const parts=el('details',undefined,'headings');
      parts.append(el('summary','回复中的 '+headings.length+' 个小节'));
      for(const h of headings){
        parts.append(button(readingText(h),()=>{done();h.scrollIntoView();},'sectionLink'));
      }
      items.push(parts);
    }
  }
  if(current)current.setAttribute('aria-current','true');
  items.push(...conversationTimeline(note,'h3'));
  return {items,current};
}
let outlineClosed=false;
function syncOutline(){
  const dock=!state.editor&&wide.matches&&!$('read').hidden;
  $('outline').hidden=!dock||outlineClosed;
  $('turnList').title=dock?(outlineClosed?'显示目录':'收起目录'):'对话目录';
  if(dock)$('turnList').setAttribute('aria-expanded',String(!outlineClosed));
  else $('turnList').removeAttribute('aria-expanded');
  $('outline').replaceChildren();
  if($('outline').hidden)return;
  const {items,current}=directory();
  $('outline').append(el('h3','我的提问'),...items);
  if(current)$('outline').scrollTop=Math.max(0,current.offsetTop-90);
}
wide.onchange=syncOutline;
$('turnList').onclick=()=>{
  if(wide.matches){
    keepPlace(()=>{outlineClosed=!outlineClosed;syncOutline();});
    return;
  }
  const {items,current}=directory();
  modal('对话目录',items,[
    button('回到开头',()=>{done();window.scrollTo(0,0);}),
    button('到末尾',()=>{done();window.scrollTo(0,document.body.scrollHeight);})
  ]);
  current?.scrollIntoView({block:'nearest'});
};

// Use the same paragraph as a visual anchor when wrapping or font metrics change.
function keepPlace(change){
  const body=$('read').getBoundingClientRect();
  const target=document.elementFromPoint(body.left+body.width/2,innerHeight*.4);
  const block=target?.closest('.turn .prose > *');
  const top=block?.getBoundingClientRect().top;
  change();
  if(block?.isConnected)window.scrollBy(0,block.getBoundingClientRect().top-top);
}
$('options').addEventListener('click',e=>{
  if(e.target.closest('button'))$('options').hidePopover();
},true);
$('progressToggle').onclick=()=>{
  const center=document.elementFromPoint(innerWidth*.64,innerHeight*.5);
  const anchor=center?.closest('.turn:not(.progress) .prose > *');
  const top=anchor?.getBoundingClientRect().top;
  setProgress(!state.showProgress);
  if(anchor)window.scrollBy(0,anchor.getBoundingClientRect().top-top);
};
$('source').onclick=()=>copyView('手记原文','按原顺序显示收录的发言，节选已标注。',transcript(chosen()));
function layout(mode) {
  const writing=mode==='write';
  $('workspace').classList.toggle('composing',writing);
  $('empty').hidden=mode!=='empty';
  $('read').hidden=mode==='empty';
  $('write').hidden=$('writeActions').hidden=!writing;
  $('trash').disabled=writing;
  $('readActions').hidden=mode!=='read';
  $('return').hidden=mode!=='read'||!state.trail.length;
  if(!writing){
    $('reader').hidden=$('subject').hidden=false;
    $('titleSlot').hidden=$('staged').hidden=true;
    $('text').hidden=false;
    $('messages').replaceChildren();
    $('heading').value=$('draftText').value='';
  }
  if(mode!=='read'){$('outline').hidden=true;resetMatch();}
}
function readingPosition(){
  return {id:state.id,top:scrollY,progress:state.showProgress};
}
function restorePosition(position){
  if(!position||position.id!==state.id)return;
  setProgress(position.progress);
  window.scrollTo(0,position.top);
}
function rememberPosition(){
  if(state.id)state.trail=[...state.trail,state.editor?.position||readingPosition()].slice(-40);
}
async function openNote(id,back=false) {
  if(!chosen(id)){notify('找不到关联的对话，请刷新列表。');return;}
  if(state.busy||(state.editor?.dirty&&!await leave()))return;
  const previous=back?state.trail.pop():null;
  if(!back&&id!==state.id)rememberPosition();
  state.id=id;
  $('layout').classList.remove('show');
  display();
  restorePosition(previous);
  return true;
}
async function refresh(preferred) {
  const {notes}=await api('dialogues');
  state.notes=notes.sort(sortNotes);
  state.trail=state.trail.filter(t=>chosen(t.id));
  state.id=chosen(preferred)?.id || chosen('notes')?.id || state.notes[0]?.id || null;
  display();
}
function destination(){
  if(!location.hash.startsWith('#note/'))return {};
  const [id,section]=location.hash.slice(6).split('/');
  try{return {id:decodeURIComponent(id),section};}catch{return {};}
}
function goToSection({id,section}){
  if(id!==state.id||!/^h[1-3]-[1-9]\d*$/.test(section))return;
  const [tag,n]=section.split('-');
  const heading=$('text').querySelectorAll('.assistant .prose > '+tag)[Number(n)-1];
  if(!heading)return;
  history.replaceState(null,'','#note/'+encodeURIComponent(id)+'/'+section);
  heading.scrollIntoView();
}
function firstNote(){
  const target=destination();
  refresh(target.id).then(()=>goToSection(target)).catch(e=>{$('emptyMessage').textContent=e.message;});
}
window.addEventListener('hashchange',async()=>{
  if(state.exited)return;
  const target=destination();
  if(!target.id||!chosen(target.id))return;
  if(!await openNote(target.id)){
    history.replaceState(null,'','#note/'+encodeURIComponent(state.id));
    return;
  }
  goToSection(target);
});
$('lookup').oninput=()=>{resetMatch();nav();$('list').scrollTop=0;};
$('lookup').onkeydown=e=>{
  if(e.key==='Enter'&&!e.isComposing)$('list').querySelector('button')?.click();
};
$('return').onclick=()=>openNote(state.trail.at(-1).id,true);
$('text').onclick=e=>{
  const anchor=e.target.closest('[data-note]');
  if(anchor){e.preventDefault();openNote(anchor.dataset.note);}
};
const narrow=matchMedia('(max-width:850px)');
function sidebar(open) {
  $('layout').classList.toggle('show',open&&narrow.matches);
  $('layout').classList.toggle('collapsed',!open&&!narrow.matches);
}
$('openSearch').onclick=()=>{sidebar(true);$('lookup').select();};
$('toggle').onclick=()=>sidebar(narrow.matches?!$('layout').classList.contains('show'):$('layout').classList.contains('collapsed'));
$('shade').onclick=$('closeShelf').onclick=()=>sidebar(false);
narrow.onchange=()=>$('layout').classList.remove('collapsed','show');
$('refresh').onclick=async()=>{
  if(!await leave())return;
  const position=readingPosition();
  try {await refresh(state.id);restorePosition(position);notify('已重新读取本机笔记');} catch(e){notify(e.message);}
};
function ask(title,detail,label,danger=false){
  const box=$('confirmBox');
  if(box.open)return Promise.resolve(false);
  $('confirmTitle').textContent=title;
  $('confirmInfo').textContent=detail;
  $('accept').textContent=label;
  $('accept').classList.toggle('danger',danger);
  $('stay').onclick=()=>box.close('stay');
  $('accept').onclick=()=>box.close('accept');
  box.returnValue='';
  return new Promise(resolve=>{
    box.onclose=()=>resolve(box.returnValue==='accept');
    box.showModal();
  });
}
function discard(){
  return ask('放弃修改？','还没有保存的内容将会丢失。','放弃修改');
}
function leave(){
  return !state.busy&&(!state.editor?.dirty||discard());
}
function modal(title,nodes,actions=[]) {
  $('dialogTitle').textContent=title;
  $('dialogContent').replaceChildren(...nodes);
  $('dialogActions').replaceChildren(...actions);
  if(!$('dialog').open)$('dialog').showModal();
  $('dialogContent').scrollTop=0;
}
async function done(){
  if(state.dialogDirty&&!await discard())return;
  state.dialogDirty=false;
  $('dialogContent').oninput=null;
  $('dialog').onkeydown=null;
  $('dialog').setAttribute('closedby','any');
  $('dialog').close();
}
$('dialog').oncancel=e=>{e.preventDefault();if(!state.busy)done();};
$('closeDialog').onclick=()=>{if(!state.busy)done();};
$('dialog').addEventListener('click',e=>{
  if(e.target.closest('a[data-note]'))e.preventDefault();
});
function paper(html) {
  const view=el('article',undefined,'prose');
  view.innerHTML=html;
  return view;
}

// Keep draft messages separate from the saved transcript and its display HTML.
const input=$('draftText');
const roles=document.querySelector('.composer .speakers');
function setRole(control,role){
  control.dataset.value=role;
  for(const b of control.children)b.setAttribute('aria-pressed',b.dataset.role===role);
}
function setSpeaker(role){
  setRole(roles,role);
  input.placeholder=role==='user'?'粘贴我的原话…':'粘贴助手的回复…';
}
function nextRole(){
  const {base,messages}=state.editor;
  const last=messages.at(-1)??base?.messages.findLast(m=>!m.hidden&&m.role!=='progress');
  setSpeaker(last?.role==='user'?'assistant':'user');
}
roles.onclick=e=>{
  const role=e.target.closest('button')?.dataset.role;
  if(!role)return;
  setSpeaker(role);
  input.focus();
};
function updateDraft(){
  const d=state.editor;
  if(!d)return;
  const {base,messages,links,group}=d;
  const count=messages.length;
  const start=!base&&!count;
  const pending=!!input.value.trim();
  const hasTitle=!!$('heading').value.trim();
  d.dirty=!!(input.value||count||$('heading').value!==(base?.title||'')||
    group!==(base?.group||'未分组')||links.size!==(base?.links.length||0)||
    base?.links.some(id=>!links.has(id)));
  $('warn').hidden=true;
  $('stage').disabled=!pending;
  $('save').disabled=(!base&&!count&&!pending)||!d.dirty;
  $('save').title=!hasTitle?'填写标题后保存':'保存对话 (Ctrl+S)';
  $('staged').hidden=!count;
  $('draftCount').textContent=count+' 条待保存';
  $('reader').hidden=start;
  $('intro').hidden=$('subject').hidden=!start;
  $('titleSlot').hidden=start;
  const host=start?$('intro'):$('titleSlot');
  if($('heading').parentElement!==host)host.append($('heading'));
  $('group').querySelector('span').textContent=group;
  $('group').title='分组 · '+group;
  const visibleLinks=Array.from(links,id=>chosen(id)?.title).filter(Boolean);
  $('associations').querySelector('span').textContent='关联对话'+(visibleLinks.length?' · '+visibleLinks.length:'');
  $('associations').title=visibleLinks.join('\n')||'关联对话';
}
function bottom(){
  $('reader').scrollTop=$('reader').scrollHeight;
}
function atBottom(){
  const scroll=$('reader');
  return scroll.scrollHeight-scroll.clientHeight-scroll.scrollTop<12;
}
function makeDraftTurn(message){
  const turn=el('section',undefined,'turn '+message.role);
  turn.setAttribute('aria-label',speaker[message.role]+'的草稿');
  const raw=el('article',message.text,'prose pending-text');
  const bar=el('div',undefined,'row message-bar');
  const edit=action('pen','编辑草稿',()=>{
    const area=el('textarea',undefined,'raw editable');
    area.setAttribute('aria-label','修改发言');
    area.value=message.text;
    const chooser=roles.cloneNode(true);
    setRole(chooser,message.role);
    chooser.onclick=e=>{
      const b=e.target.closest('button');
      if(b){setRole(chooser,b.dataset.role);state.dialogDirty=true;}
    };
    editableDialog('编辑草稿',[chooser,area],()=>area.value.trim()&&(()=>{
      const changed=message.role!==chooser.dataset.value;
      message.role=chooser.dataset.value;
      message.text=area.value;
      if(changed&&!input.value&&state.editor.messages.at(-1)===message)nextRole();
      const next=makeDraftTurn(message);
      turn.replaceWith(next);
      next.scrollIntoView({block:'nearest'});
      updateDraft();
    }),[],'完成');
    area.focus();
  });
  const remove=action('trash','移除草稿',async()=>{
    if(!await ask('移除这条草稿？','这条发言还没有保存。','移除'))return;
    const d=state.editor;
    d.messages.splice(d.messages.indexOf(message),1);
    turn.remove();
    if(!input.value)nextRole();
    updateDraft();
    input.focus();
  });
  bar.append(edit,remove);
  turn.append(raw,bar);
  // A slow or failed preview must never replace a newer edit or affect saving.
  const {text}=message;
  api('preview',{raw:text}).then(({html})=>{
    if(!raw.isConnected)return;
    const atEnd=atBottom();
    raw.replaceWith(messageBody({text,html}));
    if(atEnd)bottom();
  }).catch(()=>{raw.title='暂时无法预览，显示原文';});
  return turn;
}
function currentMessage(){
  return {role:roles.dataset.value,text:input.value};
}
function stage(){
  if(!state.editor||state.busy||!input.value.trim())return;
  const message=currentMessage();
  state.editor.messages.push(message);
  $('messages').append(makeDraftTurn(message));
  input.value='';
  nextRole();
  updateDraft();
  bottom();
  input.focus();
}
async function writing(isNew) {
  if(!await leave())return;
  $('layout').classList.remove('show');
  const base=isNew?null:chosen();
  state.editor={base,dirty:false,position:state.editor?.position||readingPosition(),
    group:base?.group||'未分组',links:new Set(base?.links),messages:[]};
  $('heading').value=base?.title||'';
  $('subject').textContent=$('subject').title='新建对话';
  document.title=(base?'追加 · '+base.title:'新建对话')+' · 对话手记';
  $('messages').replaceChildren();
  $('text').hidden=!base;
  input.value='';
  layout('write');
  nav();
  nextRole();
  updateDraft();
  window.scrollTo(0,0);
  bottom();
  (isNew?$('heading'):input).focus({preventScroll:true});
}
$('heading').oninput=updateDraft;
$('heading').onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)input.focus();};
// Keep the last reply in view when pasting a long message, unless reading higher up.
input.onbeforeinput=()=>{state.editor.followEnd=atBottom();};
input.oninput=()=>{
  updateDraft();
  if(state.editor?.followEnd)bottom();
};
input.onkeydown=e=>{
  if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)&&!e.isComposing){e.preventDefault();stage();}
};
$('stage').onclick=stage;
$('newNote').onclick=$('first').onclick=()=>writing(true);
$('smallEdit').onclick=$('edit').onclick=()=>writing(false);
$('cancel').onclick=async()=>{
  if(!await leave())return;
  const position=state.editor.position;
  display();
  restorePosition(position);
};
function draft(){
  const {group,messages,links}=state.editor;
  const pending=currentMessage();
  return {title:$('heading').value.trim(),group,links:[...links],
    messages:pending.text.trim()?[...messages,pending]:[...messages]};
}
async function saveNote(asNew=false){
  if(state.busy||!state.editor)return;
  const {base,position}=state.editor;
  const payload=draft();
  if(!state.editor.dirty&&!asNew)return;
  if(!payload.title){$('heading').focus();notify('请填写标题');return;}
  if((!base||asNew)&&!payload.messages.length){notify('请先粘贴至少一条原话');return;}
  if(base&&!asNew)Object.assign(payload,{id:base.id,version:base.version});
  const oldCount=asNew?0:base?.messages.length||0;
  state.busy=true;
  $('titleSlot').inert=$('reader').inert=$('write').inert=true;
  $('save').disabled=true;
  try{
    const {id}=await api('dialogue',payload);
    if(state.id&&state.id!==id)rememberPosition();
    state.editor=null;
    $('lookup').value='';
    layout('empty');
    $('emptyMessage').textContent='已保存，正在重新加载…';
    await refresh(id);
    if(payload.messages.length)jump(oldCount);
    else if(!asNew)restorePosition(position);
    notify('已保存');
  }catch(e){
    if(!state.editor){$('emptyMessage').textContent='已保存。请刷新页面。';return;}
    if(e.status===409||e.status===404){
      modal('原文已经变化',[el('p','本次粘贴的内容还在。可以先另存为独立对话，或保留草稿并核对原文。'),
        rawBox(payload.messages.map(m=>speaker[m.role]+'\n'+m.text).join('\n\n'),'待追加的内容')],
        [button('保留草稿',done),button('另存为新对话',()=>{done();saveNote(true);},'primary')]);
    }else{$('warn').hidden=false;$('warn').textContent=e.message;notify(e.message);}
  }finally{
    $('titleSlot').inert=$('reader').inert=$('write').inert=false;
    state.busy=false;$('save').disabled=false;
  }
}
$('save').onclick=()=>saveNote();
window.addEventListener('beforeunload',e=>{
  if(state.dialogDirty||state.editor?.dirty||state.busy){e.preventDefault();e.returnValue='';}
});
document.addEventListener('keydown',e=>{
  if(state.exited||e.defaultPrevented||$('dialog').open||$('confirmBox').open)return;
  if(e.key==='Escape'&&!$('options').matches(':popover-open')){
    if($('lookup').value){e.preventDefault();endSearch();}
    else $('layout').classList.remove('show');
  }
  if(!(e.ctrlKey||e.metaKey)||e.isComposing)return;
  if(e.key.toLowerCase()==='s'&&state.editor){e.preventDefault();saveNote();}
  if(e.key.toLowerCase()==='k'){e.preventDefault();sidebar(true);$('lookup').select();}
});
function rawBox(value, label) {
  const input=el('textarea',undefined,'raw');
  input.value=value;
  input.readOnly=true;
  input.spellcheck=false;
  input.setAttribute('aria-label',label);
  return input;
}
function copyView(title,description,value){
  const area=rawBox(value,title);
  modal(title,[el('p',description,'hint'),area],[button('选中全文',()=>area.select()),button('完成',done,'primary')]);
  area.focus();
  area.select();
  return area;
}
$('revisions').onclick=async()=>{
  const base=chosen();
  try {
    const {history:revs}=await api('history?id='+encodeURIComponent(base.id));
    if(base!==chosen()||state.editor)return;
    if(!revs.length){
      modal('历史版本',[el('p','这篇笔记只有当前版本。通过手记保存修改后，上一个版本会出现在这里。')]);
      return;
    }
    const versions=el('div',undefined,'versions');
    const preview=rawBox('','历史原文');
    const body=el('div',undefined,'history-body');
    body.append(versions,preview);
    let revision;
    const restore=button('恢复此版本',async()=>{
      if(state.busy||!await ask('恢复这个版本？','当前内容会保留在历史版本中。','恢复'))return;
      state.busy=true;
      body.inert=restore.disabled=true;
      try{
        const {note}=await api('restore',{id:base.id,key:revision.key,version:base.version});
        done();
        await refresh(note.id);notify('已恢复对话');
      }catch(err){
        done();notify(err.message);
      }finally{state.busy=false;restore.disabled=false;}
    },'primary');
    revs.forEach((rev,i)=>{
      const row=button('',()=>{
        revision=rev;
        versions.querySelector('[aria-current]')?.removeAttribute('aria-current');
        row.setAttribute('aria-current','true');
        preview.value=rev.raw;
        preview.scrollTop=0;
      });
      row.append(el('span','版本 '+(revs.length-i)),el('small',shortDate(rev.saved,true)+' 前'));
      versions.append(row);
    });
    versions.firstChild.click();
    modal('历史版本',[body],[button('关闭',done),restore]);
  }catch(e){notify(e.message);}
};
$('help').onclick=()=>{
  if(window.Handset)return mobileHelp();
  const items=[
    ['记录','在「新建」或「追加」里选择发言人，粘贴原话。Ctrl + Enter 添加一条并切换发言人，Enter 换行。Ctrl + S 连同输入框中的原话一起保存。'],
    ['让 Codex 记录','在 Codex 中讨论后说「记一下笔记」。也可指定「$conversation-notebook 把刚才的讨论记下来」。默认只收讨论原话，略过派工和执行进度。'],
    ['分篇','同一问题的追问和纠正留在一起。想单独查找的新问题可以另起一篇，在输入框下选择「关联对话」。'],
    ['连续阅读','同一次发言的相邻节选合在一起显示。底部复制合并后的阅读稿，「原文节选」查看原话，铅笔可选择要编辑的一段。'],
    ['数学公式','用 \\(x^2\\) 或 $x^2$ 写行内公式，用 \\[\\frac{a}{b}\\] 或 $$…$$ 单独成行。添加一条后可预览，长公式可以左右滑动。'],
    ['设备同步','手机和平板可分别配对。电脑点「设备同步 → 显示二维码」，安卓手记点「电脑同步」。新设备扫码配对，核对 6 位数字后确认。换网络时可扫码重连。'],
    ['话题顺序','在目录里找「本组最早」，点标题从头读起。「正在阅读」标出当前篇。顺序取自每篇可见原话的最早时间，缺少时间的篇单独列出。'],
    ['删除对话','右键点击对话标题，选「删除对话」。也可用右上角「···」。需要找回时，在左下角「回收站」点恢复。'],
    ['修改','右键左侧对话可以重命名、移动分组。右键正文或点发言末尾的铅笔可编辑。原文始终保留，在右上角「···」可恢复已移除的发言。'],
    ['找回一句话','按 Ctrl K 搜索，点一条结果直接看原句。上下箭头可以在当前对话的命中位置之间切换。点「目录」跳到提问、长回复的小节或相关对话。'],
    ['查看原文','把鼠标移到发言上，点下方的「原文」或复制图标。右上「···」里可以查看完整原文、显示进度消息或恢复历史版本。'],
    ['本机保存','对话保存在 notes，旧稿在 history。手记不会自动收集聊天或连接模型。退出服务前请先保存所有窗口。']
  ];
  const stop=button('退出本机服务',async()=>{
    if(!await leave()||!await ask('退出本机服务？','其他手记窗口会断开连接，手机和平板同步将暂停。请先保存所有窗口的草稿。','退出服务'))return;
    try {
      await api('quit',{});
      state.exited=true;
      state.endSync?.();
      narrow.onchange=wide.onchange=null;
      clearTimeout(timeout);
      await done();
      state.editor=null;state.notes=[];state.trail=[];
      const page=$('exitPage').content.cloneNode(true);
      for(const node of page.querySelectorAll('[data-icon]'))icon(node,node.dataset.icon);
      page.querySelector('header').append(brandTitle,$('appearance'));
      document.title='已退出 · 对话手记';
      document.body.replaceChildren(page);
      document.querySelector('.goodbye h1').focus();
    } catch(e) {done();notify(e.message);}
  });
  modal('使用说明',items.flatMap(([title,body])=>[el('h3',title),el('p',body)]),[stop,button('知道了',done,'primary')]);
};
// Edits are a reading copy. The original stays available through 原文.
function editableDialog(title,fields,save,extra=[],label='保存'){
  const error=el('p','','form-error');
  error.setAttribute('role','alert');
  const submit=button(label,async()=>{
    if(state.busy)return;
    error.textContent='';
    const payload=save();
    if(!payload){error.textContent='请先填写内容。';return;}
    state.busy=true;
    submit.disabled=true;
    try{
      await payload();
      state.dialogDirty=false;
      done();
    }catch(e){error.textContent=e.message;}
    finally{state.busy=false;submit.disabled=false;}
  },'primary');
  modal(title,[...fields,error],[...extra,button('取消',done),submit]);
  $('dialog').setAttribute('closedby','closerequest');
  $('dialogContent').oninput=e=>{if(e.target.type!=='search')state.dialogDirty=true;};
  $('dialog').onkeydown=e=>{
    if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='s'&&!e.isComposing){
      e.preventDefault();e.stopPropagation();submit.click();
    }
  };
}
function choices(placeholder){
  const search=el('input');
  search.type='search';
  search.placeholder=placeholder;
  search.setAttribute('aria-label',placeholder);
  search.autocomplete='off';
  const list=el('div',undefined,'choices');
  return {search,list};
}
function option(name,selected,onPick,glyph){
  const row=icon(button('',onPick),glyph);
  row.append(el('span',name,'spacer'),icon(el('i'),'tick'));
  row.setAttribute('aria-pressed',selected);
  return row;
}
function chooseGroup(value,apply,label){
  const {search,list}=choices('查找或新建分组');
  search.maxLength=60;
  const groups=[...new Set([value,...state.notes.map(n=>n.group),'未分组'])];
  function filter(){
    const name=search.value.trim();
    const pick=g=>{search.value=g;$('dialogActions').lastChild.click();};
    list.replaceChildren();
    if(name&&!groups.includes(name))list.append(option('新建「'+name+'」',false,()=>pick(name),'plus'));
    for(const g of groups){
      if(norm(g).includes(norm(name)))list.append(option(g,g===value,()=>pick(g),'folder'));
    }
  }
  editableDialog(label,[search,list],()=>()=>{
    const name=search.value.trim()||value;
    if(name!==value)return apply(name);
  },[], '确定');
  search.oninput=filter;
  search.onkeydown=e=>{
    if(e.key==='Enter'&&!e.isComposing){e.preventDefault();$('dialogActions').lastChild.click();}
  };
  filter();
  search.focus();
}
$('group').onclick=()=>chooseGroup(state.editor.group,g=>{
  state.editor.group=g;
  updateDraft();
},'选择分组');
$('associations').onclick=()=>{
  const d=state.editor;
  const selected=new Set(d.links);
  const {search,list}=choices('搜索对话标题或分组');
  const notes=state.notes.filter(n=>n.id!==d.base?.id);
  const apply=button('完成',()=>{
    d.links=selected;
    done();
    updateDraft();
  },'primary');
  const count=()=>{
    const n=notes.filter(note=>selected.has(note.id)).length;
    apply.textContent=n?'完成 · '+n:'完成';
  };
  function filter(){
    list.replaceChildren();
    for(const n of notes){
      if(!norm(n.title+n.group).includes(norm(search.value)))continue;
      const row=option(n.title,selected.has(n.id),()=>{
        if(selected.has(n.id))selected.delete(n.id);else selected.add(n.id);
        row.setAttribute('aria-pressed',selected.has(n.id));
        count();
      },'chat');
      row.querySelector('span').append(el('small',n.group));
      list.append(row);
    }
    if(!list.children.length)list.append(el('p',notes.length?'未找到对话':'还没有其他对话','hint'));
  }
  search.oninput=filter;
  modal('关联对话',[search,list],[button('取消',done),apply]);
  search.focus();
  filter();
  count();
};
function editMeta(note,field){
  if(state.editor||state.busy)return;
  async function save(value){
    const item=await api('metadata',{id:note.id,version:note.version,[field]:value});
    Object.assign(note,item);
    nav();
    if(chosen()===note){
      $('subject').textContent=$('subject').title=item.title;
      document.title=item.title+' · 对话手记';
    }
    for(const relation of document.querySelectorAll('.relation')){
      if(relation.dataset.id===item.id)relation.textContent=item.title;
    }
    notify('已保存');
  }
  if(field==='group'){chooseGroup(note.group,save,'移动到分组');return;}
  const fieldTitle=el('input');
  fieldTitle.value=note.title;
  fieldTitle.maxLength=160;
  fieldTitle.setAttribute('aria-label','对话标题');
  editableDialog('重命名对话',[fieldTitle],()=>fieldTitle.value.trim()&&(()=>save(fieldTitle.value.trim())));
  fieldTitle.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();$('dialogActions').lastChild.click();}};
  fieldTitle.select();
}
async function revise(note,index,operation,value){
  const position=readingPosition();
  await api('revise',{id:note.id,version:note.version,index,action:operation,text:value});
  state.dialogDirty=false;
  done();
  try{
    await refresh(note.id);
    restorePosition(position);
    notify(operation==='hide'?'已从阅读页移除，原话仍保留':'已保存');
  }catch{notify('保存成功，请刷新手记。');}
}
function editMessage(i){
  const note=chosen(),m=note.messages[i];
  const area=el('textarea',undefined,'raw editable');
  area.value=m.display??m.text;
  area.setAttribute('aria-label','编辑正文');
  const extras=[];
  if(m.edit!==undefined)extras.push(button('还原原文',async()=>{
    if(!state.busy&&await ask('还原原文？','阅读页将重新显示最初的发言。','还原'))runRevision(i,'reset');
  }));
  editableDialog('编辑这条发言',[
    el('p','保存后显示修改稿，原始发言可随时查看。','hint'),area
  ],()=>area.value.trim()&&(()=>revise(note,i,'edit',area.value)),extras);
  area.focus();
}
async function runRevision(i,op){
  if(state.busy)return;
  if(op==='hide'&&!await ask('移除这条发言？','原文会保留，可从「已移除的发言」恢复显示。','移除'))return;
  state.busy=true;
  try{await revise(chosen(),i,op);}
  catch(e){if($('dialog').open)$('dialogContent').append(el('p',e.message,'form-error'));else notify(e.message);}
  finally{state.busy=false;}
}
$('removed').onclick=()=>{
  modal('已移除的发言',chosen().messages.flatMap((m,i)=>{
    if(!m.hidden)return [];
    const row=el('div',undefined,'row hidden-row');
    row.append(el('span',speaker[m.role]+' · '+(m.display||m.text).slice(0,80),'spacer'),button('恢复显示',()=>runRevision(i,'show')));
    return [row];
  }));
};
async function deleteNote(note){
  if(!note||state.busy||state.editor)return;
  if(!await ask('删除「'+note.title+'」？','整篇对话将移入回收站，可以随时恢复。','删除对话',true))return;
  state.busy=true;
  try{
    await api('trash',{id:note.id,version:note.version});
    const index=state.notes.findIndex(n=>n.id===note.id);
    state.notes=state.notes.filter(n=>n.id!==note.id);
    state.trail=state.trail.filter(t=>t.id!==note.id);
    if(state.id===note.id){
      state.id=(state.notes[index]||state.notes.at(-1))?.id||null;
      $('lookup').value='';
      display();
    }else{
      nav();
      $('return').hidden=!state.trail.length;
      refreshRelations(chosen());
    }
    notify('已移至回收站');
  }catch(e){
    notify(e.status===404?'未找到对话，请重新读取本机笔记。':e.message);
  }finally{state.busy=false;}
}
$('trashCurrent').onclick=()=>deleteNote(chosen());
$('trash').onclick=async()=>{
  if(state.busy||state.editor)return;
  const status=el('p','正在读取…','hint');
  modal('回收站',[status]);
  try{
    const {items}=await api('trash');
    if(!status.isConnected||!$('dialog').open)return;
    if(!items.length){status.textContent='回收站为空';return;}
    const rows=items.map(item=>{
      const row=el('div',undefined,'row trash-row');
      const summary=el('div',item.title,'spacer');
      summary.append(el('small',item.group+' · '+shortDate(item.deleted,true)+' 删除'));
      const restore=icon(button('恢复',async()=>{
        if(state.busy)return;
        state.busy=restore.disabled=true;
        try{
          await api('recover',{id:item.id,key:item.key});
          done();
          $('layout').classList.remove('show');
          $('lookup').value='';
          try{await refresh(item.id);notify('已恢复对话');}
          catch{notify('已恢复，请刷新页面。');}
        }catch(e){
          status.hidden=false;
          status.textContent=e.status===404?'这篇对话已不在回收站，请重新打开回收站。':e.message;
        }finally{state.busy=restore.disabled=false;}
      }),'history');
      row.append(summary,restore);
      return row;
    });
    status.hidden=true;
    $('dialogContent').append(...rows);
  }catch(e){status.textContent=e.message;}
};
const menu=$('contextActions');
function popMenu(e,items){
  e.preventDefault();
  const position=e.currentTarget?.getBoundingClientRect();
  const x=e.detail===0&&e.type==='click'?position.left:e.clientX;
  const y=e.detail===0&&e.type==='click'?position.bottom:e.clientY;
  menu.replaceChildren(...items.map(([label,fn,name,style])=>icon(button(label,()=>{
    menu.hidePopover();
    fn();
  },style),name)));
  menu.showPopover();
  const w=menu.offsetWidth,h=menu.offsetHeight;
  menu.style.left=Math.max(6,Math.min(x,innerWidth-w-8))+'px';
  menu.style.top=Math.max(6,Math.min(y,innerHeight-h-8))+'px';
  menu.firstChild.focus({preventScroll:true});
}
menu.onkeydown=e=>{
  if(!['ArrowUp','ArrowDown'].includes(e.key))return;
  e.preventDefault();
  const bs=[...menu.children];
  bs[(bs.indexOf(document.activeElement)+(e.key==='ArrowUp'?-1:1)+bs.length)%bs.length].focus();
};
$('list').oncontextmenu=e=>{
  if(state.busy||state.editor)return;
  const b=e.target.closest('button[data-id]');
  if(!b)return;
  const note=chosen(b.dataset.id);
  popMenu(e,[
    ['打开对话',()=>b.click(),'chat'],
    ['重命名',()=>editMeta(note,'title'),'pen'],
    ['移动分组',()=>editMeta(note,'group'),'shelf'],
    ['追加原话',async()=>{if(await openNote(note.id))writing(false);},'plus'],
    ...(window.Handset?[]:[['复制对话链接',()=>copyText(location.origin+'/#note/'+encodeURIComponent(note.id),'链接'),'link']]),
    ['删除对话',()=>deleteNote(note),'trash','danger']
  ]);
};
$('text').oncontextmenu=e=>{
  const turn=e.target.closest('.prose[id]')||e.target.closest('.turn')?.querySelector('.prose[id]');
  if(!turn||state.editor||state.busy)return;
  messageMenu(e,Number(turn.id.slice(5)));
};
function messageMenu(e,i){
  if(state.editor||state.busy)return;
  const m=chosen().messages[i];
  const items=[
    ['编辑正文',()=>editMessage(i),'pen'],
    ['复制这条原话',()=>copyText(m.text,'原话'),'copy'],
    [isExcerpt(m)?'查看原文节选':'查看原文',()=>copyView(isExcerpt(m)?'原文节选':'消息原文',speaker[m.role]+(m.at?' · '+shortDate(m.at,true):''),m.text),'eye'],
    ['从阅读页移除',()=>runRevision(i,'hide'),'close']
  ];
  const selection=getSelection().toString();
  if(selection)items.unshift(['复制选中文字',()=>copyText(selection,'选中文字'),'copy']);
  popMenu(e,items);
}
if(window.Handset) mobileSetup();
else desktopSync();
firstNote();

function desktopSync(){
  const entry=$('deviceSync');
  let lastChange,view,loaded=false,mode='start',ticket,requestId=0;
  const status=()=>api('mobile',{action:'status'});
  const fingerprint=s=>JSON.stringify([
    s.devices?.map(d=>[d.id,d.name,d.host,d.warnings]),s.pendingId,s.confirmPC,s.expired,s.qrId,s.notice
  ]);
  function cancelTicket(){
    requestId++;
    const current=ticket;
    ticket=null;
    if(current)return api('mobile',{action:'cancelQR',qrId:current.qrId}).catch(()=>{});
  }
  $('dialog').addEventListener('close',()=>{view=null;cancelTicket();});
  window.addEventListener('pagehide',()=>{
    if(ticket)fetch('/api/mobile',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({action:'cancelQR',qrId:ticket.qrId}),keepalive:true}).catch(()=>{});
  });
  function qrImage(payload){
    const matrix=qrcode(0,'M');
    matrix.addData(payload);
    matrix.make();
    const n=matrix.getModuleCount();
    const canvas=el('canvas',undefined,'pair-qr');
    canvas.width=canvas.height=(n+8)*8;
    canvas.setAttribute('aria-label','用自己的安卓设备扫描连接码');
    const ctx=canvas.getContext('2d');
    ctx.fillStyle='white';ctx.fillRect(0,0,canvas.width,canvas.height);
    ctx.fillStyle='black';
    for(let r=0;r<n;r++)for(let c=0;c<n;c++)
      if(matrix.isDark(r,c))ctx.fillRect((c+4)*8,(r+4)*8,8,8);
    return canvas;
  }
  async function invite(local='',refresh=false){
    const id=++requestId;
    const lead=el('p','正在准备二维码…','device-status');
    view=null;ticket=null;
    modal('设备同步',[lead]);
    try{
      const s=await api('mobile',{action:'qr',local,refresh});
      if(id!==requestId||!lead.isConnected||!$('dialog').open){
        if(s.qrId)api('mobile',{action:'cancelQR',qrId:s.qrId}).catch(()=>{});
        return;
      }
      ticket=s;mode='qr';
      show(s);
    }catch(e){
      if(id!==requestId||!$('dialog').open)return;
      lead.textContent=e.message;
      $('dialogActions').replaceChildren(button('返回',()=>switchMode('start')),button('手动配对',()=>switchMode('manual')),button('重试',()=>invite()));
    }
  }
  async function switchMode(next){
    const task=cancelTicket();
    view=null;mode=next;
    await task;
    if($('dialog').open)show(await status());
  }
  function show(s){
    if(!Array.isArray(s.devices)||s.blocked){
      view=null;
      modal('设备同步',[el('p',s.blocked?s.message:'请先保存草稿，点「使用说明 → 退出本机服务」，再重新打开原来的「对话手记.exe」。原手机不用解绑。')],[button('知道了',done,'primary')]);
      return;
    }
    const msg=el('p','','device-status'),error=el('p','','form-error');
    const body=[msg],actions=[],updates=[];
    const here=view={node:msg,key:fingerprint(s),update:v=>updates.forEach(fn=>fn(v))};
    error.hidden=true;
    async function run(action,data={}){
      if(here.working||here!==view)return;
      here.working=true;
      error.hidden=true;
      const buttons=[...$('dialog').querySelectorAll('button:enabled:not(#closeDialog)')];
      buttons.forEach(b=>b.disabled=true);
      if(action==='pair'){
        msg.textContent='正在连接设备，短暂中断时会自动重试…';
        here.inputs.forEach(input=>input.disabled=true);
      }
      try{
        const next=await api('mobile',{action,...data});
        if(view!==here||!$('dialog').open)return;
        mode='start';
        show(next);
        if(action==='now'||action==='all')notify('已请求同步');
      }catch(e){
        if(action==='pair'){
          msg.textContent='手动添加设备';
          here.inputs.forEach(input=>input.disabled=false);
        }
        error.textContent=e.message;
        error.hidden=false;
        buttons.forEach(b=>b.disabled=false);
      }finally{here.working=false;}
    }
    const back=()=>switchMode('start');
    const manual=()=>switchMode('manual');
    const privacy='同步全部在用对话，包括隐藏发言和编辑稿。不传历史版本和旧回收站。';
    function addressInput(value=''){
      const host=el('input');
      host.value=value;
      host.placeholder='仅这台设备开热点时可留空';
      host.setAttribute('aria-label','设备局域网地址');
      host.autocomplete='off';
      return host;
    }
    if(s.check){
      msg.textContent=s.expired?'核对已超时':'正在添加'+s.name;
      if(!s.expired){
        body.push(el('strong',s.check,'pair-code'),el('p',s.confirmPC?
          '请核对新设备显示的数字，一致才在电脑上确认，再在新设备上点「允许配对」。':
          '请在新设备核对以上数字，一致才点「允许配对」。'),el('p',privacy));
      }
      actions.push(button('取消配对',()=>run('forget',{id:s.pendingId})));
      if(s.confirmPC&&!s.expired)actions.push(button('数字一致',()=>run('confirmPC',{id:s.pendingId,check:s.check}),'primary'));
    }else if(ticket&&ticket.qrId===s.qrId){
      const canvas=qrImage(ticket.qr),timer=el('p','','qr-timer');
      const hotspot=button('通过手机热点连接',async()=>{
        hotspot.disabled=true;
        try{
          const next=await api('mobile',{action:'hotspot',qrId:current.qrId});
          if(view===here)here.update(next);
        }catch(e){
          error.textContent=e.message;
          error.hidden=false;
          hotspot.disabled=false;
        }
      });
      const current=ticket;
      here.count=()=>{
        const remain=Math.max(0,Math.ceil(current.expires-Date.now()/1000));
        timer.textContent=remain?'剩余 '+Math.floor(remain/60)+':'+String(remain%60).padStart(2,'0')+
          ' · 每次仅连接一台设备':'二维码已过期，请刷新';
        canvas.hidden=!remain;
        hotspot.hidden=!remain;
      };
      updates.push(v=>{
        msg.textContent=v.message;
        hotspot.disabled=!!v.hotspotBusy;
        here.count();
      });
      body.push(el('p','打开安卓手记 → 电脑同步。新设备选「扫码配对」，已配对设备选「扫码重连」。'),canvas,timer);
      hotspot.classList.add('hotspot-connect');
      body.push(el('p','换网后请刷新二维码。若电脑连的是扫码手机的热点，扫码无响应时可点下方按钮。请保持手机手记在前台。'),hotspot);
      if(s.paired)body.push(el('p','已配对设备也会通过原地址核对。若换网后地址已变且扫码没响应，可返回「管理 → 更新地址并同步」。'));
      if(ticket.interfaces.length>1){
        const pick=el('select',undefined,'qr-local');
        pick.setAttribute('aria-label','电脑连接热点的网卡');
        for(const addr of ticket.interfaces)pick.append(new Option(addr,addr,false,addr===ticket.local));
        pick.onchange=()=>invite(pick.value);
        body.push(el('p','连接失败时，切换电脑连接热点的网卡：'),pick);
      }
      actions.push(button('返回',back),button('手动配对',manual),button('刷新二维码',()=>invite(current.local,true)));
    }else if(mode==='manual'){
      const host=addressInput(),code=el('input');
      code.placeholder='例如 12AB 34CD 56EF 7890';
      code.setAttribute('aria-label','设备显示的配对码');
      code.autocomplete='off';code.maxLength=24;
      msg.textContent='手动添加设备';
      body.push(el('p','在安卓手记点「电脑同步 → 手动配对」，保持该页面打开。'),el('h3','设备显示的 16 位码'),code,
        el('h3','设备局域网地址'),host,el('p','电脑连接本手机的热点时可留空，其他情况填设备显示的 IPv4 地址。'));
      actions.push(button('返回',back),button('扫码配对',()=>invite()),button('配对设备',()=>run('pair',{host:host.value,code:code.value}),'primary'));
      here.focus=code;
      here.inputs=[code,host];
    }else{
      msg.textContent=s.devices.length?'手机和平板通过这台电脑同步。':'连接你的手机或平板';
      body.push(el('p','使用同一热点或 Wi-Fi，保持安卓手记在前台。新设备首次扫码需要核对数字，已配对设备扫码即可重连。'));
      if(s.notice&&!s.qrId)body.push(el('p',s.notice,'sync-notice'));
      for(const d of s.devices)body.push(deviceRow(d,run,updates,addressInput));
      if(!s.devices.length)body.push(el('p',privacy));
      actions.push(button('手动配对',manual));
      if(s.devices.length>1)actions.push(button('全部同步',()=>run('all')));
      actions.push(button('显示二维码',()=>invite(),'primary'));
    }
    here.update(s);
    modal('设备同步',[...body,error],actions);
    here.focus?.focus();
  }
  function deviceRow(d,run,updates,addressInput){
    const row=el('section',undefined,'device-row'),main=el('div',undefined,'device-line');
    const info=el('div'),status=el('p',undefined,'hint'),last=el('p',undefined,'hint');
    info.append(el('strong',d.name),status,last);
    const now=button('立即同步',()=>run('now',{id:d.id}));
    const details=el('div',undefined,'device-options');
    details.hidden=true;
    const manage=button('管理',()=>{
      details.hidden=!details.hidden;
      manage.textContent=details.hidden?'管理':'收起';
      manage.setAttribute('aria-expanded',String(!details.hidden));
    });
    manage.setAttribute('aria-expanded','false');
    main.append(info,now,manage);
    row.append(main);
    if(d.warnings?.length){
      const list=el('details');
      list.append(el('summary','已保留不同版本 · '+d.warnings.length),...d.warnings.map(t=>el('p',t)),
        button('知道了',()=>run('dismiss',{id:d.id})));
      row.append(list);
    }
    const name=el('input'),host=addressInput(d.host);
    name.value=d.name;
    name.maxLength=24;
    name.setAttribute('aria-label','设备名称');
    const line=(input,btn)=>{
      const group=el('div',undefined,'device-line');
      group.append(input,btn);
      return group;
    };
    const forget=button('解除配对',async()=>{
      if(await ask('解除与「'+d.name+'」的配对？','仅停止这台设备的同步，其他设备不受影响。已保存的笔记会保留，请在这台设备上也解除配对。','解除配对',true))
        run('forget',{id:d.id});
    },'danger');
    const edit=button('更新地址并同步',()=>run('now',{id:d.id,host:host.value}));
    details.append(el('label','设备名称'),line(name,button('保存名称',()=>run('rename',{id:d.id,name:name.value}))),
      el('label','局域网 IPv4 地址'),line(host,edit),el('p','换网络后也可扫码重连，无需解除配对。','hint'),forget);
    row.append(details);
    updates.push(v=>{
      const item=v.devices.find(x=>x.id===d.id);
      if(!item)return;
      status.textContent=item.busy?'同步中…':item.queued?'等待同步':item.message;
      last.textContent=[item.last?'上次成功：'+shortDate(item.last,true):'',item.address].filter(Boolean).join(' · ');
      now.disabled=edit.disabled=forget.disabled=item.busy;
    });
    return row;
  }
  async function poll(){
    if(document.hidden||state.exited)return;
    try{
      const active=view;
      const s=await status();
      if(state.exited)return;
      entry.lastChild.textContent=s.expired?'核对超时':s.pendingId?'等待设备核对':
        s.warnings.length?'设备同步 · 请查看':s.devices?.length?'设备同步 · '+s.devices.length:'设备同步';
      entry.title=s.message||s.notice||'';
      if(lastChange===undefined)lastChange=s.changed;
      if(s.changed!==lastChange&&!state.editor&&!state.busy&&!$('dialog').open&&!state.search){
        const pos=readingPosition();
        const result=await api('dialogues');
        if(state.exited||state.editor||state.busy||$('dialog').open||state.search)return;
        state.notes=result.notes.sort(sortNotes);
        state.trail=state.trail.filter(t=>chosen(t.id));
        state.id=chosen(pos.id)?.id||state.notes[0]?.id||null;
        display();restorePosition(pos);lastChange=s.changed;
        notify('已收到设备修改');
      }
      if(active&&view===active&&!view.working&&!$('confirmBox').open&&view.node.isConnected&&$('dialog').open){
        if(view.key!==fingerprint(s)){
          if(ticket&&s.qrId!==ticket.qrId){ticket=null;mode='start';}
          show(s);
        }else view.update(s);
      }
      loaded=true;
    }catch{if(!loaded)entry.title='请重新启动手记服务以使用设备同步';}
  }
  entry.onclick=async()=>{
    mode='start';
    try{show(await status());}
    catch{modal('设备同步',[el('p','当前窗口还在使用旧服务。请先保存草稿，再点「使用说明 → 退出本机服务」，然后重新打开原来的「对话手记.exe」。')],[button('知道了',done,'primary')]);}
  };
  const countdown=setInterval(()=>{if(ticket&&view?.node.isConnected&&$('dialog').open)view.count?.();},1000);
  const polling=setInterval(poll,1600);
  state.endSync=()=>{clearInterval(countdown);clearInterval(polling);view=ticket=null;};
  poll();
}
