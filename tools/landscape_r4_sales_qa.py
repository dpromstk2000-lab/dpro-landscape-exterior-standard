import functools,threading,http.server,json
from pathlib import Path
from PIL import Image
import fitz,zxingcpp
from playwright.sync_api import sync_playwright
site=Path('site');qa=Path('landscape-r4-sales-evidence');qa.mkdir(exist_ok=True)
pdf=site/'DPRO_LANDSCAPE_EXTERIOR_A4_FLYER_MASTER_V2.1_20261127.pdf'
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(http.server.SimpleHTTPRequestHandler,directory=str(site)))
threading.Thread(target=server.serve_forever,daemon=True).start()
expected={'https://lin.ee/YxJGXV6D','https://dpro-shop.com/','https://dpromstk2000-lab.github.io/dpro-landscape-exterior-standard/demo-guide.html'}
def decode(path):return {x.text for x in zxingcpp.read_barcodes(Image.open(path))}
with sync_playwright() as pw:
 b=pw.chromium.launch(args=['--no-sandbox']);p=b.new_page(viewport={'width':1440,'height':1400},device_scale_factor=2)
 p.route('**/*',lambda r:r.continue_() if r.request.url.startswith('http://127.0.0.1:') else r.abort())
 p.goto(f'http://127.0.0.1:{server.server_port}/a4-flyer.html');p.evaluate('document.fonts.ready');p.wait_for_load_state('networkidle')
 assert p.locator('.action-card.site').get_attribute('href')=='https://dpro-shop.com/'
 assert p.locator('.site-url').inner_text()=='https://dpro-shop.com/'
 def layout():
  result=p.evaluate("() => {const rect=e=>e.getBoundingClientRect(),u=document.querySelector('.site-url'),a=document.querySelector('.action-card.site'),q=a.querySelector('img'),t=a.querySelector('.action-copy'),l=a.querySelector('.site-url-label'),r=rect(u),c=rect(a),qr=rect(q);return {url_fits:u.scrollWidth<=u.clientWidth+1,url_inside:r.left>=c.left&&r.right<=qr.left+1&&r.bottom<=c.bottom+1,label_inside:rect(l).bottom<=r.top+1,copy_inside:rect(t).bottom<=c.bottom+1,footer_clear:rect(document.querySelector('.action-grid')).bottom<=rect(document.querySelector('.foot')).top+1,qr_inside:qr.right<=c.right+1&&qr.bottom<=c.bottom+1,all_images:[...document.querySelectorAll('img')].every(i=>i.complete&&i.naturalWidth>0)}}")
  assert all(result.values()),result
  return result
 assert p.locator('.features .f').count()==6
 assert p.evaluate("() => [...document.querySelectorAll('.f')].every(e=>e.scrollHeight<=e.clientHeight+1&&e.scrollWidth<=e.clientWidth+1)")
 screen=layout();p.locator('.sheet').screenshot(path=str(qa/'screen.png'));assert expected<=decode(qa/'screen.png')
 p.emulate_media(media='print');printed=layout();p.pdf(path=str(pdf),prefer_css_page_size=True,print_background=True)
 p.emulate_media(media='screen');p.set_viewport_size({'width':390,'height':844});p.wait_for_timeout(150);mobile=layout();assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+2');p.goto(f'http://127.0.0.1:{server.server_port}/lp.html',wait_until='domcontentloaded')
 p.evaluate('document.fonts.ready')
 for width in (1440,768,390,320):
  p.set_viewport_size({'width':width,'height':900})
  assert p.locator('#r4-functions .card').count()==6
  assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+2'),('LP horizontal overflow',width)
  assert p.locator('#p8').inner_text().find('5,500円')>=0
  p.screenshot(path=str(qa/f'lp-{width}.png'),full_page=True)
 b.close()
with fitz.open(pdf) as d:
 assert len(d)==1 and abs(d[0].rect.width-595.28)<3 and abs(d[0].rect.height-841.89)<3
 d[0].get_pixmap(matrix=fitz.Matrix(3,3),alpha=False).save(qa/'print.png')
 assert all(k in d[0].get_text() for k in ['https://dpro-shop.com/','定期維持管理','案件別原価','施工カレンダー','5,500円'])
assert expected<=decode(qa/'print.png')
server.shutdown()
result={'screen_layout':screen,'print_layout':printed,'mobile_layout':mobile,'screen_qr':sorted(decode(qa/'screen.png')),'print_qr':sorted(decode(qa/'print.png')),'a4_pages':1,'business_mutations':0}
(qa/'RESULT.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False))