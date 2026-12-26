// UI-only preview. Serve assets with a synthetic native bridge, never the user's library.
const http=require('node:http'),fs=require('node:fs'),path=require('node:path');
const dir=process.argv[2];
const fake=String.raw
`
const example={id:'one',title:'日常记录与离线阅读',group:'学习',links:['two'],version:'a',updated:'2026-12-18T11:00:00Z',
  messages:[
  {role:'user',text:'手机上保存的笔记，合上电脑后还能看吗？',at:'2026-12-18T11:00:00Z'},
  {role:'assistant',text:'可以。**保存后的内容在手机本地。**\n\n### 什么时候同步？\n\n- 连接电脑后，两边交换有变化的篇目。\n- 断网时，继续在本地阅读和编辑。\n\n| 场景 | 阅读 | 编辑 |\n| --- | --- | --- |\n| 手机离线 | 可以 | 可以 |\n| 电脑休眠 | 可以 | 可以 |',at:'2026-12-18T11:00:01Z'}
  ]};
let notes=location.search?[example,{...example,id:'two',title:'第一次同步',links:[],messages:[{role:'user',text:'从哪里开始？',at:'2026-12-18T09:00:00Z'}]}]:[];
let status={code:'',last:0,changed:0,check:'',enrolling:false,listening:false,paired:false,addresses:['192.168.43.1']};
window.Handset={request:(route,arg)=>{
 const v=arg?JSON.parse(arg):{};
 if(route==='device'){
   if(v.action==='begin')Object.assign(status,{enrolling:true,listening:true,code:'D3BE74F200AC531D'});
   if(v.action==='forget')Object.assign(status,{enrolling:false,listening:false,code:''});
   return JSON.stringify(status);
 }
 if(route==='dialogue'){notes.push({...v,id:'three',version:'a',updated:new Date().toISOString()});return JSON.stringify({id:'three'});}
 if(route==='dialogues')return JSON.stringify({notes});
 return '{}';
}};
`;
http.createServer((req,res)=>{
  const leaf=req.url.split('?')[0].slice(1)||'index.html';
  if(!/^(index\.html|app\.js|style\.css|mobile\.js|fixture\.js|markdown\.js|favicon\.svg|katex\/katex\.min\.(js|css)|katex\/fonts\/KaTeX_[A-Za-z0-9-]+\.woff2)$/.test(leaf)){
    res.writeHead(404);res.end();return;
  }
  res.setHeader("Cache-Control","no-store");
  if(leaf.endsWith('.woff2')){
    res.setHeader('Content-Type','font/woff2');
    res.end(fs.readFileSync(path.join(dir,leaf)));return;
  }
  res.setHeader("Content-Type",({'js':'text/javascript','html':'text/html','css':'text/css','svg':'image/svg+xml'})[leaf.split('.').pop()]+'; charset=utf-8');
  let data=leaf==='fixture.js'?fake:fs.readFileSync(path.join(dir,leaf),'utf8');
  if(leaf==='index.html')data=data.replace('<head>','<head><script src="/fixture.js"></script>');
  res.end(data);
}).listen(0,'127.0.0.1',function(){console.log('http://127.0.0.1:'+this.address().port+'/');});
