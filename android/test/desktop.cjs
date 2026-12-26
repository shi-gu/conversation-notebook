// Local browser fixture only. Provide the assembled portable web directory and output dir.
const {chromium}=require('playwright');
const path=require('node:path');
const assert=require('node:assert/strict');
const [assets,out]=process.argv.slice(2);
(async()=>{
  const b=await chromium.launch({executablePath:process.env.NOTEBOOK_CHROMIUM});
  const page=await b.newPage({viewport:{width:1450,height:830}});
  page.setDefaultTimeout(5000);
  const errors=[],ops=[];
  const state={qrAvailable:true,qrId:'',confirmPC:false,check:'',paired:false,warnings:[],host:'',last:0,
    message:'未配对',changed:0,canForget:false,devices:[],pendingId:''};
  const fixture=(id,name,address)=>({id,name,address,host:address,last:Date.now(),message:'已同步',warnings:[]});
  const at='2026-12-15T08:57:42.417Z';
  const part=(start,text,html,key='a')=>({role:'assistant',text,html,at,
    source:'test:excerpt-'+key.repeat(16)+'.'+start+'.'+(start+text.length)});
  const note={id:'demo',title:'阅读与配对',updated:at,group:'测试',links:[],messages:[
    {role:'user',text:'可以把同源节选一起阅读吗？',html:'<p>可以把同源节选一起阅读吗？</p>',at},
    part(0,'第一段','<p>第一段</p>'),
    {...part(50,'第二段','<p>改过的第二段</p>'),edit:'改过的第二段',display:'改过的第二段'},
    part(80,'一条独立的回答','<p>一条独立的回答</p>','b')
  ]};
  page.on('pageerror',e=>errors.push(e.message));
  const headers={'Content-Security-Policy':"default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"};
  page.on('console',msg=>{if(msg.text().includes('Content Security Policy'))errors.push(msg.text().slice(0,95));});
  await page.route('**/*',async route=>{
    const url=new URL(route.request().url());
    const leaf=url.pathname.slice(1)||'index.html';
    if(url.origin!=='http://127.0.0.1:49765')return route.abort();
    if(leaf==='api/dialogues')return route.fulfill({json:{notes:[note]}});
    if(leaf==='api/quit')return route.fulfill({json:{ok:true}});
    if(leaf==='api/mobile'){
      const data=route.request().postDataJSON();
      const action=data.action;
      ops.push(action);
      if(action==='qr'){
        state.qrId='test';
        state.message='等待设备扫码';
        state.hotspotBusy=false;
        const expires=Math.floor(Date.now()/1000)+180;
        return route.fulfill({json:{...state,local:'192.168.43.2',interfaces:['192.168.43.2'],
          expires,qr:'DNOTE1|192.168.43.2|55671|'+expires+'|'+'1'.repeat(64)}});
      }
      if(action==='hotspot'){
        assert.equal(data.qrId,state.qrId);
        state.hotspotBusy=true;
        state.message='正在通过手机热点核对扫码回信…';
      }
      if(action==='cancelQR')state.qrId='';
      if(action==='confirmPC'){
        assert.equal(data.check,state.check);
        assert.equal(data.id,state.pendingId);
        state.confirmPC=false;
      }
      if(action==='now')assert.equal(data.id,'pad');
      if(action==='rename')state.devices.find(d=>d.id===data.id).name=data.name;
      if(action==='forget')state.devices=state.devices.filter(d=>d.id!==data.id);
      return route.fulfill({json:state});
    }
    return /^(index\.html|style\.css|app\.js|qrcode\.js|favicon\.svg|katex\/katex\.min\.(js|css)|katex\/fonts\/KaTeX_[A-Za-z0-9-]+\.woff2)$/.test(leaf)?
      route.fulfill({path:path.join(assets,leaf),headers}):route.abort();
  });
  const click=text=>page.getByRole('button',{name:text,exact:true}).click();
  async function themeIcons(theme){
    const ok=await page.evaluate(theme=>{
      const icons=[...document.querySelectorAll('#appearance .theme-icon')];
      const brand=document.querySelector('.brand>span .theme-icon,.goodbye header>span .theme-icon');
      const selected=document.querySelector('#appearance [data-style='+theme+'] .theme-icon');
      return icons.length===2&&brand?.isEqualNode(selected)&&[...icons,brand].every(svg=>
        svg.getBoundingClientRect().width>=16 && svg.querySelector('path').getTotalLength()>200 &&
        getComputedStyle(svg.querySelector('path')).fill!=='none');
    },theme);
    assert.ok(ok,theme+' app icons');
  }
  try{
    await page.goto('http://127.0.0.1:49765/');
    await page.locator('#turn-2').waitFor();
    await themeIcons('codex');
    await page.locator('#shelf').screenshot({path:path.join(out,'sidebar-codex.png')});
    assert.equal(await page.locator('#text .assistant').count(),2);
    assert.equal(await page.locator('#text .assistant').first().locator('.message-bar').count(),1);
    await page.locator('#turn-2').click({button:'right'});
    await page.locator('#contextActions').getByText('编辑正文').click();
    assert.equal(await page.locator('#dialog .editable').inputValue(),note.messages[2].edit);
    await page.locator('#closeDialog').click();
    await page.evaluate(()=>Object.defineProperty(navigator,'clipboard',{value:{writeText:t=>window.lastCopy=t}}));
    await click('复制合并正文');
    assert.equal(await page.evaluate(()=>window.lastCopy),'第一段\n\n改过的第二段');
    await page.locator('#deviceSync').click();
    await click('显示二维码');
    await click('通过手机热点连接');
    assert.ok(ops.includes('hotspot'));
    await page.getByText('正在通过手机热点核对扫码回信',{exact:false}).waitFor();
    const qr=page.locator('.pair-qr');
    await qr.screenshot({path:path.join(out,'qr.png')});
    await page.locator('dialog[open]').screenshot({path:path.join(out,'pairing.png')});
    await click('手动配对');
    await page.getByLabel('设备显示的配对码').fill('1234567890abcdef');
    assert.ok(ops.includes('cancelQR'));
    await click('扫码配对');
    await qr.waitFor();
    Object.assign(state,{qrId:'',check:'000238',pendingId:'phone',name:'手机',canForget:true,confirmPC:true});
    await click('数字一致');
    assert.ok(ops.includes('confirmPC'));
    await page.getByText('请在新设备核对以上数字',{exact:false}).waitFor();
    Object.assign(state,{check:'',pendingId:'',paired:true,devices:[fixture('phone','手机','192.168.43.1')]});
    await click('显示二维码');
    await qr.waitFor();
    Object.assign(state,{qrId:'',check:'300238',pendingId:'pad',name:'平板',confirmPC:true});
    await click('数字一致');
    await page.getByText('请在新设备核对以上数字',{exact:false}).waitFor();
    Object.assign(state,{check:'',pendingId:'',devices:[...state.devices,fixture('pad','平板','192.168.43.9')]});
    const rows=page.locator('.device-row');
    await rows.nth(1).waitFor();
    await page.locator('#dialog').screenshot({path:path.join(out,'devices.png')});
    const pad=rows.nth(1);
    await pad.getByText('立即同步').click();
    await pad.getByText('管理').click();
    await pad.getByLabel('设备名称').fill('我的平板');
    await pad.getByText('保存名称').click();
    await pad.getByText('我的平板').waitFor();
    await click('全部同步');
    await click('显示二维码');
    await qr.waitFor();
    await page.locator('#dialog').getByText('通过原地址核对',{exact:false}).waitFor();
    state.qrId='';
    state.notice='我的平板已通过原配对重连并同步。';
    await page.getByText(state.notice).waitFor();
    await pad.getByText('管理').click();
    await pad.getByRole('button',{name:'解除配对'}).click();
    await page.locator('#accept').click();
    await pad.waitFor({state:'hidden'});
    assert.equal(state.devices[0].id,'phone');
    assert.ok(ops.includes('all')&&ops.includes('now'));
    await page.locator('#closeDialog').click();
    await click('Claude');
    await themeIcons('claude');
    await page.locator('#shelf').screenshot({path:path.join(out,'sidebar-claude.png')});
    assert.equal(await page.locator('html').getAttribute('data-style'),'claude');
    await page.reload();
    await page.locator('#turn-2').waitFor();
    assert.equal(await page.locator('html').getAttribute('data-style'),'claude');
    await page.setViewportSize({width:1110,height:720});
    const shot=name=>page.screenshot({path:path.join(out,name+'.png')});
    await shot('warm');
    await page.locator('#deviceSync').click();
    await click('管理');
    await shot('warm-devices');
    await page.locator('#closeDialog').click();
    await click('使用说明');
    await click('退出本机服务');
    await page.locator('#accept').click();
    await page.getByText('本机服务已退出').waitFor();
    await themeIcons('claude');
    assert.equal(await page.locator('#text').count(),0);
    await shot('exit-warm');
    const count=ops.length;
    await click('Codex');
    await themeIcons('codex');
    await page.mouse.move(0,0);
    await page.waitForTimeout(200);
    assert.equal(await page.getByRole('button',{name:'Codex'}).getAttribute('aria-pressed'),'true');
    await shot('exit-dark');
    await page.setViewportSize({width:550,height:390});
    await page.keyboard.press('Escape');
    await page.waitForTimeout(1800);
    assert.equal(ops.length,count,'sync still polling after exit');
    assert.ok(await page.evaluate(()=>document.documentElement.scrollHeight<=innerHeight+1));
    assert.equal(await page.locator('html').getAttribute('data-style'),'codex');
    assert.deepEqual(errors,[]);
    console.log('desktop: excerpts, QR, manual, two peers, rename, reconnect, unlink, themes, resize and offline exit OK');
  }finally{await b.close();if(errors.length)console.error(errors);}
})().catch(e=>{console.error(e);process.exitCode=1;});
