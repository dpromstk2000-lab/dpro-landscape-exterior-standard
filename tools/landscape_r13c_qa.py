from pathlib import Path
from playwright.sync_api import sync_playwright, Error
import mimetypes, json, fitz
ROOT=Path('site').resolve()
OUT=Path('landscape-r13c-evidence');OUT.mkdir(exist_ok=True)
BASE='https://dpromstk2000-lab.github.io/dpro-landscape-exterior-standard/'
results=[]
def close_child(child,parent):
 assert not child.is_closed() and not parent.is_closed()
 try:
  with child.expect_event('close',timeout=10000):
   try:child.locator('#closeTab').click()
   except Error as exc:
    if not child.is_closed() or 'Target page, context or browser has been closed' not in str(exc):raise
 except Error:
  if not child.is_closed():raise
 assert child.is_closed() and not parent.is_closed()
 assert len(parent.context.pages)==1
with sync_playwright() as p:
 browser=p.chromium.launch()
 for width in (1440,768,390,320):
  for role,file in [('owner','owner.html'),('staff','staff.html'),('customer','customer.html'),('public','index.html'),('owner','system-check.html')]:
   ctx=browser.new_context(viewport={'width':width,'height':900},has_touch=width<500,is_mobile=width<500)
   blocked=[];errors=[]
   def route(r):
    u=r.request.url
    if r.request.method!='GET' or not u.startswith(BASE):
     blocked.append((r.request.method,u));r.abort();return
    path=(ROOT/u[len(BASE):].split('?')[0]).resolve()
    if not path.is_relative_to(ROOT) or not path.is_file():
     blocked.append(('missing',u));r.abort();return
    r.fulfill(path=str(path),content_type=mimetypes.guess_type(str(path))[0] or 'application/octet-stream')
   ctx.route('**/*',route)
   pg=ctx.new_page();pg.on('pageerror',lambda e:errors.append(str(e)))
   pg.goto(BASE+file);pg.locator('#landscapeR13cEntry').wait_for(state='attached')
   if file=='owner.html' and width<700:
    pg.locator('#ownerMenuToggle').click()
   assert pg.locator('#landscapeR13cEntry:visible').count()==1
   if file=='owner.html':
    assert pg.locator('#landscapeOwnerSidebar #landscapeR13cEntry').count()==1
    assert pg.locator('#landscapeDemoNav #landscapeR13cEntry').count()==0
    assert pg.locator('#landscapeOwnerSidebar').is_visible()
    sb=pg.locator('#landscapeOwnerSidebar').bounding_box()
    en=pg.locator('#landscapeR13cEntry').bounding_box()
    assert sb['x']==0 and en['y']+en['height']<=sb['y']+sb['height']+1
    assert sb['y']+sb['height']-en['y']-en['height']<=35
    for a in pg.locator('#landscapeOwnerSidebar nav a[href^="#"]').all():
     href=a.get_attribute('href')
     pg.locator(href).wait_for(state='attached')
    if width>=700:
     content=pg.locator('main').bounding_box()
     assert content['x']>=sb['width']-1
    pg.screenshot(path=str(OUT/f'owner-{width}-sidebar.png'))
   assert pg.locator('.topbar a[href="tutorial.html"]:visible,.topbar a[href="guide-center.html"]:visible').count()==0
   if file=='staff.html':pg.locator('#cases button:first-child').wait_for()
   if file=='owner.html':
    pg.locator('#detail > h3:first-child').wait_for(state='attached')
    assert pg.locator('main').get_attribute('data-owner-view')=='dashboard'
    assert pg.locator('#ownerDashboard').is_visible() and not pg.locator('#ownerDirectory').is_visible() and not pg.locator('#ownerSettings').is_visible()
   if file=='staff.html':pg.locator('#work > h3:first-child').wait_for()
   if file=='customer.html':pg.locator('#approval > :first-child').wait_for()
   if file=='system-check.html':pg.locator('#checks .card').first.wait_for()
   if file=='index.html':pg.locator('#message').fill('R13C QA 入力保持テスト（架空）')
   pg.locator('#landscapeR13cEntry').scroll_into_view_if_needed()
   before=pg.evaluate("({url:location.href,scroll:scrollY,values:[...document.querySelectorAll('main input,main textarea')].map(x=>x.value),body:(()=>{const c=document.querySelector('main').cloneNode(true);c.querySelectorAll('[style]').forEach(e=>{if(!e.getAttribute('style').trim())e.removeAttribute('style')});return c.innerHTML})()})")
   pg.locator('#landscapeR13cEntry').click()
   assert pg.locator('#landscapeR13cModal').is_visible()
   assert pg.locator('.r13c-cards>*').count()==3
   cards=pg.locator('.r13c-cards>*').all()
   assert [c.locator('b').inner_text() for c in cards]==['役割別操作ガイド','体験型チュートリアル','印刷用操作マニュアル']
   assert [c.evaluate("(el)=>getComputedStyle(el).backgroundColor") for c in cards]==['rgb(243, 248, 255)','rgb(247, 252, 248)','rgb(255, 251, 242)']
   rects=[c.bounding_box() for c in cards]
   assert (rects[0]['y']==rects[1]['y']==rects[2]['y']) if width>=650 else (rects[0]['y']<rects[1]['y']<rects[2]['y'])
   assert pg.locator('#landscapeR13cEntry').evaluate("(el)=>el.parentElement.lastElementChild===el")
   box=pg.locator('#landscapeR13cModal').bounding_box()
   assert box['x']>=0 and box['x']+box['width']<=width+1
   pg.screenshot(path=str(OUT/f'{file}-{width}-modal.png'))
   pg.keyboard.press('Escape');assert not pg.locator('#landscapeR13cModal').is_visible()
   assert pg.locator('#landscapeR13cEntry').evaluate('(el)=>document.activeElement===el')
   pg.wait_for_timeout(120)
   after=pg.evaluate("({url:location.href,scroll:scrollY,values:[...document.querySelectorAll('main input,main textarea')].map(x=>x.value),body:(()=>{const c=document.querySelector('main').cloneNode(true);c.querySelectorAll('[style]').forEach(e=>{if(!e.getAttribute('style').trim())e.removeAttribute('style')});return c.innerHTML})()})")
   assert after==before,(file,width,[(k,before[k],after[k]) for k in before if before[k]!=after[k]])
   print('Modal state PASS',file,width,flush=True)
   pg.locator('#landscapeR13cEntry').click()
   with ctx.expect_page() as info: pg.locator('.r13c-blue').click()
   guide=info.value;guide.wait_for_load_state();assert guide.locator('[data-role="'+role+'"][aria-pressed=true]').count()==1
   if width>=650:
    for b in guide.locator('[data-idx]').all():b.click()
   else:
    for i in range(guide.locator('#pick option').count()):guide.locator('#pick').select_option(str(i))
   close_child(guide,pg)
   with ctx.expect_page() as info: pg.locator('.r13c-yellow').click()
   pr=info.value;pr.wait_for_load_state();assert pr.locator('[data-role="'+role+'"][aria-pressed=true]').count()==1
   if width==1440 and file!='system-check.html':
    for mode in ('simple','detail'):
     pr.locator('#'+mode).click();pr.evaluate('window.print=()=>window.printCount=(window.printCount||0)+1');pr.locator('#print').click();assert pr.evaluate('window.printCount')>=1
     pdf=OUT/f'{role}-{mode}.pdf';pr.pdf(path=str(pdf),prefer_css_page_size=True)
     with fitz.open(pdf) as doc:
      assert len(doc)>=1 and (mode!='simple' or len(doc)==1)
      for page in doc:
       assert abs(page.rect.width-595.28)<3 and abs(page.rect.height-841.89)<3
       assert len(page.get_text().strip())>10
      text=''.join(page.get_text() for page in doc).replace(' ','').replace('\n','')
      headings=pr.locator('#paper h3').all_text_contents()
      for heading in headings:
       assert heading.replace(' ','') in text,(role,mode,heading)
   close_child(pr,pg)
   before_scroll=pg.evaluate('scrollY')
   pg.locator('.r13c-green').click()
   assert pg.locator('#landscapeR13cTour').is_visible()
   assert len(ctx.pages)==1
   for i in range(10):
    nxt=pg.locator('[data-t=next]');nxt.wait_for()
    pg.wait_for_function("!document.querySelector('[data-t=next]').disabled")
    assert pg.locator('.landscape-r13c-highlight').count()==1
    pg.wait_for_timeout(180)
    target=pg.locator('.landscape-r13c-highlight').bounding_box();panel=pg.locator('#landscapeR13cTour').bounding_box()
    overlap=max(0,min(target['x']+target['width'],panel['x']+panel['width'])-max(target['x'],panel['x']))*max(0,min(target['y']+target['height'],panel['y']+panel['height'])-max(target['y'],panel['y']))
    assert overlap==0,(file,width,i,target,panel,overlap)
    assert panel['x']>=0 and panel['y']>=0 and panel['x']+panel['width']<=width+1 and panel['y']+panel['height']<=900+1,(file,width,panel)
    assert nxt.is_visible()
    pg.screenshot(path=str(OUT/f'{file}-{width}-step{i+1}.png'))
    if i==0:
     handle=pg.locator('#landscapeR13cDrag').bounding_box()
     hx=handle['x']+handle['width']/2;hy=handle['y']+handle['height']/2
     dy=60 if panel['y']+panel['height']+65<900 else -60
     if width<500:
      cdp=ctx.new_cdp_session(pg)
      cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':hx,'y':hy}]})
      cdp.send('Input.dispatchTouchEvent',{'type':'touchMove','touchPoints':[{'x':hx,'y':hy+dy}]})
      cdp.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]})
      cdp.detach()
     else:
      pg.mouse.move(hx,hy);pg.mouse.down();pg.mouse.move(hx,hy+dy,steps=5);pg.mouse.up()
     moved=pg.locator('#landscapeR13cTour').bounding_box()
     assert abs(moved['y']-panel['y'])>10,(file,width,panel,moved)
     pg.locator('[data-t=retry]').click()
     pg.wait_for_function("!document.querySelector('[data-t=next]').disabled")
    label=nxt.inner_text();nxt.click()
    if label=='完了':break
   assert not pg.locator('#landscapeR13cTour').is_visible()
   assert abs(pg.evaluate('scrollY')-before_scroll)<=1,(file,width,'restore')
   if file=='owner.html':assert pg.locator('main').get_attribute('data-owner-view')=='dashboard'
   assert pg.locator('.landscape-r13c-highlight').count()==0
   if file=='owner.html' and width<700:pg.locator('#ownerMenuToggle').click()
   pg.locator('#landscapeR13cEntry').click();pg.locator('.r13c-green').click();pg.keyboard.press('Escape');assert not pg.locator('#landscapeR13cTour').is_visible()
   assert pg.evaluate("[...document.querySelectorAll('main input,main textarea')].map(x=>x.value)")==before['values']
   if file=='owner.html':
    for href in pg.locator('#landscapeOwnerSidebar nav a[href^="#"]').evaluate_all('(links)=>links.map(a=>a.getAttribute("href"))'):
     if width<700 and not pg.locator('#landscapeOwnerSidebar').is_visible():pg.locator('#ownerMenuToggle').click()
     pg.locator('#landscapeOwnerSidebar nav a[href="'+href+'"]').click()
     assert pg.evaluate('location.hash')==href,(width,href)
     assert pg.locator('#landscapeOwnerSidebar nav a[aria-current=page]').get_attribute('href')==href
     visible=pg.locator('main > [data-owner-panel]:visible').evaluate_all('(els)=>[...new Set(els.map(e=>e.dataset.ownerPanel))]')
     assert visible==[pg.locator('main').get_attribute('data-owner-view')],(href,width,visible)
     rect=pg.locator(href).bounding_box()
     assert rect['y']<900 and rect['y']+rect['height']>0,(width,href,rect)
     if width<700:assert not pg.locator('#landscapeOwnerSidebar').is_visible()
    print('Owner actual menu navigation PASS',width,flush=True)
    # Keep the support entry pinned even when the viewport is short.
    pg.set_viewport_size({'width':width,'height':500})
    if width<700 and not pg.locator('#landscapeOwnerSidebar').is_visible():pg.locator('#ownerMenuToggle').click()
    side=pg.locator('#landscapeOwnerSidebar')
    nav=side.locator('nav')
    entry=side.locator('#landscapeR13cEntry')
    assert nav.evaluate('(el)=>el.scrollHeight>el.clientHeight')
    before=entry.bounding_box()
    nav.evaluate('(el)=>{el.scrollTop=el.scrollHeight}')
    after=entry.bounding_box()
    assert before==after and after['y']>=0 and after['y']+after['height']<=500,(width,before,after)
    assert side.evaluate('(el)=>el.scrollTop')==0
    pg.screenshot(path=str(OUT/f'owner-{width}-short-sidebar.png'))
    entry.click();assert pg.locator('#landscapeR13cModal').is_visible()
    pg.keyboard.press('Escape');assert not pg.locator('#landscapeR13cModal').is_visible()
    print('Owner short viewport pinned support PASS',width,flush=True)
   assert not blocked,blocked
   assert not errors,errors
   results.append({'width':width,'file':file,'result':'PASS','blocked':blocked,'errors':errors})
   (OUT/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
   print('Complete surface PASS',file,width,flush=True)
   ctx.close()
 browser.close()
(OUT/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
print('Aggregate browser QA',len(results),'PASS; mocked published-origin route, no real network; not full QA47')
