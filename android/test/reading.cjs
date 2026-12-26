// node reading.cjs <APK assets directory> [screenshot directory]
// Test a local build with synthetic data only. No notebook service or real devices.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const assets=process.argv[2],output=process.argv[3];
const labels=['起点','上层判断','继续阅读','后续问题','最终回顾'];
const diagram=labels.map(label=>[
  '                          '+label,
  '                             │',
  '     ┌───────────────────────┼───────────────────────┐',
  '     │                       │                       │',
  '   第一列                  第二列                  第三列',
  '     │                       │                       │',
  ...Array(30).fill('   查资料                  看细节                  做验证'),
  '     └───────────────────────┴───────────────────────┘'
].join('\n')).join('\n\n')+'\n';
const msg=(role,text,id,offset=0)=>({role,text,at:'2026-12-15T08:57:42.417Z',
  source:'demo:excerpt-'+id.repeat(16)+'.'+offset+'.'+(offset+Array.from(text).length)});
const q=msg('user','怎样阅读一张很宽的图？','1');
const first=msg('assistant','## 一、先看全貌\n\n这里是第一段回答。\n\n~~~text\n'+diagram+'~~~\n\n这张图有三列。','2');
const second=msg('assistant','## 二、查看细节\n\n这是第二段节选。','2',first.text.length+185);
const other=msg('assistant','另一次回答。\n\n~~~js\nconst example = 1;\n~~~','3');
const math=[
  '设 \\(a_i\\) 是第 $i$ 项。价格 $5 到 $10，行内代码 `$x$`。再看 $$\\sqrt{2}$$',
  '\\[','\\begin{aligned}','x &= \\frac12\\\\','- y &= 3','\\end{aligned}','\\]',
  '~~~math','\\sum_{k=1}^n k = \\frac{n(n+1)}{2}','~~~',
  '$$'+Array.from({length:26},(_,i)=>'x_{'+i+'}').join('+')+'$$',
  '无法排版时保留 $\\unknownCommand$。定位测试。'
].join('\n');
const note={id:'demo',title:'长图与分段阅读',updated:q.at,group:'演示',links:[],messages:[
  q,msg('user','手机屏幕较窄。','1',100),first,{...msg('user','隐藏','4'),hidden:true},
  {...second,edit:second.text.replace('第二段节选','编辑过的第二段节选')},{role:'progress',text:'过程'},other,{role:'assistant',text:math}]};
