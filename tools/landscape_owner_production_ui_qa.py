from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from datetime import datetime, timedelta, timezone
import json,mimetypes
ROOT=Path('site').resolve()
BASE='https://dpromstk2000-lab.github.io/dpro-landscape-exterior-standard/'
API=BASE+'fixture-api'
today=datetime.now(timezone(timedelta(hours=9))).date().isoformat()
future=(datetime.now(timezone(timedelta(hours=9)))+timedelta(days=5)).date().isoformat()
with sync_playwright() as p:
 browser=p.chromium.launch()
 for width in [1440,390]:
  ctx=browser.new_context(viewport={'width':width,'height':900})
  company={'id':'fixture-company','name':'初期会社','phone':'','address':'','hours':''}
  staff=[{'id':'fixture-staff','name':'担当者','job':'現場','active':True},{'id':'inactive','name':'停止者','job':'現場','active':False}]
  customers=[{'id':'fixture-customer','name':'既存顧客','phone':'00000000000','address':'架空市'}]
  case={'id':'fixture-case','title':'検証案件','status':'in_progress','category':'剪定','customer_request':'検証','estimates':[{'id':'e1','status':'accepted','version_no':1,'total_yen':10000}],'photo_points':[],'schedule':[],'maintenance':[],'costs':[]}
  blocked=[]; writes=[]; errors=[]; enabled=True; deny=False; uploads=[]
  ctx.add_init_script("sessionStorage.setItem('dpro_landscape_supabase_session_v1',JSON.stringify({access_token:'fixture-owner-token',expires_at:4102444800}));")
  def route(r):
   u=r.request.url;m=r.request.method
   if u==BASE+'fixture-upload' and m=='PUT':
    uploads.append(r.request.post_data_buffer);r.fulfill(status=200,body='');return
   if u.startswith(API+'/'):
    path=u[len(API):].split('?')[0]
    assert r.request.headers.get('authorization')=='Bearer fixture-owner-token'
    body=r.request.post_data_json if m=='POST' else {}
    out=None; status=200
    if m=='GET':
     if path=='/cases':out={'cases':[case]}
     elif path=='/cases/fixture-case':out={'case':case}
     elif path=='/owner-directory':out={'customers':customers,'inquiries':[],'sites':[]}
     elif path=='/owner-settings':out={'company':company,'staff':staff,'staff_provisioning':'contract_admin_only'}
     elif path=='/owner-planning':out={'cases':[case]}
     elif path=='/system-check':out={'checks':[{'id':'fixture','status':'PASS','detail':'mock only'}]}
    elif m=='POST':
     writes.append((path,body))
     if deny:out={'ok':False,'error':'PRODUCTION_WRITE_GUARD'};status=423
     elif path=='/owner-settings':company.update(body);out={'company':company}
     elif path=='/customers':
      row={'id':'new-customer',**body};customers.append(row);out={'customer':row}
     elif path=='/owner-staff/fixture-staff':
      staff[0].update(body);out={'staff':staff[0]}
     elif path=='/cases/fixture-case/schedule':
      assert body['staff_ids']==['fixture-staff'];case['schedule'].append({'id':'s1','status':'confirmed',**body});out={'schedule':case['schedule'][-1]}
     elif path=='/cases/fixture-case/maintenance':
      case['maintenance'].append({'id':'m1','status':'active','history':[],**body});out={'maintenance':case['maintenance'][-1]}
     elif path=='/cases/fixture-case/maintenance/m1/complete':
      assert body=={'expected_date':today},body
      a=case['maintenance'][0];a['next_date']=future;a['history'].append({'completed_date':today});out={'maintenance':a}
     elif path=='/cases/fixture-case/estimate/e2/send':
      case['estimates'][-1]['status']='sent';case['status']='estimate_sent';out={'estimate':case['estimates'][-1],'case':case,'notification':{'queued':False}}
     elif path=='/cases/fixture-case/estimate/e2/respond':
      assert body['decision']=='accepted';case['estimates'][-1]['status']='accepted';out={'estimate':case['estimates'][-1],'case':case}
     elif path=='/cases/fixture-case/photos/sign-upload':
      assert body['phase']=='before';out={'signed_url':BASE+'fixture-upload','storage_path':'fixture-photo'}
     elif path=='/cases/fixture-case/photos':
      assert body['storage_path']=='fixture-photo' and body['shared_with_customer'] is True and uploads;out={'photo':{'id':'p1'}}
     elif path=='/cases/fixture-case/cost':
      case['costs'].append({'id':'cost1',**body,'amount_yen':str(body['amount_yen'])});out={'cost':case['costs'][-1]}
    if out is None:blocked.append((m,path));r.fulfill(status=404,json={'error':'unexpected'});return
    r.fulfill(status=status,json={'ok':status==200,**out});return
   if m!='GET' or not u.startswith(BASE):blocked.append((m,u));r.abort();return
   name=u[len(BASE):].split('?')[0]
   if name=='config.js':
    config={'systemId':'dpro_landscape_exterior','demo':False,'ownerR4Enabled':enabled,'apiBase':API,'loginPage':'login.html'}
    r.fulfill(content_type='application/javascript',body='window.DPRO_LANDSCAPE_CONFIG=Object.freeze('+json.dumps(config)+');');return
   path=(ROOT/name).resolve()
   if not path.is_relative_to(ROOT) or not path.is_file():blocked.append(('missing',u));r.abort();return
   r.fulfill(path=str(path),content_type=mimetypes.guess_type(str(path))[0] or 'application/octet-stream')
  ctx.route('**/*',route)
  pg=ctx.new_page();pg.on('pageerror',lambda e:errors.append(str(e)))
  def view(id):
   if width<700 and not pg.locator('#landscapeOwnerSidebar').is_visible():pg.locator('#ownerMenuToggle').click()
   pg.locator('#landscapeOwnerSidebar a[href="#'+id+'"]').click()
   expect(pg.locator('#'+id)).to_be_visible()
  def fill(form,name,value):pg.locator(f'#{form} [name="{name}"]').fill(value)
  def save(form,notice):
   pg.locator('#'+form+' [type=submit]').click()
   expect(pg.locator(notice)).to_contain_text('保存しました')
  pg.goto(BASE+'owner.html')
  expect(pg.locator('#ownerUiRelease')).to_have_text('BODY R4｜業務別表示')
  expect(pg.locator('#modeBadge')).to_have_text('PRODUCTION')
  expect(pg.locator('#reset')).to_be_hidden()
  expect(pg.locator('#reset')).to_be_disabled()
  assert pg.locator('#reset').evaluate('(el)=>el.onclick===null')
  assert pg.evaluate("async()=>{try{await (await import('./app-core.js')).api('/demo/prepare',{method:'POST',role:'owner',body:{}});return 'unexpected success'}catch(e){return e.message}}")=='DEMO_ENDPOINT_DISABLED_IN_PRODUCTION'
  expect(pg.locator('#ownerDashboardLinks')).to_be_visible()
  view('ownerDirectory')
  expect(pg.locator('#directoryList')).to_contain_text('既存顧客')
  fill('addCustomer','name','追加顧客');fill('addCustomer','phone','00000000000');fill('addCustomer','address','架空市')
  save('addCustomer','#directoryNotice')
  expect(pg.locator('#directoryList')).to_contain_text('追加顧客')
  view('ownerSettings')
  expect(pg.locator('#companyForm [name=name]')).to_have_value('初期会社')
  assert not pg.locator('#staffForm').is_visible()
  fill('companyForm','name','更新会社');save('companyForm','#settingsNotice')
  pg.locator('#staffDirectory [data-staff-id=fixture-staff] [name=name]').fill('更新担当')
  pg.locator('#staffDirectory [data-staff-id=fixture-staff] [type=submit]').click()
  expect(pg.locator('#settingsNotice')).to_contain_text('保存しました')
  view('ownerOperations')
  sel=pg.locator('#scheduleForm [name=assign]')
  expect(sel).to_contain_text('更新担当')
  assert '停止者' not in sel.inner_text()
  sel.select_option('fixture-staff')
  fill('scheduleForm','start_date',future);fill('scheduleForm','end_date',future)
  save('scheduleForm','#opsNotice')
  view('ownerPlanning')
  pg.locator('#calendarDate').fill(future);pg.locator('#ownerPlanning [data-mode=day]').click()
  expect(pg.locator('#calendarGrid')).to_contain_text('検証案件')
  view('ownerRecurringCost')
  fill('maintenanceForm','next_date',today);fill('maintenanceForm','note','定期管理検証')
  save('maintenanceForm','#recurringCostNotice')
  pg.get_by_role('button',name='実施完了・次回更新').click()
  expect(pg.locator('#maintenanceList')).to_contain_text(future)
  fill('costForm','amount_yen','3000');fill('costForm','note','原価検証')
  save('costForm','#recurringCostNotice')
  expect(pg.locator('#costForm')).to_contain_text('7,000')
  pg.reload()
  expect(pg.locator('#costList')).to_contain_text('原価検証')
  view('ownerSettings')
  expect(pg.locator('#companyForm [name=name]')).to_have_value('更新会社')
  deny=True
  fill('companyForm','name','禁止更新')
  pg.locator('#companyForm [type=submit]').click()
  expect(pg.locator('#settingsNotice')).to_contain_text('PRODUCTION_WRITE_GUARD')
  assert company['name']=='更新会社'
  assert not any(x[0]=='/demo/prepare' or x[0]=='/owner-staff' for x in writes)
  assert not blocked,blocked
  assert not errors,errors
  print(f'PASS production-mode owner UI contract {width}px (mock HTTP, no real credentials)',flush=True)
  deny=False
  case['status']='estimate_draft';case['estimates']=[{'id':'e2','status':'draft','version_no':2,'total_yen':12000}];case['photo_points']=[{'id':'point1','name':'施工箇所','required_before':True,'required_after':True}]
  pg.goto(BASE+'owner.html');view('ownerOperations')
  pg.once('dialog',lambda d:d.accept())
  pg.get_by_role('button',name='お客様画面へ見積提示').click()
  expect(pg.locator('#estimateHistory')).to_contain_text('sent')
  pg.once('dialog',lambda d:d.accept())
  pg.locator('[data-before-point=point1]').set_input_files({'name':'fixture.png','mimeType':'image/png','buffer':b'\x89PNG\r\n\x1a\n'})
  expect(pg.locator('#opsNotice')).to_contain_text('保存しました')
  assert len(uploads)==1
  pg.goto(BASE+'customer.html')
  expect(pg.locator('#acceptEstimate')).to_be_visible()
  pg.once('dialog',lambda d:d.accept())
  pg.locator('#acceptEstimate').click()
  expect(pg.locator('#notice')).to_contain_text('見積の回答を保存しました')
  expect(pg.locator('#acceptEstimate')).to_have_count(0)
  assert case['estimates'][-1]['status']=='accepted'
  assert not blocked,blocked
  assert not errors,errors
  print(f'PASS estimate presentation/response and before-photo upload UI {width}px (mock HTTP)',flush=True)
  pg.goto(BASE+'system-check.html')
  expect(pg.locator('#summary')).to_contain_text('全blocking check PASS')
  expect(pg.locator('#prepare')).to_be_hidden()
  expect(pg.locator('#prepare')).to_be_disabled()
  assert pg.locator('#prepare').evaluate('(el)=>el.onclick===null')
  assert not any(x[0]=='/demo/prepare' for x in writes)
  assert not blocked,blocked
  assert not errors,errors
  print(f'PASS production reset UI and API guard {width}px',flush=True)
  enabled=False
  pg.goto(BASE+'owner.html')
  expect(pg.locator('#detail > h3:first-child')).to_have_text('検証案件')
  expect(pg.locator('#detail > h3:first-child')).to_be_visible()
  assert not pg.locator('#ownerDashboardLinks').is_visible()
  assert not pg.locator('#ownerDirectory').is_visible()
  assert not pg.locator('#ownerSettings').is_visible()
  expect(pg.locator('#reset')).to_be_hidden()
  expect(pg.locator('#reset')).to_be_disabled()
  print(f'PASS explicit enablement gate {width}px',flush=True)
  ctx.close()
 browser.close()
