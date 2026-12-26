'use strict';

// Diagrams are projections of the current guide. No HTML from guide files is inserted.
const notebookMaps=(()=>{
 const make=(tag,klass,content)=>el(tag,content,klass)
 const svg=(name,attrs,target)=>{
   const node=document.createElementNS('http://www.w3.org/2000/svg',name)
   for(const [key,value] of Object.entries(attrs))node.setAttribute(key,String(value))
   target.append(node)
   return node
 }
 function watch(box,draw){
   let width=0
   const refresh=()=>{
     if(box.clientWidth!==width){
       width=box.clientWidth
       if(width)draw()
     }
   }
   const observer=new ResizeObserver(refresh)
   observer.observe(box)
   refresh()
   return ()=>observer.disconnect()
 }
 function grid(rows){
   const table=make('table','gr-grid')
   const head=table.createTHead(),body=table.createTBody()
   rows.forEach((row,i)=>{
     const tr=(i?body:head).insertRow()
     for(const value of row)tr.append(el(i?'td':'th',value))
   })
   return table
 }
 function story(root,reading){
   if(!reading)return
   const {heading,paragraphs,pair=[],table,later}=reading
   if(!heading||!paragraphs?.length)return
   const intro=make('article','eq-reading cx-from')
   const quotes=make('div','eq-pair')
   for(const [speaker,before,quote] of pair){
     const row=el('div'),sentence=el('blockquote','……'+before)
     sentence.append(el('mark',quote),'。')
     row.append(el('span',speaker),sentence)
     quotes.append(row)
   }
   intro.append(el('h3',heading),el('p',paragraphs[0]),quotes)
   for(const p of paragraphs.slice(1))intro.append(el('p',p))
   root.append(intro)
   if(table?.length){
   const split=make('section','gr-block eq-table')
   split.append(el('h3','还有几条思路，当时走到了哪里？'),grid(table))
   root.append(split)
   }
   if(!later?.text?.length)return
   const end=make('article','eq-reading eq-later')
   end.append(make('span','eq-caption',later.caption||'后来的对话'),
     el('h3',later.heading),el('p',later.text[0]),el('p',later.text[1]),
     make('blockquote','eq-turn',later.quote),el('p',later.text[2]))
   root.append(end)
 }
 const names={done:'原篇讨论',idea:'设想待验证',after:'后来的对话',ask:'这次重读想到的',mine:'我的追问'}
 function graphData(note,paths,locate){
   const graph=note.review?.graph
   if(!graph){
     const nodes=[{id:'topic',title:note.title,phase:'done',parents:[],context:note.title}]
     paths.forEach((path,i)=>{
       let parent='topic'
       path.steps.forEach(({label,text,target,needle,ask},j)=>{
         const id='path-'+i+'-'+j
         nodes.push({id,parents:[parent],title:j?label:path.label,phase:'done',target,needle,context:text,ask})
         parent=id
       })
     })
     return {title:paths.length?'从这些问题继续往下看':'从这篇对话继续追问',nodes}
   }
   const nodes=[],ids=new Set()
   for(const n of graph.nodes){
     if(typeof n.id!=='string'||!n.id||ids.has(n.id)||typeof n.title!=='string'||!n.title.trim()||
        !Object.hasOwn(names,n.phase)||n.phase==='mine'||!Array.isArray(n.parents)||
        (!nodes.length)!==(!n.parents.length)||!n.parents.every(id=>ids.has(id)))throw Error('无效的思路节点')
     const [number,needle]=n.source||[]
     const target=n.source&&number<=note.review.through&&typeof needle==='string'&&locate(number,needle)
     if(n.source&&!target)throw Error('找不到这条思路的原话')
     nodes.push({...n,words:n.title.includes('|')?n.title:null,title:n.title.replaceAll('|',''),target,needle})
     ids.add(n.id)
   }
   if(!nodes.length)throw Error('导读为空')
   return {...graph,nodes}
 }
 function evolution(root,note,paths,locate,follow){
   const graph=graphData(note,paths,locate)
   const base=graph.nodes
   const get=id=>root.querySelector('#gr-'+id)
   const all=sel=>Array.from(root.querySelectorAll(sel))
   root.append($('mapTemplate').content.cloneNode(true))
   root.querySelector('.eq-top h3').textContent=graph.title
   const map=get('map'),entry=get('text'),form=get('edit'),other=get('other')
   const items=()=>base.concat((note.thoughts?.nodes||[]).map(n=>({...n,phase:'mine'})))
   const item=id=>items().find(n=>n.id===id)
   let selected=item(graph.focus)?.id||base[0].id
   const validIds=new Set()
   for(const n of items()){
     if(!n.parents.every(id=>validIds.has(id)))throw Error('思路来路有变化')
     validIds.add(n.id)
   }
   if(note.thoughts?.unavailable){
     get('add').disabled=true
     root.append(make('p','hint','已有追问暂时无法与当前导读对应，原记录仍保留。'))
   }
   const route=id=>{
     const seen=new Set([id]),nodes=items()
     for(let i=nodes.length-1;i>=0;i--){
       if(seen.has(nodes[i].id))nodes[i].parents.forEach(k=>seen.add(k))
     }
     return nodes.filter(n=>seen.has(n.id))
   }
   let editing='',busy=false
   const drafts=new Map()
   function closeEditor(){
     if(editing)drafts.set(selected+editing,{text:entry.value,other:other.value})
     form.hidden=true
     editing=''
   }
   function highlight(){
     const current=item(selected),ids=new Set(route(selected).map(n=>n.id))
     for(const n of all('[data-id]')){
       n.dataset.on=String(ids.has(n.dataset.id))
       if(n.tagName==='BUTTON')n.setAttribute('aria-pressed',String(n.dataset.id===selected))
     }
     get('mine').hidden=!note.thoughts?.nodes?.length
     get('current').replaceChildren(el('b',current.title),'　·　'+names[current.phase])
     get('undo').hidden=current.phase!=='mine'||items().some(n=>n.parents.includes(selected))
     get('source').hidden=!current.target
     get('source').onclick=()=>follow(get('source'),current.target,current.needle)
   }
   function choose(id){
     if(busy||!item(id))return
     closeEditor()
     selected=id
     highlight()
   }
 function drawMap(){
   const focused=map.contains(document.activeElement)?document.activeElement.dataset.id:null
   const w=map.clientWidth
   if(!w)return
   const m=items().map(d=>({...d,kids:[]}))
   const by=new Map(m.map(n=>[n.id,n]))
   let depth=0
   for(const n of m){
     const list=n.parents.map(p=>by.get(p))
     n.main=list.reduce((acc,k)=>!acc||acc.d<=k.d?k:acc,null)
     n.d=n.main?n.main.d+1:0
     if(n.main)n.main.kids.push(n)
     depth=Math.max(depth,n.d)
   }
   const narrow=w<540
   const columns=Math.min(depth+1,Math.max(6,Math.floor(w/124)))
   const step=w/columns
   const font=narrow?14:Math.min(15,Math.max(12,step/10.75))
   map.style.setProperty('--size',font+'px')
   const pad=Math.min(28,Math.max(6,(w-160)/Math.max(depth,1)))
   map.replaceChildren()
   const layer=svg('svg',{'class':'gr-wires','aria-hidden':'true'},map)
   for(const n of m){
     const b=make('button','gr-node')
     b.type='button'
     b.dataset.id=n.id
     b.dataset.phase=n.phase
     if(n.phase==='mine')b.classList.add('personal-node')
     if(!n.d)b.setAttribute('data-root','')
     const earlier=n.parents.map(p=>by.get(p).title)
     b.setAttribute('aria-label',n.title+'，'+names[n.phase]+(earlier.length?'，源于'+earlier.join('和'):''))
     const label=make('span','',n.title)
     if(n.words&&!narrow&&step>=109){
       const parts=n.words.split('|')
       label.replaceChildren(parts[0],make('br'),parts[1])
     }
     b.append(make('i','gr-bead'),label)
     b.style.maxWidth=(narrow?w-n.d*pad-12:step-Math.max(16,step*.145))+'px'
     b.style.width='max-content'
     b.title=n.context||n.title
     b.addEventListener('click',()=>choose(n.id))
     map.append(b)
     n.el=b
   }
   for(const n of m){
     n.w=n.el.offsetWidth
     n.h=n.el.offsetHeight
     n.x=narrow?2+n.d*pad:(Math.min(n.d,columns-1)+.5)*step-n.w/2
   }
   let y=3
   const lay=n=>{
     if(narrow||n.d>=columns-1){
       n.y=y+n.h/2
       y+=n.h+(narrow?5:18)
       for(const c of n.kids)lay(c)
       if(narrow&&n.d===1)y+=8
     }else{
       const start=y
       if(n.kids.length){
         for(const c of n.kids)lay(c)
         n.y=(n.kids[0].y+n.kids[n.kids.length-1].y)/2
         const min=start+n.h/2
         if(n.y<min){
           const dy=min-n.y
           const move=v=>{v.y+=dy;v.kids.forEach(move)}
           move(n)
           y+=dy
         }
         y=Math.max(y,n.y+n.h/2+9)
       }else{
         n.y=y+n.h/2
         y+=n.h+18
       }
       if(n.d===1)y+=13
     }
   }
   lay(m[0])
   if(!narrow){
     // A single shared leaf between sibling branches has two visible incoming paths.
     for(const n of m){
       if(n.parents.length!==2||n.kids.length||n.d>=columns)continue
       const [p,q]=n.parents.map(k=>by.get(k))
       const mid=(p.y+q.y)/2
       if(p.main===q.main&&p.kids.length+q.kids.length===1&&
          !m.some(k=>k!==n&&k.d===n.d&&Math.abs(mid-k.y)<(k.h+n.h)/2+9))n.y=mid
     }
   }
   for(const n of m){
     n.el.style.left=n.x+'px'
     n.el.style.top=(n.y-n.h/2)+'px'
   }
   const curve=(a,sy,b,ey)=>{
     const dx=(b-a)*.51
     return 'M'+a+','+sy+' C'+(a+dx)+','+sy+' '+(b-dx)+','+ey+' '+b+','+ey
   }
   for(const n of m){
     for(const key of n.parents){
       const p=by.get(key)
       let line
       if(narrow){
         if(n.main===p){
           const lx=p.x+8,ty=p.y+12,cy=n.y,rx=n.x+1,rad=Math.min(10,Math.max(0,(rx-lx)*.75))
           line='M'+lx+','+ty+' V'+(cy-rad)+' Q'+lx+','+cy+' '+(lx+rad)+','+cy+' H'+rx
         }else{
           const dir=Math.sign(n.y-p.y)||1
           line='M'+(p.x+p.w)+','+p.y+' H'+(w-9)+' q6,0 6,'+(dir*6)+' V'+(n.y-6*dir)+' q0,'+(dir*6)+' -6,'+(dir*6)+' H'+(n.x+n.w)
         }
       }else if(p.d>=columns-1){
         const rail=w-step+3
         line='M'+p.x+','+p.y+' H'+rail+' V'+n.y+' H'+n.x
       }else if(n.d>p.d+1){
         const right=(p.d+1)*step,left=Math.min(n.d,columns-1)*step-2
         const lane=y+5
         line='M'+(p.x+p.w)+','+p.y+' H'+right+' V'+lane+' H'+left+' V'+n.y+' H'+n.x
         y+=11
       }else line=curve(p.x+p.w+1,p.y,n.x-2,n.y)
       svg('path',{d:line,class:'gr-wire',fill:'none','data-id':n.id,'data-from':key,'data-phase':n.phase},layer)
     }
   }
   map.style.height=Math.ceil(y+8)+'px'
   highlight()
   by.get(focused)?.el.focus({preventScroll:true})
 }
   function prepare(mode){
     closeEditor()
     const node=item(selected)
     const lines=['我们之前在讨论「'+note.title+'」。']
     for(const n of route(selected)){
       if(n.phase==='mine'&&n.id===selected)continue
       lines.push('【'+names[n.phase]+'】'+(n.context||n.title))
     }
     lines.push('现在我想接着问，'+(node.ask||node.title))
     editing=mode
     const adding=mode==='add',draft=drafts.get(selected+mode)
     form.hidden=false
     get('pair').hidden=!adding||items().length<2
     other.replaceChildren(new Option('只沿当前思路继续',''))
     for(const n of items())if(n.id!==selected)other.append(new Option(n.title,n.id))
     if(item(draft?.other))other.value=draft.other
     entry.value=draft?.text??(adding?'':lines.join('\n\n'))
     entry.rows=adding?2:7
     if(adding)entry.maxLength=130
     else entry.removeAttribute('maxlength')
     entry.placeholder='你从这里又想到了什么？'
     get('help').textContent=adding?'追问单独保存，原话保持不变。':'已带上相关来路，可编辑后复制到对话中。'
     get('submit').textContent=adding?'保存分支':'复制追问'
     form.scrollIntoView({block:'nearest'})
     entry.focus({preventScroll:true})
     if(!adding)entry.select()
   }
   async function change(action){
     if(busy)return
     busy=true
     const old=item(selected)
     const controls=[...all('.gr-compose button'),other,entry]
     controls.forEach(b=>b.disabled=true)
     try{
       const saved=await api('thoughts',{id:note.id,version:note.version,revision:note.thoughts?.revision??'',
         digest:note.review?.digest,...action})
       note.thoughts=saved
       drafts.delete(selected+'add')
       selected=action.action==='remove'?old.parents[0]:saved.nodes.at(-1).id
       editing=''
       form.hidden=true
       drawMap()
       if(root.isConnected&&!root.hidden){
         const current=map.querySelector('button[aria-pressed=true]')
         current?.focus({preventScroll:true})
         current?.scrollIntoView({block:'nearest'})
       }
       notify(action.action==='remove'?'已撤下追问':'已保存新思路')
     }catch(error){
       if(!form.hidden)get('help').textContent=error.message
       notify(error.message)
     }finally{
       busy=false
       controls.forEach(b=>b.disabled=false)
     }
   }
   get('add').onclick=()=>prepare('add')
   get('draft').onclick=()=>prepare('copy')
   get('close').onclick=closeEditor
   get('undo').onclick=()=>change({action:'remove',key:selected})
   get('submit').onclick=()=>{
     const value=entry.value.trim()
     if(!value){get('help').textContent='请写下要继续追问的内容。';return}
     if(editing==='copy')return copyText(entry.value,'追问')
     const parents=[selected]
     if(other.value&&other.value!==selected)parents.push(other.value)
     return change({action:'add',parents,title:value})
   }
   entry.onkeydown=e=>{
     if(e.key==='Escape'){e.preventDefault();closeEditor();get('add').focus()}
     if((e.ctrlKey||e.metaKey)&&e.key==='Enter'&&!e.isComposing)get('submit').click()
   }
   story(root,graph.reading)
   return watch(map,drawMap)
 }

 function knowledge(panel,guide,locate,follow,position){
   const root=make('section','knowledge-map')
   const all=sel=>Array.from(root.querySelectorAll(sel))
   const get=id=>root.querySelector('#gr-'+id)
   const tree=make('div','gr-roots')
   const bounds=guide.topics.map(t=>[t.title.split('　')[0],t.leaves])
   if(!bounds.length||bounds.some(([name,leaves])=>!name||!Array.isArray(leaves)||!leaves.length))throw Error('没有可显示的分支')
   const state={focus:-1}
   const related=new Map()
   const intro=make('div','gr-intro')
   if(guide.intro||guide.definition)intro.append(el('h2',guide.intro||guide.title))
   if(guide.definition)intro.append(el('p',guide.definition))
   tree.setAttribute('role','group')
   tree.setAttribute('aria-label',guide.title+'的主要分支')
   root.append(intro,tree)
   const locals=make('section','rs-locals')
   for(const [i,sub] of (guide.subtrees||[]).entries()){
     const detail=make('details','rs-local'),summary=el('summary')
     const category=bounds.find(([,leaves])=>leaves.includes(sub.leaf))?.[0]
     const key='local-'+position+'-'+i
     const [num,needle]=sub.source||[]
     const source=num&&needle&&locate(num,needle)
     if(sub.source&&!source)continue
     detail.id='gr-'+key
     if(category)related.set(sub.leaf,key)
     detail.open=i===0
     summary.append(el('span',category?category+'　／　'+sub.leaf:sub.leaf),el('b',sub.title))
     detail.append(summary)
     if(sub.quote)detail.append(make('blockquote','rs-quote',sub.quote))
     const figure=make('figure','rs-diagram'),columns=make('div','rs-list')
     figure.setAttribute('aria-label',sub.title)
     columns.style.setProperty('--leaves',sub.branches.length)
     for(const [part,explanation] of sub.branches){
       const pair=el('div'),name=el('b')
       for(const bit of part.split('|')){
         if(name.firstChild)name.append(el('br'))
         name.append(bit)
       }
       pair.append(name,el('span',explanation))
       columns.append(pair)
     }
     figure.append(make('div','rs-object',sub.root),columns)
     detail.append(figure)
     if(sub.note)detail.append(el('p',sub.note))
     if(source){
       const original=make('details','rs-original')
       const body=make('div','prose')
       const start=source.closest('.prose > *')||source
       const level=Number(start.tagName.slice(1))||6
       let node=start
       do{
         const part=node.cloneNode(true)
         part.querySelectorAll('button,.table-actions,.code-head').forEach(b=>b.remove())
         part.querySelectorAll('[id]').forEach(b=>b.removeAttribute('id'))
         part.removeAttribute('id')
         body.append(part)
         node=node.nextElementSibling
       }while(node&&(!/^H[1-6]$/.test(node.tagName)||Number(node.tagName[1])>level))
       const link=button('定位到原话',()=>follow(link,source,needle))
       original.append(el('summary','展开对话原段'),body,link)
       detail.append(original)
     }
     locals.append(detail)
   }
   const contents=make('section','gr-block cx-branches')
   contents.append(el('h3',guide.heading||guide.title+'要回答的问题'))
   for(const t of guide.topics){
     const d=make('details','gr-fold')
     d.append(el('summary',t.title))
     if(t.table?.length)d.append(grid(t.table))
     for(const paragraph of t.text||[])d.append(el('p',paragraph))
     contents.append(d)
   }
   root.append(locals)
   if(!guide.fromBranches)root.append(contents)
   panel.append(root)
   const diagrams=all('.rs-diagram'),folds=all('.gr-fold')
 function drawLocal(box){
   if(!box.offsetWidth||!box.offsetHeight)return
   const before=box.querySelector('.gr-wires')
   if(before)before.remove()
   const frame=box.getBoundingClientRect()
   const layer=svg('svg',{class:'gr-wires','aria-hidden':'true'},box)
   const shape=el=>{
     const r=el.getBoundingClientRect()
     return {x:r.x-frame.x+r.width/2,y:r.y-frame.y+r.height/2,l:r.left-frame.left,t:r.top-frame.top,r:r.right-frame.left,b:r.bottom-frame.top}
   }
   const from=shape(box.querySelector('.rs-object'))
   const compact=root.clientWidth<=555
   const x=compact?from.l+8:from.x, y=from.b-4
   const slots=Array.from(box.querySelectorAll('.rs-list>div'))
   for(const node of slots){
     const a=shape(node.querySelector('b')),b=shape(node.querySelector('span'))
     const wire=d=>svg('path',{class:'rs-stem',d,fill:'none'},layer)
     const end=(cx,cy)=>svg('circle',{class:'rs-stem rs-tip',cx,cy,r:2.35},layer)
     if(compact){
       const anchor=a.l-7
       wire('M'+x+','+y+' V'+(a.y-13)+' Q'+x+','+a.y+' '+anchor+','+a.y)
       end(anchor,a.y)
       const center=b.l-13
       wire('M'+(center-6)+','+a.y+' h12 m-4,-4 l4,4 -4,4')
     }else{
       const endY=a.t-8
       wire('M'+x+','+y+' C'+x+','+(y+22)+' '+a.x+','+(endY-27)+' '+a.x+','+endY)
       end(a.x,endY)
       const y2=(a.b+b.t)/2+1
       wire('M'+a.x+','+(y2-7)+' v13 m-4,-4 l4,4 4,-4')
     }
   }
 }
 function syncLocal(){
   for(const link of all('[data-detail]'))link.setAttribute('aria-expanded',String(get(link.dataset.detail).open))
   diagrams.forEach(drawLocal)
 }
 function drawTree(){
   const w=tree.clientWidth
   if(!w)return
   tree.replaceChildren()
   const layer=svg('svg',{'class':'gr-wires','aria-hidden':'true'},tree)
   const origin=make('div','gr-seed')
   origin.append(make('b','',guide.title))
   tree.append(origin)
   const cx=w/2,compact=w<554
   const font=w>765?15:w<635?12.5:14
   tree.style.fontSize=(compact?13.5:font)+'px'
   const top=origin.offsetHeight-4,groupDefs=[]
   const measure=(el,center,max)=>{
     el.style.maxWidth=Math.max(28,max)+'px'
     el.style.width='max-content'
     tree.append(el)
     const a=el.offsetWidth,h=el.offsetHeight
     el.style.left=(center-a/2)+'px'
     return {x:center,w:a,h,el}
   }
   const stem=(g,d,size,op)=>svg('path',{d,'stroke-width':size,'opacity':op,class:'gr-groups'},g)
   const bud=(g,x,y,r)=>svg('circle',{cx:x,cy:y,r,fill:'var(--wood)'},g)
   function drawGroup(i,start){
     const [cat,subs]=bounds[i],dir=i%2?1:-1,pair=Math.floor(i/2)
     const g=svg('g',{class:'gr-branch','data-group':i},layer)
     const h=make('button','gr-cat',cat)
     h.type='button'
     h.dataset.group=i
     h.setAttribute('aria-label','突出显示'+cat+'的分支')
     h.addEventListener('click',()=>{state.focus=state.focus===i?-1:i;lightTree()})
     const col=compact?w*.252:w*Math.max(.15,.188-.016*pair)
     const maxLeaf=compact?w*.395:w*.213
     const maxLabel=compact?w*.45:Math.min(w*.22,2*(w*.389-col-14)-maxLeaf)
     const parent=measure(h,cx+dir*col,maxLabel)
     const leaves=subs.map((_,j)=>{
       const detail=related.get(subs[j])
       const leaf=make(detail?'button':'span','gr-leaf',subs[j])
       if(detail){
         leaf.type='button'
         leaf.dataset.detail=detail
         leaf.setAttribute('aria-controls','gr-'+detail)
         leaf.setAttribute('aria-label',subs[j]+'的关系树')
         leaf.addEventListener('click',()=>{
           const panel=get(detail)
           panel.open=true
           state.focus=i
           lightTree()
           syncLocal()
           panel.scrollIntoView({block:'start'})
         })
       }
       leaf.dataset.group=i
       return measure(leaf,compact?parent.x+dir*w*.032:cx+dir*w*.389,maxLeaf)
     })
     // Use rendered heights for both long questions and short concept names.
     const span=Math.max(0,parent.h-32)/2
     const gap=compact?(w<330?45:33):Math.ceil(font*2.34)
     const ys=[]
     for(const [j,pos] of leaves.entries()){
       const extra=Math.max(0,(pos.h-30)/2)
       ys.push(j===0?start+(compact?45+span*2:16+span)+extra:
         ys[j-1]+Math.max(gap,(leaves[j-1].h+pos.h)/2+4))
       pos.el.style.top=(ys[j]-pos.h/2)+'px'
     }
     const mid=compact?start+span:(ys[0]+ys.at(-1))/2
     parent.el.style.top=(mid-parent.h/2)+'px'
     const tx=parent.x-dir*(parent.w/2+6),at=compact?mid-18:mid
     const trunkY=top+(mid-top)*Math.min(.88,.22+pair*.16)
     const target=tx
     const spread=dir*(.025*w)
     if(!compact){
       const bend=spread*(1.65+pair*.28)
       const under='M'+cx+','+top+' C'+(cx+dir*3)+','+trunkY+' '+(target-bend)+','+at+' '+target+','+at
       stem(g,under,Math.max(1,2.8-.32*pair),.97)
       bud(g,target,at,2.7)
     }else{
       const edgeX=parent.x-dir*(parent.w/2+4)
       stem(g,'M'+cx+','+top+' C'+cx+','+at+' '+cx+','+mid+' '+edgeX+','+mid,1.6,.95)
       bud(g,edgeX,mid,2)
     }
     for(let j=0;j<subs.length;j++){
       const y=ys[j]
       const pos=leaves[j]
       const x1=compact?cx+dir*w*.067:parent.x+dir*(parent.w/2+4)
       const x2=pos.x-dir*(pos.w/2+5)
       const t=x2-x1
       if(compact){
         stem(g,'M'+x1+','+(mid+parent.h/2)+' C'+x1+','+(y-3)+' '+(x2-t*.85)+','+y+' '+x2+','+y,1.2,.78)
       }else{
         const link='M'+x1+','+mid+' C'+(x1+t*.44)+','+mid+' '+(x1+t*.4)+','+y+' '+x2+','+y
         stem(g,link,1.32,.88)
       }
       bud(g,x2,y,1.9)
     }
     return ys.at(-1)+Math.max(0,(leaves.at(-1).h-30)/2)+(compact?54:38+span)
   }
   for(let side=0;side<2;side++){
     let y=top+(compact?43:16)+(side===1&&!compact?26:0)
     for(let i=side;i<bounds.length;i+=2)y=drawGroup(i,y)
     groupDefs.push(y)
   }
   tree.style.height=(Math.max(...groupDefs)-(compact?20:6))+'px'
   lightTree()
   syncLocal()
 }
 function lightTree(){
   folds.forEach((d,i)=>d.dataset.lit=String(i===state.focus))
   for(const el of all('[data-group]')){
     const selected=state.focus===Number(el.dataset.group)
     if(state.focus===-1)delete el.dataset.active
     else el.dataset.active=String(selected)
     if(el.classList.contains('gr-cat'))el.setAttribute('aria-pressed',String(selected))
   }
 }

   for(const d of all('.rs-local'))d.addEventListener('toggle',syncLocal)
   const stop=watch(tree,drawTree)
   const observer=new ResizeObserver(syncLocal)
   diagrams.forEach(d=>observer.observe(d))
   syncLocal()
   return ()=>{stop();observer.disconnect()}
 }
 return {evolution,knowledge}
})()
