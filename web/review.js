'use strict';

// Original message blocks remain the only source for quotations.
function createReview(){
  const panel=$('reviewPanel'),toggle=$('reviewToggle');
  const pathPanel=$('evolutionPanel'),pathToggle=$('evolutionToggle');
  const screens={
    tree:{panel,toggle,name:'复习树',icon:'tree'},
    evolution:{panel:pathPanel,toggle:pathToggle,name:'思路演变',icon:'evolution'}
  };
  let mode='',readY=0,last=null,marked=null,timer,outline='',pathIndex=0;
  const stopGraphs=[];
  const active=()=>!!mode;
  const view=()=>mode==='evolution'&&pathIndex?'evolution-'+(pathIndex+1):mode;
  const compact=s=>s.replace(/\s+/g,' ').trim();
  const clip=(s,max)=>s.length>max?s.slice(0,max).trimEnd()+'…':s;
  function source(i){
    return $('turn-'+i)?.querySelector('.prose');
  }
  function locate(number,needle){
    const entry=$('turn-'+(number-1));
    if(!entry||entry.hidden||entry.classList.contains('progress'))return;
    const scope=source(number-1);
    const matches=[...scope.querySelectorAll('p,li,td,th,pre,h1,h2,h3,h4,h5,h6')]
      .filter(n=>n.textContent.includes(needle));
    return matches.find(n=>!matches.some(other=>n!==other&&n.contains(other)))||null;
  }
  function guided(guide){
    if(!guide||!Array.isArray(guide.branches)||typeof guide.question!=='string')return;
    const branches=[];
    for(const b of guide.branches){
      if(!Array.isArray(b)||typeof b[0]!=='string'||typeof b[1]!=='string'||!Array.isArray(b[2]))return;
      const leaves=[];
      for(const l of b[2]){
        if(!Array.isArray(l)||!Number.isInteger(l[0])||l[0]<1||l[0]>guide.through||
           !l[1]||!l[2]||!l[3]||!l.slice(1).every(s=>typeof s==='string'))return;
        const target=locate(l[0],l[3]);
        if(!target)return;
        leaves.push({label:l[1],text:l[2],target,needle:l[3]});
      }
      if(!leaves.length)return;
      branches.push({question:b[0],answer:b[1],leaves});
    }
    return branches.length?branches:null;
  }

  // New notes use visible excerpts. Never invent an answer for a question with no reply.
  function excerpts(note,start){
    const groups=[];
    let group;
    const clean=node=>compact(node.textContent);
    for(let i=start;i<note.messages.length;i++){
      const m=note.messages[i];
      if(m.hidden||m.role==='progress')continue;
      const body=source(i);
      const blocks=[...body.children].filter(clean);
      if(!blocks.length)continue;
      if(m.role==='user'||!group){
        const user=m.role==='user';
        const focus=blocks.filter(n=>n.matches('p, h1, h2, h3'));
        const question=focus.findLast(n=>/[?？]/.test(clean(n)))||focus[0]||blocks[0];
        group={question:user?clip(clean(question),84):'助手回复',answer:'',leaves:[],excerpt:true};
        groups.push(group);
        if(user){
          group.leaves.push({label:'查看提问原文',target:question,prompt:true});
          continue;
        }
      }
      const sections=[];
      let section;
      for(const block of blocks){
        const heading=block.matches('h1,h2,h3,h4,h5,h6');
        if(!section||heading){
          section={title:heading?block:null,parts:[]};
          sections.push(section);
        }
        if(!heading)section.parts.push(block);
      }
      for(const {title,parts} of sections){
        const point=parts.find(n=>n.matches('p')&&n.querySelector('strong')&&clean(n).length>10)
          ||parts.find(n=>n.matches('p,ul,ol,blockquote'))||parts[0]||title;
        const quote=clip(clean(point),100);
        if(!group.answer)group.answer=quote;
        const label=title?clip(clean(title),55):'回复';
        group.leaves.push({label,text:title===point?'':quote,target:point});
      }
    }
    return groups;
  }
  function clearMark(){
    clearTimeout(timer);
    marked?.classList.remove('review-mark');
    CSS.highlights?.delete('review-quote');
    marked=null;
  }
  function url(){
    history.replaceState(null,'','#note/'+encodeURIComponent(state.id)+(mode?'/'+view():''));
  }
  function setMode(next){
    mode=next;
    $('reader').hidden=active();
    $('workspace').classList.toggle('reviewing',active());
    for(const [key,screen] of Object.entries(screens)){
      const on=mode===key,button=screen.toggle;
      screen.panel.hidden=!on;
      button.setAttribute('aria-pressed',String(on));
    }
    $('rawToggle').setAttribute('aria-pressed',String(!mode));
    for(const b of $('list').querySelectorAll('.tree-open')){
      b.setAttribute('aria-pressed',String(mode==='tree'&&b.dataset.for===state.id));
    }
  }
  function close(){
    if(!active())return;
    const screen=screens[mode];
    screen.y=scrollY;
    setMode('');
    url();
    window.scrollTo(0,readY);
    screen.toggle.focus({preventScroll:true});
  }
  function phrase(target,needle){
    if(!needle)return;
    let start=target.textContent.indexOf(needle);
    if(start<0)return;
    let end=start+needle.length;
    const range=new Range(),walker=document.createTreeWalker(target,NodeFilter.SHOW_TEXT);
    while(walker.nextNode()){
      const node=walker.currentNode;
      if(start>=0&&start<node.length)range.setStart(node,start);
      if(end<=node.length){range.setEnd(node,end);return range;}
      start-=node.length;end-=node.length;
    }
  }
  function follow(b,target,needle){
    last?.removeAttribute('aria-current');
    last=b;
    b.setAttribute('aria-current','location');
    close();
    clearMark();
    const range=phrase(target,needle);
    if(range&&CSS.highlights)CSS.highlights.set('review-quote',new Highlight(range));
    else{
      marked=target;
      target.classList.add('review-mark');
    }
    const rect=(range||target).getBoundingClientRect();
    const cell=target.closest('.table-scroll,pre');
    if(cell){
      const bounds=cell.getBoundingClientRect();
      if(rect.left<bounds.left||rect.right>bounds.right)cell.scrollLeft+=rect.left-bounds.left-8;
    }
    const y=rect.top+scrollY;
    window.scrollTo(0,Math.max(0,y-Math.max($('bar').offsetHeight+32,innerHeight*.28)));
    timer=setTimeout(clearMark,4800);
  }

  function render(note){
    const guide=note.review;
    const treeSize=guide?.treeThrough;
    const through=Number.isInteger(treeSize)&&treeSize>0&&treeSize<=guide.through?treeSize:guide?.through;
    const branches=guide&&guided({...guide,through});
    const extra=excerpts(note,branches?through:0);
    const title=branches?note.review.question:note.title;
    const lines=[];
    const bar=el('div',undefined,'row review-tools');
    const name=icon(el('span',branches?'复习树':'复习树 · 原文摘录','spacer'),'tree');
    const expand=button('',()=>{
      const open=parts.some(p=>!p.open);
      for(const p of parts)p.open=open;
      update();
    });
    const copy=action('copy','复制文字树',()=>copyText((hasTree?'':title+'\n')+outline,'文字树'));
    const fold=button('只看问题',()=>{
      const recall=panel.classList.toggle('recalling');
      fold.setAttribute('aria-pressed',String(recall));
      fold.textContent=recall?'显示要点':'只看问题';
      for(const p of parts)p.open=false;
      update();
    });
    fold.setAttribute('aria-pressed','false');
    const parts=[];
    function update(){
      expand.textContent=parts.every(p=>p.open)?'全部收起':'全部展开';
    }
    bar.append(name,fold,expand,copy);
    panel.replaceChildren();
    const trees=Array.isArray(guide?.trees)?guide.trees.slice():[];
    // Preserve only the relationships explicitly curated in older guides.
    if(!trees.length&&branches){
      trees.push({title,fromBranches:true,topics:branches.map(b=>({
        title:b.question,leaves:b.leaves.map(l=>l.label)
      }))});
    }
    for(const [i,spec] of trees.entries()){
      try{
        stopGraphs.push(notebookMaps.knowledge(panel,spec,locate,follow,i));
        if(spec.fromBranches)continue;
        lines.push(spec.title);
        for(const topic of spec.topics)lines.push(topic.title,...topic.leaves.map(t=>'  · '+t));
        for(const local of spec.subtrees||[]){
          lines.push(local.title,local.root,...local.branches.map(([item,result])=>'  · '+item.replaceAll('|','')+' → '+result));
        }
        lines.push('');
      }catch(e){
        console.warn('该关系树暂时无法展示，保留下方原文入口。',e);
      }
    }
    const hasTree=!!panel.childElementCount;
    if(hasTree)name.lastChild.textContent='原话索引';
    const listTitle=el('h2',title);
    listTitle.hidden=hasTree;
    panel.append(bar,listTitle);
    function section(groups,caption){
      if(!groups.length)return;
      if(caption){
        panel.append(el('h3',caption,'extra-title'));
        lines.push('',caption);
      }
      const tree=el('div',undefined,'review-branches');
      groups.forEach(({question,answer,leaves,excerpt},i)=>{
        const tail=i===groups.length-1;
        lines.push((tail?'└─ ':'├─ ')+question+(answer&&!excerpt?'  '+answer:''));
        const node=el('details',undefined,'review-branch');
        if(excerpt)node.classList.add('excerpt');
        const summary=el('summary');
        const head=el('span',question,'review-question');
        if(answer)head.append(el('span',answer,'review-answer'));
        summary.append(head,icon(el('i'),'down'));
        const list=el('ul',undefined,'review-leaves');
        leaves.forEach(({label,text,target,needle,prompt},k)=>{
          const li=el('li');
          const leaf=button('',()=>follow(leaf,target,needle),'review-leaf');
          leaf.title='定位到对话原文';
          const body=el('span');
          body.append(el('strong',label));
          if(text)body.append('  '+text);
          leaf.append(body,icon(el('i'),'go'));
          li.append(leaf);
          list.append(li);
          if(!prompt)lines.push((tail?'   ':'│  ')+(k===leaves.length-1?'└─ ':'├─ ')+label+(text?'  '+text:''));
        });
        node.append(summary,list);
        parts.push(node);
        node.ontoggle=update;
        tree.append(node);
      });
      panel.append(tree);
    }
    if(branches)section(branches);
    section(extra,branches?'后续讨论 · 原文摘录':null);
    outline=(trees[0]?.fromBranches?title+'\n':'')+lines.join('\n');
    listTitle.classList.toggle('note-title',!branches);
    if(parts.length){
      parts[0].open=!hasTree;
      update();
    }else if(hasTree){
      bar.replaceChildren(copy);
    }else{
      bar.replaceChildren(name);
      panel.append(el('p','暂无可见的问答。','hint'));
    }
  }
  // These are reading notes with verbatim anchors. An unverified passage stays out.
  function pathsFor(guide){
    const paths=[];
    if(!Array.isArray(guide?.paths))return paths;
    for(const path of guide.paths){
      if(!path||typeof path.title!=='string'||typeof path.label!=='string'||
         !Array.isArray(path.steps)||!path.steps.length)continue;
      const steps=[];
      for(const row of path.steps){
        if(!Array.isArray(row))break;
        const [label,text,number,needle,ask]=row;
        if(!Number.isInteger(number)||number<1||number>guide.through||
           ![label,text,needle].every(s=>typeof s==='string'&&s.trim()))break;
        const target=locate(number,needle);
        if(!target)break;
        steps.push({label,text,target,needle,ask:typeof ask==='string'?ask:''});
      }
      if(steps.length===path.steps.length)paths.push({...path,steps});
    }
    return paths;
  }
  function recentTurns(note,start){
    const turns=[];
    note.messages.forEach((m,i)=>{
      if(i<start||m.hidden||m.role==='progress')return;
      const blocks=[...source(i).children].filter(n=>compact(n.textContent));
      if(!blocks.length)return;
      const ps=blocks.filter(n=>n.matches('p'));
      const user=m.role==='user';
      const lead=user?ps.findLast(n=>/[?？]/.test(n.textContent)):ps[0];
      const target=lead||ps[0]||blocks[0];
      turns.push({label:user?'我':'助手',text:clip(compact(target.textContent),150),target});
    });
    return turns;
  }
  function renderEvolution(note,index){
    const paths=pathsFor(note.review);
    const extra=recentTurns(note,paths.length?note.review.through:0);
    pathPanel.replaceChildren();
    try{
      stopGraphs.push(notebookMaps.evolution(pathPanel,note,paths,locate,follow));
    }catch(e){
      pathPanel.replaceChildren(el('p','思路图暂时无法展示，可在下方查阅原话。','hint'));
      console.warn('无法读取思路图',e);
    }
    // Keep anchored steps and later messages accessible without switching paths.
    const groups=paths.map(p=>({title:p.title,steps:p.steps}));
    if(extra.length)groups.push({title:paths.length?'后续讨论 · 原文摘录':'按发言顺序摘录',steps:extra});
    pathIndex=paths[index]?index:0;
    for(const [i,group] of groups.entries()){
      const part=el('details',undefined,'source-path');
      part.open=!note.review?.graph||index>0&&index===i;
      const summary=el('summary',group.title);
      const list=el('ol',undefined,'path-steps');
      for(const {label,text,target,needle,ask} of group.steps){
        const row=el('li');
        const link=button('',()=>follow(link,target,needle),'path-step');
        link.title='定位到对话原文';
        const head=el('span',undefined,'row path-head');
        head.append(el('strong',label,'spacer'),icon(el('span','原话','path-ref'),'go'));
        link.append(head,el('span',text,'path-text'));
        if(ask)link.append(el('span',ask,'source-ask'));
        row.append(link);
        list.append(row);
      }
      const copy=action('copy','复制思路演变',()=>copyText([group.title,...group.steps.map(s=>s.label+'\n'+s.text)].join('\n\n'),'思路演变'));
      part.append(summary,copy,list);
      pathPanel.append(part);
    }
    if(!groups.length&&!note.review?.graph)pathPanel.append(el('p','暂无可见的问答。','hint'));
  }
  function open(section='tree'){
    const note=chosen();
    const key=section.split('-')[0];
    if(!note||state.editor||mode===key)return;
    clearMark();
    if(mode)screens[mode].y=scrollY;
    else readY=scrollY;
    const screen=screens[key];
    setMode(key);
    if(!screen.panel.childElementCount){
      if(key==='tree')render(note);
      else renderEvolution(note,Number(section.split('-')[1]||1)-1);
    }
    url();
    window.scrollTo(0,screen.y||0);
    if(last&&screen.panel.contains(last)&&last.getClientRects().length)last.focus({preventScroll:true});
  }
  function reset(){
    for(const stop of stopGraphs.splice(0))stop();
    clearMark();
    last=null;
    pathIndex=readY=0;
    outline='';
    for(const screen of Object.values(screens)){
      screen.panel.replaceChildren();
      screen.y=0;
    }
    panel.classList.remove('recalling');
    setMode('');
  }
  for(const [key,screen] of Object.entries(screens)){
    screen.toggle.onclick=()=>open(key);
  }
  $('rawToggle').onclick=close;
  return {active,view,open,close,reset};
}