async function verifyMath(body){
  await body.locator('.katex').first().waitFor({state:'attached'});
  assert.equal(await body.locator('.formula .katex').count(),6);
  assert.equal(await body.locator('.formula-block').count(),4);
  assert.ok(await body.locator('.formula-block').last().evaluate(n=>n.scrollWidth>n.clientWidth));
  assert.equal(await body.locator('code').textContent(),'$x$');
  assert.equal(await body.locator('.formula:not([data-tex])').textContent(),'$\\unknownCommand$');
  assert.ok((await body.textContent()).includes('价格 $5 到 $10'));
  assert.ok(await body.evaluate((el,raw)=>{
    const html=mobileRequest('preview',{raw}).html;
    return readingText(el)===paper(html).textContent&&el.scrollWidth<=el.clientWidth+1;
  },math));
}
async function run(browser,width){
  const errors=[];
  const page=await browser.newPage({viewport:{width,height:780},isMobile:true,hasTouch:true});
  page.setDefaultTimeout(3500);
  page.on('pageerror',e=>errors.push(e.message));
  const headers={'Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self'; frame-src 'none'; base-uri 'none'; form-action 'none'"};
  page.on('console',msg=>{if(msg.text().includes('Content Security Policy'))errors.push(msg.text().slice(0,95));});
  await page.route('**/*',route=>{
    const url=new URL(route.request().url());
    const file=url.pathname.slice(1)||'index.html';
    return url.origin==='https://notebook.invalid'&&/^(index\.html|app\.js|mobile\.js|style\.css|markdown\.js|favicon\.svg|katex\/katex\.min\.(js|css)|katex\/fonts\/KaTeX_[A-Za-z0-9-]+\.woff2)$/.test(file)?
      route.fulfill({path:path.join(assets,file),headers}):route.abort();
  });
  await page.addInitScript(note=>{
    window.pairStatus={changed:0};
    window.Handset={request:(route,raw)=>{
      if(route==='dialogues')return JSON.stringify({notes:[note]});
      const data=JSON.parse(raw||'{}');
      if(route==='appearance'){
        if(data.style)window.stylePref=data.style;
        return JSON.stringify({style:window.stylePref});
      }
      if(data.action==='scan')Object.assign(pairStatus,{qr:true,enrolling:true,check:''});
      if(data.action==='begin')Object.assign(pairStatus,{qr:false,enrolling:true,code:'FEDCBA9876543210'});
      if(data.action==='cancel')window.pairStatus=pairStatus.paired?{changed:0,paired:true,listening:true}:{changed:0};
      if(data.action==='allow')window.pairStatus={changed:0,paired:true,listening:true};
      return JSON.stringify(pairStatus);
    }};
  },note);
  const screenshot=async name=>{if(output&&width===375)await page.screenshot({path:path.join(output,name+'.png')});};
  try{
    await page.goto('https://notebook.invalid/');
    const pre=page.locator('.diagram pre');
    await pre.waitFor();
    assert.equal(await pre.textContent(),diagram);
    assert.equal(await page.locator('.passage-break').count(),0);
    assert.equal(await page.locator('#text .assistant').count(),3);
    assert.equal(await page.locator('#text .user').count(),1);
    const group=page.locator('.turn:has(#turn-2)');
    assert.equal(await group.locator('.message-bar').count(),1);
    assert.equal(await group.locator('.prose').count(),2);
    assert.equal(await page.locator('#turn-3').count(),0);
    await verifyMath(page.locator('#turn-7'));
    assert.equal(await page.locator('.code-head [aria-label=自动换行]').count(),1);
    assert.ok(await pre.evaluate(p=>p.offsetHeight>1000&&p.firstChild.getBoundingClientRect().right<=p.getBoundingClientRect().right+1));
    await screenshot('diagram');
    await page.locator('#turnList').tap();
    assert.equal(await page.locator('#dialog .pick').count(),1);
    await page.locator('#closeDialog').tap();
    const anchor=await pre.evaluate(p=>{scrollTo(0,p.offsetTop+p.closest('.turn').offsetTop+400);return scrollY;});
    await page.touchscreen.tap(160,380);
    const pane=page.locator('.zoom-pane');
    await pane.waitFor();
    const size=()=>page.locator('.zoom-percent').textContent().then(parseFloat);
    const fit=await size();
    assert.ok(fit>0&&fit<100);
    assert.ok(await pane.evaluate(p=>p.scrollTop>0&&p.scrollWidth<=p.clientWidth+1));
    await screenshot('viewer');
    const cdp=await page.context().newCDPSession(page);
    const touch=(type,...points)=>cdp.send('Input.dispatchTouchEvent',{type,touchPoints:points.map(([x,y],id)=>({id,x,y}))});
    const pinch=async (a,b)=>{
      await touch('touchStart',[160-a,370],[160+a,370]);
      await touch('touchMove',[160-b,370],[160+b,370]);
      await touch('touchEnd');
    };
    await pinch(40,100);
    assert.ok(await size()>fit*2);
    assert.ok(await pane.evaluate(p=>p.scrollWidth>p.clientWidth&&p.scrollLeft>0));
    await screenshot('detail');
    const before=await pane.evaluate(p=>p.scrollLeft);
    await touch('touchStart',[220,300]);
    for(const x of [205,185,165,145,125])await touch('touchMove',[x,300]);
    // Lift after the slow pan; a fling would consume the next tap to stop inertia.
    await page.waitForTimeout(180);
    await touch('touchEnd');
    await page.waitForFunction(x=>document.querySelector('.zoom-pane').scrollLeft>x,before);
    await page.locator('.zoom-fit').tap();
    await page.waitForFunction(f=>parseFloat(document.querySelector('.zoom-percent').textContent)===f,fit);
    assert.equal(await size(),fit);
    await page.touchscreen.tap(135,320);
    await page.touchscreen.tap(135,320);
    assert.ok(await size()>fit);
    await pinch(100,20);
    assert.equal(await size(),fit);
    await page.locator('#dialog [aria-label=放大]').tap();
    assert.ok(await size()>fit);
    await page.locator('.zoom-fit').tap();
    await page.setViewportSize({width:780,height:width});
    await page.waitForFunction(()=>document.querySelector('.zoom-percent').textContent==='100%');
    await page.setViewportSize({width,height:780});
    await page.waitForFunction(f=>parseFloat(document.querySelector('.zoom-percent').textContent)===f,fit);
    await page.evaluate(()=>mobileBack());
    assert.ok(Math.abs(await page.evaluate(()=>scrollY)-anchor)<3);
    await page.locator('#turn-4').evaluate(p=>p.scrollIntoView({block:'center'}));
    await screenshot('merged');
    await group.getByText('原文节选',{exact:true}).tap();
    assert.equal(await page.locator('#dialog .raw').inputValue(),first.text+'\n\n'+second.text);
    await page.locator('#closeDialog').tap();
    await group.locator('[aria-label=编辑正文]').tap();
    await page.locator('#dialog .pick').last().tap();
    assert.equal(await page.locator('#dialog .editable').inputValue(),note.messages[4].edit);
    await page.locator('#closeDialog').tap();
    await page.locator('#openSearch').tap();
    await page.locator('#lookup').fill('编辑过的第二段节选');
    await page.locator('#list button').first().tap();
    assert.equal(await page.locator('#turn-4 mark').textContent(),'编辑过的第二段节选');
    await page.locator('#openSearch').tap();
    await page.locator('#lookup').fill('最终回顾');
    await page.locator('#list button').first().tap();
    assert.equal(await pre.locator('mark').textContent(),'最终回顾');
    assert.ok(await pre.locator('mark').evaluate(m=>m.getBoundingClientRect().top<innerHeight&&m.getBoundingClientRect().top>0));
    await page.locator('#openSearch').tap();
    await page.locator('#lookup').fill('定位测试');
    await page.locator('#list button').first().tap();
    assert.equal(await page.locator('#turn-7 mark').textContent(),'定位测试');
    await screenshot('phone-math');
    await page.locator('#toggle').tap();
    await page.locator('#deviceSync').tap();
    const choose=text=>page.locator('#dialog').getByRole('button',{name:text,exact:true}).tap();
    await choose('手动配对');
    assert.equal(await page.locator('#dialog .pair-code').textContent(),'FEDC BA98 7654 3210');
    await choose('取消配对');
    await choose('扫码配对');
    await page.getByText('电脑连的是本机热点时',{exact:false}).waitFor();
    await page.evaluate(()=>{window.pairStatus.check='098712';document.dispatchEvent(new Event('visibilitychange'));});
    await page.getByText('等待电脑确认',{exact:true}).waitFor();
    assert.ok(await page.getByText('等待电脑确认',{exact:true}).isDisabled());
    assert.equal(await page.locator('#dialog .pair-code').textContent(),'098712');
    await screenshot('phone-confirm');
    await page.evaluate(()=>{window.pairStatus.pcConfirmed=true;document.dispatchEvent(new Event('visibilitychange'));});
    await choose('允许配对');
    await page.locator('#dialog .device-status').filter({hasText:'已配对'}).waitFor();
    await screenshot('phone-reconnect');
    await choose('扫码重连');
    await page.evaluate(()=>{
      Object.assign(window.pairStatus,{syncedWhileScanning:true,last:Date.now()});
      document.dispatchEvent(new Event('visibilitychange'));
    });
    await page.locator('#dialog .device-status').filter({hasText:'已通过原配对同步，正在核对二维码'}).waitFor();
    await page.locator('#dialog').getByText('上次同步成功：',{exact:false}).waitFor();
    await choose('取消重连');
    await page.getByText('扫码重连',{exact:true}).waitFor();
    await page.locator('#closeDialog').tap();
    await page.locator('#toggle').tap();
    await page.getByRole('button',{name:'Claude',exact:true}).tap();
    assert.equal(await page.evaluate(()=>window.stylePref),'claude');
    assert.ok(await page.evaluate(()=>{
      const logo=selector=>document.querySelector(selector+' .theme-icon');
      const brand=document.querySelector('.brand');
      return logo('.brand>span').isEqualNode(logo('#appearance [data-style=claude]'))&&
        logo('#appearance [data-style=codex]').getBoundingClientRect().width>=16&&
        brand.scrollWidth<=brand.clientWidth+1;
    }));
    await screenshot('phone-sidebar');
    await page.setViewportSize({width:1100,height:800});
    await page.locator('#deviceSync').tap();
    await page.getByText('扫码重连',{exact:true}).waitFor();
    await page.evaluate(()=>{
      Object.assign(window.pairStatus,{last:Date.now()-30000,addresses:['192.168.43.8'],error:'未收到电脑确认，原配对仍保留。'});
      document.dispatchEvent(new Event('visibilitychange'));
    });
    await page.locator('#dialog .device-status').filter({hasText:'未收到电脑确认'}).waitFor();
    await page.evaluate(()=>{
      Object.assign(window.pairStatus,{last:Date.now(),incoming:1,outgoing:0,error:''});
      document.dispatchEvent(new Event('visibilitychange'));
    });
    await page.locator('#dialog .device-status').filter({hasText:'正在接收电脑更新'}).waitFor();
    assert.equal(await page.locator('#dialog').getByText('未收到电脑确认',{exact:false}).count(),0);
    await page.locator('#dialog').getByText('本次收到 1 篇',{exact:false}).waitFor();
    await screenshot('tablet-sync');
    await page.locator('#closeDialog').tap();
    await page.evaluate(()=>scrollTo(0,0));
    await screenshot('tablet');
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    await page.setViewportSize({width,height:780});
    await page.locator('#toggle').tap();
    await page.locator('#newNote').tap();
    await page.locator('#draftText').fill(math);
    await page.locator('#stage').tap();
    await verifyMath(page.locator('#messages .prose'));
    await page.evaluate(()=>document.fonts.ready);
    assert.ok(await page.evaluate(()=>[...document.fonts].some(f=>f.family==='KaTeX_Main'&&f.status==='loaded')));
    assert.deepEqual(errors,[]);
    console.log(width+'px: fit '+fit+'%, gestures, rotation, reading position, excerpts, navigation, search, math and drafts OK');
  }finally{await page.close();if(errors.length)console.error(errors);}
}
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.NOTEBOOK_CHROMIUM});
  try{for(const width of [375,320,412])await run(browser,width);}
  finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
