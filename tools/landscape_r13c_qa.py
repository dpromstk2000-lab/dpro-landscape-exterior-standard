from pathlib import Path
from playwright.sync_api import sync_playwright
import mimetypes, json, fitz
ROOT=Path('site').resolve()
OUT=Path('landscape-r13c-evidence');OUT.mkdir(exist_ok=True)
BASE='https://dpromstk2000-lab.github.io/dpro-landscape-exterior-standard/'
results=[]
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
   pg.goto(BASE+file);pg.locator('#landscapeR13cEntry').wait_for()
   assert pg.locator('#landscapeR13cEntry:visible').count()==1
   assert pg.locator('.topbar a[href="tutorial.html"]:visible,.topbar a[href="guide-center.html"]:visible').count()==0
   pg.locator('#landscapeR13cEntry').click()
   assert pg.locator('#landscapeR13cModal').is_visible()
   assert pg.locator('.r13c-cards>*').count()==3
   box=pg.locator('#landscapeR13cModal').bounding_box()
   assert box['x']>=0 and box['x']+box['width']<=width+1
   pg.screenshot(path=str(OUT/f'{file}-{width}-modal.png'))
   pg.keyboard.press('Escape');assert not pg.locator('#landscapeR13cModal').is_visible()
   pg.locator('#landscapeR13cEntry').click()
   with ctx.expect_page() as info: pg.locator('.r13c-blue').click()
   guide=info.value;guide.wait_for_load_state();assert guide.locator('[data-role="'+role+'"][aria-pressed=true]').count()==1
   if width>=650:
    for b in guide.locator('[data-idx]').all():b.click()
   else:
    for i in range(guide.locator('#pick option').count()):guide.locator('#pick').select_option(str(i))
   guide.close()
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
   pr.close()
   pg.locator('.r13c-green').click()
   assert pg.locator('#landscapeR13cTour').is_visible()
   assert len(ctx.pages)==1
   for i in range(10):
    nxt=pg.locator('[data-t=next]');nxt.wait_for()
    pg.wait_for_function("!document.querySelector('[data-t=next]').disabled")
    assert pg.locator('.landscape-r13c-highlight').count()==1
    label=nxt.inner_text();nxt.click()
    if label=='完了':break
   assert not pg.locator('#landscapeR13cTour').is_visible()
   assert not blocked,blocked
   assert not errors,errors
   results.append({'width':width,'file':file,'result':'PASS','blocked':blocked,'errors':errors})
   ctx.close()
 browser.close()
(OUT/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
print('Aggregate browser QA',len(results),'PASS; mocked published-origin route, no real network; not full QA47')
