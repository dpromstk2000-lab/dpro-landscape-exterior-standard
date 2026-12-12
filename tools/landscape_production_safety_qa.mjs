import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHmac} from 'node:crypto';
const worker=await import('data:text/javascript;base64,'+Buffer.from(fs.readFileSync('worker/worker.js','utf8')).toString('base64'));
const id=n=>'00000000-0000-4000-8000-'+String(n).padStart(12,'0');
const tenant=id(1),other=id(2),owner=id(3),staff=id(4),customer=id(5),cust=id(6),admin=id(7),c=id(8);
const env={APP_ENV:'production',SUPABASE_URL:'https://mock.invalid',SUPABASE_SECRET_KEY:'fixture-only',DPRO_ALLOW_LEGACY_HS256:'true',DPRO_AUTH_SECRET:'fixture-only',PRODUCTION_WRITE_ENABLED:'true',PUBLIC_TENANT_ID:tenant,PUBLIC_INQUIRY_ENABLED:'true'};
const b64=x=>Buffer.from(JSON.stringify(x)).toString('base64url');
function jwt(user,claims={}){const p=b64({alg:'HS256',typ:'JWT'})+'.'+b64({sub:user,iss:env.SUPABASE_URL+'/auth/v1',aud:'authenticated',role:'authenticated',exp:Date.now()/1000+3600,...claims});return p+'.'+createHmac('sha256',env.DPRO_AUTH_SECRET).update(p).digest('base64url')}
let calls=[],caseState='in_progress',tenantActive=true,member=true,conflict=false,points=[],scope=false,photoRows=[],objectMode='missing';
const row={id:c,tenant_id:tenant,customer_id:cust,site_id:id(9),title:'架空案件',assigned_staff_ids:[staff]};
const roles=new Map([[owner,'owner'],[staff,'staff'],[customer,'customer'],[admin,'dpro_admin']]);
globalThis.fetch=async(url,init={})=>{
 const u=new URL(url),t=u.pathname.split('/').pop(),m=init.method||'GET',q=u.searchParams;calls.push({table:t,m,q:u.search,body:init.body});
 assert.equal(u.origin,env.SUPABASE_URL,'real network forbidden');
 if(u.pathname.startsWith('/storage/v1/object/authenticated/')){
  assert.equal(m,'HEAD');assert.equal(init.headers.authorization,'Bearer fixture-only');
  return new Response(null,{status:objectMode==='missing'?404:200,headers:{'content-type':objectMode==='type'?'text/html':'image/jpeg','content-length':objectMode==='size'?'12582913':'1024'}});
 }
 if(u.pathname.startsWith('/storage/v1/object/sign/'))return Response.json({signedURL:'/object/sign/fixture?token=fixture'});
 assert.ok(u.pathname.startsWith('/rest/v1/'),'unexpected external service');
 let out=[];
 if(t==='landscape_estimate_action_r4'){const p=JSON.parse(init.body);assert.equal(p.p_tenant,tenant);assert.equal(p.p_case,c);assert.equal(p.p_actor,p.p_action==='send'?owner:customer);return Response.json({ok:true,estimate:{id:p.p_estimate,status:p.p_action==='send'?'sent':p.p_action},case:{...row,status:p.p_action==='returned'?'estimate_draft':'estimate_sent'}})}
 if(t==='landscape_transition_r4'){const p=JSON.parse(init.body);assert.equal(p.p_tenant,tenant);assert.equal(p.p_actor,owner);return Response.json({ok:false,error:'ESTIMATE_ACCEPTANCE_REQUIRED'})}
 if(t==='landscape_owner_write_r4'){const p=JSON.parse(init.body);assert.equal(p.p_tenant,tenant);assert.equal(p.p_actor,owner);const key={company:'company',customer:'customer',staff_edit:'staff',maintenance:'maintenance',maintenance_complete:'maintenance',cost:'cost'}[p.p_action];assert.ok(key);return Response.json({ok:true,[key]:{id:id(18)}})}
 if(t==='landscape_estimate_create_r4'){const p=JSON.parse(init.body);assert.equal(p.p_tenant,tenant);assert.equal(p.p_actor,owner);assert.equal(p.p_case,c);return Response.json({ok:true,estimate:{id:id(14),total_yen:1000,items:p.p_items}})}
 if(t==='landscape_completion_r4'){const p=JSON.parse(init.body);assert.equal(p.p_tenant,tenant);assert.equal(p.p_case,c);assert.equal(p.p_actor,customer);return Response.json({ok:true,approval:{id:id(15),status:p.p_action},case:{...row,status:p.p_action==='returned'?'in_progress':'completed'}})}
 if(t==='landscape_schedule_create_r4'){const p=JSON.parse(init.body);assert.equal(p.p_tenant,tenant);assert.equal(p.p_actor,owner);assert.equal(p.p_case,c);return Response.json(!member?{ok:false,error:'STAFF_INVALID'}:conflict?{ok:false,error:'SCHEDULE_CONFLICT'}:{ok:true,schedule:{id:id(12)}})}
 if(t==='landscape_case_create_r4'){const p=JSON.parse(init.body);assert.equal(p.p_tenant,tenant);assert.equal(p.p_actor,owner);assert.equal(p.p_customer,cust);return Response.json({ok:true,case:{...row,status:'inquiry'}})}
 if(t==='landscape_user_access'){if(q.has('user_id')&&q.get('user_id').startsWith('in.'))out=member?[{user_id:staff}]:[];else{const user=q.get('user_id')?.slice(3);if(roles.has(user))out=[{user_id:user,tenant_id:tenant,dpro_role:roles.get(user),customer_id:user===customer?cust:null,support_scoped:scope}];}}
 else if(t==='landscape_tenants')out=tenantActive?[{id:tenant}]:[];
 else if(t==='landscape_customers')out=[{id:cust,name:'架空'}];
 else if(t==='landscape_cases'&&m==='GET')out=q.has('id')&&q.get('id')!=='eq.'+c?[]:[{...row,status:caseState}];
 else if(t==='landscape_sites')out=[{id:id(9),name:'架空庭',address_summary:'架空市',access_note:'internal access note'}];
 else if(t==='landscape_photo_points')out=points;
 else if(t==='landscape_photos'&&m==='GET')out=photoRows;
 else if(t==='landscape_photos'&&m==='POST')out=[{id:id(22),...JSON.parse(init.body)[0]}];
 else if(t==='landscape_estimates')out=[{id:id(10),status:'draft',total_yen:9000},{id:id(11),status:'sent',total_yen:1000}];
 else if(t==='landscape_estimate_items')out=[{estimate_id:id(11),item_name:'剪定',qty:1,amount_yen:1000}];
 else if(t==='landscape_work_logs')out=[{note:'internal note'}];
 else if(t==='landscape_followups')out=[{status:'candidate',note:'internal candidate'}];
 else if(t==='landscape_schedule_events'&&m==='GET')out=conflict?[{staff_ids:[staff]}]:[];
 else if(t==='landscape_schedule_events'&&m==='POST')out=[{id:id(12)}];
 else if(t==='landscape_cases'&&m==='PATCH')out=[row];
 return Response.json(out);
};
async function req(path,{user=owner,token,body,over={}}={}){calls=[];const h={'content-type':'application/json'};if(user||token)h.authorization='Bearer '+(token||jwt(user));const r=await worker.handle(new Request('https://worker.invalid/api/landscape/v1'+path,{method:body===undefined?'GET':'POST',headers:h,body:body===undefined?undefined:JSON.stringify(body)}),{...env,...over});return{status:r.status,body:await r.json()}}
let count=0;
async function test(name,fn){await fn();console.log('PASS '+name);count++}
function code(r,status,error){assert.equal(r.status,status,JSON.stringify(r));if(error)assert.equal(r.body.error,error)}
await test('DEMO token denied production',async()=>code(await req('/cases',{token:'demo-owner'}),401));
await test('DEMO reset denied production',async()=>code(await req('/demo/prepare',{body:{}}),403));
await test('missing expiration denied',async()=>code(await req('/cases',{token:jwt(owner,{exp:null})}),401));
await test('suspended tenant denied',async()=>{tenantActive=false;code(await req('/cases'),401);tenantActive=true});
await test('unscoped support denied',async()=>code(await req('/cases',{user:admin}),401));
await test('customer cannot read directory',async()=>code(await req('/owner-directory',{user:customer}),403));
await test('owner directory tenant scope',async()=>{code(await req('/owner-directory'),200);for(const x of calls.filter(x=>['landscape_customers','landscape_sites','landscape_inquiries'].includes(x.table)))assert.ok(x.q.includes('tenant_id=eq.'+tenant))});
await test('customer data minimization',async()=>{const r=await req('/cases/'+c,{user:customer});code(r,200);assert.deepEqual(r.body.case.estimates.map(e=>e.status),['sent']);assert.deepEqual(r.body.case.work_logs,[]);assert.deepEqual(r.body.case.followups,[]);assert.equal(r.body.case.site.access_note,undefined)});
await test('other case denied',async()=>code(await req('/cases/'+id(100),{user:customer}),404));
await test('guard blocks regular writes',async()=>code(await req('/cases/'+c+'/survey',{body:{},over:{PRODUCTION_WRITE_ENABLED:'false'}}),423));
await test('guard blocks public inquiry',async()=>{code(await req('/inquiries',{user:null,body:{},over:{PRODUCTION_WRITE_ENABLED:'false'}}),423);assert.equal(calls.length,0)});
await test('guard blocks LINE webhook',async()=>{code(await req('/line/webhook',{user:null,body:{},over:{PRODUCTION_WRITE_ENABLED:'false'}}),423);assert.equal(calls.length,0)});
await test('LINE default disabled',async()=>{code(await req('/line/webhook',{user:null,body:{}}),403,'LINE_WEBHOOK_DISABLED');code(await req('/notifications/process',{body:{}}),403,'LINE_SEND_DISABLED')});
await test('completion transition bypass denied',async()=>code(await req('/cases/'+c+'/transition',{body:{to:'completion_review'}}),409,'COMPLETION_WORKFLOW_REQUIRED'));
await test('completion requires photo points',async()=>code(await req('/cases/'+c+'/completion/submit',{body:{}}),409,'REQUIRED_PHOTOS_MISSING'));
await test('completion wrong state denied',async()=>{caseState='completed';code(await req('/cases/'+c+'/completion/submit',{body:{}}),409,'COMPLETION_STATE_INVALID');code(await req('/cases/'+c+'/completion/respond',{user:customer,body:{decision:'approved'}}),409,'COMPLETION_STATE_INVALID');caseState='in_progress'});
const day=new Date(Date.now()+7*86400000).toISOString().slice(0,10),valid={start_at:day+'T09:00:00+09:00',end_at:day+'T10:00:00+09:00',staff_ids:[staff],type:'work'};
await test('schedule off-grid and past denied',async()=>{code(await req('/cases/'+c+'/schedule',{body:{...valid,start_at:day+'T09:15:00+09:00'}}),400,'SCHEDULE_TIME_INVALID');code(await req('/cases/'+c+'/schedule',{body:{...valid,start_at:'2000-01-01T09:00:00+09:00'}}),400,'SCHEDULE_TIME_INVALID')});
await test('schedule cross-tenant or inactive staff denied',async()=>{member=false;code(await req('/cases/'+c+'/schedule',{body:valid}),400,'STAFF_INVALID');member=true});
await test('schedule conflict denied',async()=>{conflict=true;code(await req('/cases/'+c+'/schedule',{body:valid}),409,'SCHEDULE_CONFLICT');conflict=false});
await test('valid schedule accepted in mock only',async()=>code(await req('/cases/'+c+'/schedule',{body:valid}),201));
await test('past followup denied',async()=>code(await req('/cases/'+c+'/followup',{body:{candidate_date:'2000-01-01'}}),400,'FOLLOWUP_DATE_INVALID'));
await test('case create uses atomic RPC and server tenant',async()=>{code(await req('/cases',{body:{customer_id:cust,site_name:'架空庭',title:'架空案件',tenant_id:other}}),201);assert.equal(calls.filter(x=>x.m==='POST').length,1);assert.equal(calls.at(-1).table,'landscape_case_create_r4')});
await test('schedule writes only atomic RPC',async()=>{code(await req('/cases/'+c+'/schedule',{body:valid}),201);assert.equal(calls.filter(x=>x.m!=='GET').length,1);assert.equal(calls.at(-1).table,'landscape_schedule_create_r4')});
await test('estimate create atomic RPC only',async()=>{code(await req('/cases/'+c+'/estimate',{body:{items:[{name:'剪定',qty:1,amount_yen:1000}]}}),201);assert.equal(calls.filter(x=>x.m!=='GET').length,1);assert.equal(calls.at(-1).table,'landscape_estimate_create_r4')});
await test('negative estimate rejected before RPC',async()=>{code(await req('/cases/'+c+'/estimate',{body:{items:[{name:'剪定',qty:1,amount_yen:-1}]}}),400,'ESTIMATE_ITEMS_REQUIRED');assert.equal(calls.filter(x=>x.m!=='GET').length,0)});
await test('completion return atomic RPC only',async()=>{caseState='completion_review';const r=await req('/cases/'+c+'/completion/respond',{user:customer,body:{decision:'returned'}});code(r,200);assert.equal(r.body.case.status,'in_progress');assert.equal(calls.filter(x=>x.m!=='GET').length,1);assert.equal(calls.at(-1).table,'landscape_completion_r4');caseState='in_progress'});
await test('owner management writes scoped atomic RPC',async()=>{for(const [path,body,action] of [['/owner-settings',{name:'架空'},'company'],['/customers',{name:'架空'},'customer'],['/owner-staff/'+staff,{name:'架空',active:false},'staff_edit'],['/cases/'+c+'/cost',{amount_yen:100},'cost'],['/cases/'+c+'/maintenance',{interval_months:3},'maintenance'],['/cases/'+c+'/maintenance/'+id(18)+'/complete',{expected_date:'2026-12-12'},'maintenance_complete']]){code(await req(path,{body:{...body,tenant_id:other}}),201);assert.equal(calls.filter(x=>x.m!=='GET').length,1);assert.equal(JSON.parse(calls.at(-1).body).p_action,action)}});
await test('owner management denies staff and customer',async()=>{for(const user of [staff,customer])for(const path of ['/owner-settings','/customers','/owner-staff/'+staff,'/cases/'+c+'/cost','/cases/'+c+'/maintenance']){code(await req(path,{user,body:{}}),403);assert.equal(calls.filter(x=>x.m!=='GET').length,0)}});
await test('no auth provisioning from owner roster',async()=>{code(await req('/owner-staff',{body:{name:'test'}}),409,'STAFF_PROVISIONING_REQUIRED');assert.equal(calls.filter(x=>x.m!=='GET').length,0)});
await test('cost and maintenance not returned to staff or customer',async()=>{for(const user of [staff,customer]){const r=await req('/cases/'+c,{user});code(r,200);assert.equal(r.body.case.costs,undefined);assert.equal(r.body.case.maintenance,undefined);assert.ok(!calls.some(x=>['landscape_costs','landscape_maintenance'].includes(x.table)))}});
await test('estimate send/respond only through atomic RPC',async()=>{caseState='estimate_draft';let r=await req('/cases/'+c+'/estimate/'+id(10)+'/send',{body:{}});code(r,200);assert.equal(r.body.notification.reason,'LINE_SEND_DISABLED');assert.equal(calls.filter(x=>x.m!=='GET').length,1);caseState='estimate_sent';r=await req('/cases/'+c+'/estimate/'+id(10)+'/respond',{user:customer,body:{decision:'returned'}});code(r,200);assert.equal(r.body.case.status,'estimate_draft');assert.equal(calls.filter(x=>x.m!=='GET').length,1);caseState='in_progress'});
await test('estimate action role restrictions',async()=>{code(await req('/cases/'+c+'/estimate/'+id(10)+'/send',{user:staff,body:{}}),403);code(await req('/cases/'+c+'/estimate/'+id(10)+'/respond',{body:{decision:'accepted'}}),403)});
await test('contract without accepted estimate rejected by RPC',async()=>{caseState='estimate_sent';code(await req('/cases/'+c+'/transition',{body:{to:'contracted'}}),409,'ESTIMATE_ACCEPTANCE_REQUIRED');assert.equal(calls.at(-1).table,'landscape_transition_r4');caseState='estimate_draft';code(await req('/cases/'+c+'/transition',{body:{to:'estimate_sent'}}),409,'ESTIMATE_WORKFLOW_REQUIRED');assert.equal(calls.filter(x=>x.m!=='GET').length,0);caseState='in_progress'});
await test('photo metadata cannot be saved for missing wrong-type or oversized object',async()=>{const p=id(20),path=tenant+'/cases/'+c+'/'+p+'/before/'+id(21)+'.jpg';points=[{id:p,name:'施工箇所',required_before:true}];for(const mode of ['missing','type','size']){objectMode=mode;code(await req('/cases/'+c+'/photos',{body:{photo_point_id:p,phase:'before',storage_path:path,shared_with_customer:true}}),409,'PHOTO_OBJECT_UNAVAILABLE');assert.equal(calls.filter(x=>x.table==='landscape_photos'&&x.m==='POST').length,0)}objectMode='ok';code(await req('/cases/'+c+'/photos',{body:{photo_point_id:p,phase:'before',storage_path:path,shared_with_customer:true}}),201);points=[]});
await test('completion rejects missing or unshared required object',async()=>{const p=id(20);points=[{id:p,name:'施工箇所',required_before:true,required_after:true}];photoRows=['before','after'].map(phase=>({photo_point_id:p,phase,storage_path:tenant+'/cases/'+c+'/'+p+'/'+phase+'/'+id(21)+'.jpg',shared_with_customer:true}));objectMode='missing';code(await req('/cases/'+c+'/completion/submit',{body:{}}),409,'REQUIRED_PHOTOS_MISSING');objectMode='ok';photoRows[1].shared_with_customer=false;code(await req('/cases/'+c+'/completion/submit',{body:{}}),409,'REQUIRED_PHOTOS_MISSING');assert.ok(!calls.some(x=>x.table==='landscape_completion_r4'));points=[];photoRows=[]});
console.log('TOTAL '+count+' PASS — mocked production worker; no live writes or LINE.');
