const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs');
(async()=>{
 const browser=await chromium.launch({executablePath:'/opt/hadey/operations/reports/htim-stitch-20261213/tooling/browsers/chromium_headless_shell-1208/chrome-headless-shell-linux64/chrome-headless-shell'});
 try {for(const width of [390,1280]){
  const page=await browser.newPage({viewport:{width,height:900}});
  const errors=[];page.on('pageerror',error=>errors.push(error.message));
  let rows=[],writes=0,activation=false,refreshes=0;
  await page.route('**/*',async route=>{
   const request=route.request(),url=new URL(request.url()),p=url.pathname;
   assert.equal(url.origin,'http://rvm.test');
   if(p==='/')return route.fulfill({path:'build/rvm-frontend-next/dist/index.html'});
   if(p.startsWith('/assets/'))return route.fulfill({path:path.join('build/rvm-frontend-next/dist/assets',path.basename(p))});
   if(p==='/api/auth/status')return route.fulfill({json:{setup_required:false}});
   if(p==='/api/auth/me')return route.fulfill({json:{username:'Synthetic Admin',role:'admin',mfa_enabled:false}});
   if(p==='/api/health/ready')return route.fulfill({json:{status:'ready'}});
   if(p==='/api/info')return route.fulfill({json:{version:'synthetic'}});
   if(p==='/api/pbx/servers')return route.fulfill({json:[{id:1,name:'Synthetic PBX',enabled:true,connector_enabled:true,connector_tenants:['alpha.example']}]});
   if(p==='/api/customers/servers/1')return route.fulfill({json:{customers:[{domain_uuid:'00000000-0000-0000-0000-000000000001',domain_name:'alpha.example'},{domain_uuid:'00000000-0000-0000-0000-000000000002',domain_name:'beta.example'}]}});
   if(p==='/api/change-requests/capabilities')return route.fulfill({json:{objects:[{name:'extension',id_field:'extension_uuid',required:['extension'],fields:['extension','description','enabled'],operations:['create','update']},{name:'domain',id_field:'domain_uuid',required:['domain_name'],fields:['domain_name','domain_enabled'],operations:['create']}],activation_available:activation,activation_objects:activation?['ivr_option','ring_group_destination']:[]}});
   if(p==='/api/change-requests'){
    if(request.method()==='POST'){
     const data=request.postDataJSON();assert.equal(data.server_id,1);assert.equal(data.domain_uuid,'00000000-0000-0000-0000-000000000001');assert.equal(data.action,'extension.create');assert.deepEqual(data.payload,{extension:'99001',description:'Synthetic test'});
     rows=[{...data,id:1,status:'pending',requested_by:'Synthetic Admin'}];return route.fulfill({json:rows[0]});
    }return route.fulfill({json:{requests:rows}});
   }
   if(p==='/api/change-requests/1/approve'){rows[0].status='approved';return route.fulfill({json:rows[0]})}
   if(p==='/api/change-requests/1/execute'){writes++;rows[0].execution_state='pending_activation';return route.fulfill({json:{state:'pending_activation'}})}
   if(p==='/api/change-requests/2/activate'){refreshes++;rows[1].execution_state='runtime_refresh_completed';return route.fulfill({json:{state:'runtime_refresh_completed'}})}
   if(p==='/rex-logo.png'||p==='/rex-favicon.png')return route.fulfill({status:404,body:''});
   throw Error('Unexpected request '+p);
  });
  await page.goto('http://rvm.test');
  if(width<760)await page.getByRole('button',{name:'Toggle navigation'}).click();
  else {await page.locator('.sidebar').hover();await page.getByRole('button',{name:'Toggle navigation'}).click();}
  await page.getByRole('button',{name:'Change Requests',exact:true}).click();
  await page.getByRole('heading',{name:'PBX provisioning',exact:true}).waitFor();
  await page.getByRole('combobox',{name:'PBX server',exact:true}).selectOption('1');
  await page.getByRole('combobox',{name:'Customer',exact:true}).selectOption('00000000-0000-0000-0000-000000000001');
  assert.equal(await page.getByRole('option',{name:'beta.example',exact:true}).count(),0);
  await page.getByRole('textbox',{name:'extension *',exact:true}).fill('99001');
  await page.getByRole('textbox',{name:'description',exact:true}).fill('Synthetic test');
  await page.getByRole('textbox',{name:'Reason',exact:true}).fill('Isolated browser provisioning test');
  await page.getByRole('button',{name:'Submit for review'}).click();
  await page.getByRole('button',{name:'Approve',exact:true}).click();
  await page.getByRole('button',{name:'Execute approved change'}).click();
  await page.locator('.provisioning-requests').getByText('Saved to PBX · activation pending',{exact:true}).waitFor();
  assert.equal(writes,1);assert.equal(await page.getByRole('button',{name:'Execute approved change'}).count(),0);
  assert.equal(await page.getByRole('button',{name:'Activate saved change'}).count(),0);
  activation=true;rows.push({...rows[0],id:2,action:'ivr_option.create'});
  await page.getByRole('button',{name:'Reload requests'}).click();
  await page.getByRole('button',{name:'Activate saved change'}).click();
  await page.getByText('Runtime refreshed. Telephone acceptance has not been verified.').waitFor();
  assert.equal(refreshes,1);
  assert.equal(await page.getByRole('button',{name:'Activate saved change'}).count(),0);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  assert.deepEqual(errors,[]);
  console.log(`PASS provisioning form, scope, approve/execute and no overflow at ${width}px`);
  await page.close();
 }}finally{await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1});
