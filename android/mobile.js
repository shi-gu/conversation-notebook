'use strict';
// Runs only in the APK: the asset reader never fetches markdown or scripts remotely.
const renderPhone=window.markdownit('commonmark',{html:false,maxNesting:24}).enable(['table','strikethrough']);
// Match formatting.py before Markdown can consume TeX escaping and line breaks.
const mathClosers={'\\(':'\\)','\\[':'\\]','$$':'$$','$':'$'};
renderPhone.inline.ruler.before('escape','formula',(state,silent)=>{
  const {src,pos:start,posMax}=state;
  if(src[start]!=='\\'&&src[start]!=='$')return false;
  let opener=src.slice(start,start+2);
  if(!mathClosers[opener])opener=src[start];
  const closer=mathClosers[opener];
  if(!closer)return false;
  const first=start+opener.length,limit=Math.min(posMax,first+8192);
  if(first>=limit||(opener==='$'&&/\s/.test(src[first])))return false;
  let pos=first;
  while(pos<limit){
    if(src.startsWith(closer,pos)&&pos+closer.length<=limit)break;
    if(src[pos]==='`'||(opener==='$'&&src[pos]==='\n'))return false;
    pos+=src[pos]==='\\'?2:1;
  }
  if(pos>=limit||!src.slice(first,pos).trim())return false;
  const end=pos+closer.length;
  if(opener==='$'&&(/\s/.test(src[pos-1])||(end<posMax&&/\d/.test(src[end]))||
      /^[0-9][0-9,.]*(?:[，。；、！？：]|[\u4e00-\u9fff]|\s+[a-zA-Z]{2,}\b)/.test(src.slice(first,pos))))return false;
  if(!silent)state.push('formula','span',0).content=src.slice(start,end);
  state.pos=end;
  return true;
});
renderPhone.block.ruler.before('fence','formula',(state,start,end,silent)=>{
  const begin=state.bMarks[start]+state.tShift[start];
  const opener=state.src.slice(begin,state.eMarks[start]).trimEnd();
  if((opener!=='$$'&&opener!=='\\[')||state.sCount[start]-state.blkIndent>=4)return false;
  for(let line=start+1;line<end;line++){
    const pos=state.bMarks[line]+state.tShift[line];
    if(state.eMarks[line]-begin>8192)return false;
    if(!state.isEmpty(line)&&state.sCount[line]<state.blkIndent)return false;
    if(state.src.slice(pos,state.eMarks[line]).trimEnd()!==mathClosers[opener])continue;
    if(line===start+1)return false;
    if(!silent){
      state.line=line+1;
      const token=state.push('formula','span',0);
      token.map=[start,state.line];
      token.content=state.getLines(start,state.line,state.blkIndent,false).trim();
    }
    return true;
  }
  return false;
},{alt:['paragraph']});
renderPhone.renderer.rules.formula=(tokens,i)=>{
  const token=tokens[i];
  return '<span class="formula">'+renderPhone.utils.escapeHtml(token.content)+'</span>'+(token.block?'\n':'');
};
renderPhone.renderer.rules.image=(tokens,i)=>renderPhone.utils.escapeHtml('〔图片 · '+(tokens[i].content||'未加载')+'〕');
renderPhone.renderer.rules.link_open=(tokens,i,options,env,self)=>{
  const link=tokens[i],href=link.attrGet('href')||'';
  if(/^(?:\.\/)?[\w-]+\.md$/.test(href)){
    const id=href.replace(/^\.\//,'').slice(0,-3);
    link.attrSet('data-note',id);
    link.attrSet('href','#note/'+id);
  }else link.attrSet('href','#');
  return self.renderToken(tokens,i,options);
};
function device(action,check){
  return nativeRead('device',{action,check});
}
function nativeRead(route,data){
  const answer=JSON.parse(window.Handset.request(route,data===undefined?'':JSON.stringify(data)));
  if(answer.error&&answer.status)throw Object.assign(new Error(answer.error),{status:answer.status});
  return answer;
}
function mobileRequest(route,data){
  if(route==='preview')return {html:renderPhone.render(data.raw)};
  const value=nativeRead(route,data);
  // Metadata updates must not replace the already-rendered message array.
  if(route==='metadata')delete value.messages;
  if(route==='dialogues'){
    for(const n of value.notes)for(const m of n.messages){
      m.display=m.edit??m.display??m.text;
      m.html=renderPhone.render(m.display);
    }
  }
  return value;
}
function mobileHelp(){
  modal('使用说明',[
    el('h3','随手记下原话'),el('p','点左上角打开列表，选「新建」。分别粘贴问题和回复，点「添加一条」切换发言人。右上角保存整篇。'),
    el('h3','数学公式'),el('p','用 \\(x^2\\) 或 $x^2$ 写行内公式，用 \\[\\frac{a}{b}\\] 或 $$…$$ 单独成行。添加一条后可预览，长公式可以左右滑动。'),
    el('h3','查看文字图'),el('p','点图或右上角的放大图标。双指缩放，单指拖动，双击切换细节与适宽。返回时保留原来的阅读位置。'),
    el('h3','查找与修改'),el('p','放大镜可以搜标题和正文。「目录」里有我的提问和话题顺序。同源节选连续显示，点铅笔选段编辑，原话保留。长按标题可以改名或移动分组。'),
    el('h3','与电脑同步'),el('p','在电脑「设备同步」显示二维码。本机点「电脑同步 → 扫码配对」，核对两边数字后确认。已配对可「扫码重连」。手机和平板的修改通过电脑同步，连接时让手记留在前台。'),
    el('h3','数据保存在本机'),el('p','删除的对话可以从回收站恢复。仅有一份时，卸载或清除应用数据会丢失笔记。请先同步并备份。')
  ],[button('知道了',done,'primary')]);
}

// Keep the real characters and text offsets: search, selection and copy use them.
// Some Android fallback fonts draw box characters as full-width Chinese glyphs.
// Allocate one column per stroke and two per CJK character, even on those phones.
function columnText(code){
  const text=code.textContent,parts=document.createDocumentFragment();
  for(const run of text.match(/[\u2500-\u257f]+|[\u2e80-\u9fff\uf900-\ufaff\uff01-\uff60]+|[^\u2500-\u257f\u2e80-\u9fff\uf900-\ufaff\uff01-\uff60]+/gu)||[]){
    if(/^[\u2500-\u257f]/.test(run)){
      const cells=el('span',undefined,'strokes');
      cells.style.width=run.length+'ch';
      cells.append(el('span',run));
      parts.append(cells);
    }else if(/^[\u2e80-\u9fff\uf900-\ufaff\uff01-\uff60]/.test(run))parts.append(el('span',run,'han'));
    else parts.append(run);
  }
  code.replaceChildren(parts);
}
function mobileCode(box,pre,code,lang,wrap){
  const diagram=/^(text|txt|plaintext|ascii|plain|diagram)$/.test(lang)&&
    /[\u2500-\u257f]|^\s*(?:[↑↓↕⇩⇧]|[+|]--|\|\s*$)/m.test(code.textContent);
  const open=e=>openCodeView(pre,code,diagram,e);
  const expand=action('expand',diagram?'放大文字图':'放大代码',open);
  const head=box.querySelector('.code-head');
  head.insertBefore(expand,head.lastChild);
  if(!diagram)return;
  box.classList.add('diagram');
  const label=head.querySelector('span');
  label.dataset.language='文字图';
  label.setAttribute('aria-label','文字图');
  wrap.remove();
  columnText(code);
  pre.onclick=e=>{if(!getSelection().toString())open(e);};
  // Observe the width only; setting the fitted height also delivers a resize.
  new ResizeObserver(()=>fitDiagram(pre)).observe(pre);
}
function fitDiagram(pre){
  const width=pre.clientWidth;
  if(!width||pre.fitWidth===width)return;
  const code=pre.firstElementChild;
  if(!pre.fitWidth){
    const run=code.querySelector('.strokes');
    if(run&&run.firstChild.offsetWidth){
      code.style.setProperty('--stroke-scale',run.getBoundingClientRect().width/run.firstChild.getBoundingClientRect().width);
    }
  }
  pre.fitWidth=width;
  const scale=Math.min(1,(width-1)/Math.max(1,code.offsetWidth));
  code.style.transform='scale('+scale+')';
  pre.style.height=Math.ceil(code.offsetHeight*scale)+'px';
}
function openCodeView(pre,source,diagram,event){
  const pane=el('div',undefined,'zoom-pane');
  const sheet=el('div',undefined,'zoom-sheet');
  const code=source.cloneNode(true);
  code.style.removeProperty('transform');
  sheet.append(code);
  pane.append(sheet);
  const box=pre.getBoundingClientRect();
  const tapped=event.currentTarget===pre;
  const top=tapped?event.clientY:Math.max(box.top,innerHeight/2);
  const anchor=Math.min(1,Math.max(0,(top-box.top)/box.height));
  const minus=action('minus','缩小',()=>scaleAt(scale/1.3));
  const plus=action('plus','放大',()=>scaleAt(scale*1.3));
  const percent=button('100%',()=>scaleAt(1),'zoom-percent');
  percent.setAttribute('aria-label','恢复原始大小');
  const fit=button('适宽',()=>scaleAt(fitted),'zoom-fit');
  modal(diagram?'文字图':'代码',[pane],[minus,percent,plus,fit]);

  // Resize the scrollable sheet, not the document. Keep the same character under
  // the gesture midpoint; CSS transforms by themselves leave unscaled scroll extents.
  const pad=12,w=code.offsetWidth,h=code.offsetHeight;
  let scale=1,fitted=1,left=pad,viewWidth,viewHeight;
  function point(x,y){
    return [(pane.scrollLeft+x-left)/scale,(pane.scrollTop+y-pad)/scale];
  }
  function scaleAt(next,x=pane.clientWidth/2,y=pane.clientHeight/2,origin=point(x,y)){
    scale=Math.min(4,Math.max(fitted,next));
    const width=Math.max(pane.clientWidth,Math.ceil(w*scale)+2*pad);
    left=(width-w*scale)/2;
    sheet.style.width=width+'px';
    sheet.style.height=Math.ceil(h*scale)+2*pad+'px';
    code.style.transform='translate('+left+'px,'+pad+'px) scale('+scale+')';
    pane.scrollLeft=origin[0]*scale+left-x;
    pane.scrollTop=origin[1]*scale+pad-y;
    percent.textContent=Math.round(scale*100)+'%';
    minus.disabled=scale<=fitted;
    plus.disabled=scale>=4;
    fit.setAttribute('aria-pressed',scale===fitted);
  }
  function layoutView(){
    const width=pane.clientWidth,height=pane.clientHeight;
    if(!width||!height||(width===viewWidth&&height===viewHeight))return;
    const origin=viewWidth?point(viewWidth/2,viewHeight/2):[w/2,anchor*h];
    const fitWidth=scale===fitted;
    fitted=Math.min(1,(width-2*pad)/Math.max(w,1));
    scaleAt(fitWidth?fitted:scale,width/2,height/2,origin);
    viewWidth=width;viewHeight=height;
  }
  layoutView();
  const observer=new ResizeObserver(layoutView);
  observer.observe(pane);
  $('dialog').addEventListener('close',()=>observer.disconnect(),{once:true});

  let pinch,tap,previous;
  function midpoint([a,b]){
    const rect=pane.getBoundingClientRect();
    return {x:(a.clientX+b.clientX)/2-rect.left,y:(a.clientY+b.clientY)/2-rect.top,
      distance:Math.max(1,Math.hypot(a.clientX-b.clientX,a.clientY-b.clientY))};
  }
  pane.addEventListener('touchstart',e=>{
    if(e.touches.length===1){
      tap={x:e.touches[0].clientX,y:e.touches[0].clientY,at:e.timeStamp};
      return;
    }
    e.preventDefault();
    tap=previous=null;
    const {x,y,distance}=midpoint(e.touches);
    pinch={start:scale,distance,origin:point(x,y)};
  },{passive:false});
  pane.addEventListener('touchmove',e=>{
    if(!pinch||e.touches.length<2)return;
    e.preventDefault();
    const {x,y,distance}=midpoint(e.touches);
    scaleAt(pinch.start*distance/pinch.distance,x,y,pinch.origin);
  },{passive:false});
  pane.addEventListener('touchend',e=>{
    pinch=null;
    const t=e.changedTouches[0];
    if(!tap||e.touches.length||e.timeStamp-tap.at>260||Math.hypot(t.clientX-tap.x,t.clientY-tap.y)>10)return;
    if(previous&&tap.at-previous.at<330&&Math.hypot(previous.x-tap.x,previous.y-tap.y)<32){
      const rect=pane.getBoundingClientRect();
      scaleAt(scale>fitted?fitted:Math.max(1.4,fitted*2),tap.x-rect.left,tap.y-rect.top);
      previous=null;
    }else previous=tap;
    tap=null;
  });
  pane.ontouchcancel=()=>{pinch=tap=previous=null;};
}
function mobileBack(){
  if($('confirmBox').open){$('stay').click();return true;}
  if($('dialog').open){$('closeDialog').click();return true;}
  for(const node of [menu,$('options')]){
    if(node.matches(':popover-open')){node.hidePopover();return true;}
  }
  if($('layout').classList.contains('show')){sidebar(false);return true;}
  if(state.editor){$('cancel').click();return true;}
  if(state.search){endSearch();return true;}
  if(state.trail.length){$('return').click();return true;}
  return false;
}
function mobileSetup(){
  document.documentElement.classList.add('handheld');
  const entry=$('deviceSync');
  entry.lastChild.textContent='电脑同步';
  entry.querySelector('path').setAttribute('d','M3 4H21V16H3Z M12 16V20 M8 20H16');
  $('lookup').placeholder='搜索标题或原话';
  $('pairFirst').className='from-pc';
  $('first').textContent='新建对话';
  let view,changed=device('state').changed;
  const snapshot=s=>[s.paired,s.check,s.code,s.enrolling,s.listening,s.error,s.warning,s.last,s.qr,s.pcConfirmed,s.syncedWhileScanning].join('|');
  function show(s){
    const lead=el('p',s.error||(
      s.syncedWhileScanning?'已通过原配对同步，正在核对二维码…':
      s.paired&&s.qr?'正在重连电脑…':
      s.paired?(s.listening?(s.last?'已配对，正在接收电脑更新':'已配对，等待首次同步'):'接收已暂停'):
      s.check?'核对两端数字':s.qr?'正在连接电脑…':s.enrolling?'在电脑上输入配对码':'把电脑上的手记带到本机'),'device-status');
    const fields=[lead],actions=[];
    view={lead,key:snapshot(s)};
    async function act(action){
      if(action==='forget'&&s.paired&&!await ask('解除电脑配对？','两端已保存的笔记都会保留。请在电脑上也解除配对。','解除配对',true))return;
      try{
        const next=device(action,s.check);
        if(action==='forget')done();
        else if(action==='scan')return;
        else show(next);
      }catch{lead.textContent='操作未完成，请关闭后重试。';}
    }
    if(s.check){
      const waiting=s.qr&&!s.pcConfirmed;
      fields.push(el('p',waiting?'数字一致时，先在电脑点「数字一致」。':s.qr?'电脑已确认。核对无误后，在这里允许配对。':'仅当电脑显示相同的核对码时允许。'),el('strong',s.check,'pair-code'),
        el('p','将双向同步全部在用对话，包括原话、隐藏发言和编辑稿。不传历史版本和以往回收站。'));
      const allow=button(waiting?'等待电脑确认':'允许配对',()=>act('allow'),'primary');
      allow.disabled=waiting;
      actions.push(button('拒绝',()=>act('cancel')),allow);
    }else if(s.qr&&s.paired){
      if(s.syncedWhileScanning)fields.push(el('p','上次同步成功：'+shortDate(s.last,true)));
      fields.push(el('p','请保持电脑二维码和本机手记打开。电脑也会用原配对地址尝试联系本机，取消不会解除配对。'));
      actions.push(button('取消重连',()=>act('cancel')));
    }else if(s.qr){
      fields.push(el('p','请保持本页面打开。电脑连的是本机热点时，若扫码没反应，在电脑二维码下点「通过手机热点连接」。其他网络可用「手动配对」。'));
      actions.push(button('取消',()=>act('cancel')),button('手动配对',()=>act('begin')));
    }else if(s.enrolling){
      const key=s.code?s.code.match(/.{1,4}/g).join(' '):'正在准备…';
      fields.push(el('strong',key,'pair-code'),el('p','在电脑「设备同步 → 手动配对」输入上面 16 位字符和下方本机地址。仅本机开热点时地址可留空。请在 3 分钟内操作。'));
      actions.push(button('取消配对',()=>act('cancel')));
    }else if(!s.paired){
      fields.push(el('p','电脑和本机连上同一热点或 Wi-Fi，在电脑「设备同步」里显示二维码。'),
        el('p','用本机相机扫码，不会保存照片。没有相机权限也可以手动配对。'));
      actions.push(button('手动配对',()=>act('begin')),button('扫码配对',()=>act('scan'),'primary'));
    }else{
      if(s.last)fields.push(el('p','上次同步成功：'+shortDate(s.last,true)));
      if(s.last&&(s.incoming||s.outgoing))fields.push(el('p','本次收到 '+s.incoming+' 篇，发出 '+s.outgoing+' 篇。'));
      fields.push(el('p','手记在前台时自动同步，无需反复扫码。换网络后连不上时，可在电脑「设备同步」显示二维码，再用本机扫码重连。'));
      if(s.warning)fields.push(el('p',s.warning),button('知道了',()=>act('dismiss')));
      actions.push(button('解除配对',()=>act('forget'),'danger'));
      if(!s.listening)actions.push(button('重新接收',()=>act('listen')));
      actions.push(button('扫码重连',()=>act('scan'),'primary'));
    }
    if((s.paired||(s.enrolling&&!s.qr&&!s.check))&&s.addresses?.length){
      fields.push(el('h3','本机局域网地址'),el('p',s.addresses.join('  /  ')));
    }
    modal('电脑同步',fields,actions);
  }
  entry.onclick=$('pairFirst').onclick=()=>{
    sidebar(false);show(device('details'));
  };
  async function check(){
    if(document.hidden)return;
    const s=device('state');
    if(view?.lead.isConnected&&$('dialog').open){
      if(snapshot(s)!==view.key&&!$('confirmBox').open)show(device('details'));
    }
    if(changed!==s.changed&&!state.editor&&!state.busy&&!$('dialog').open&&!state.search&&!$('confirmBox').open){
      const pos=readingPosition();
      await refresh(state.id);
      restorePosition(pos);
      changed=s.changed;
      notify('已收到电脑上的修改');
    }
  }
  setInterval(check,1200);
  document.addEventListener('visibilitychange',check);
  $('dialog').addEventListener('close',check);
  if(typeof HTMLElement.prototype.showPopover!=='function'){
    $('emptyMessage').textContent='请更新 Android System WebView 后再打开手记。';
    throw new Error('WebView 114+ required');
  }
}
