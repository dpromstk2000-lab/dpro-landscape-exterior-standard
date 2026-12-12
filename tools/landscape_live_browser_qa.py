"""Normal Chromium client, GET only. No stealth, challenge solving, or real credentials."""
import json
from playwright.sync_api import sync_playwright
BASE='https://dpro-landscape-exterior-core.dpromstk2000.workers.dev/api/landscape/v1'
checks=[('/health',None,200,None),('/cases',None,401,'UNAUTHENTICATED'),('/cases','demo-owner',401,'UNAUTHENTICATED'),('/cases','demo-staff',401,'UNAUTHENTICATED'),('/cases','demo-customer',401,'UNAUTHENTICATED'),('/system-check',None,401,'UNAUTHENTICATED'),('/demo/prepare',None,403,'DEMO_DISABLED_IN_PRODUCTION')]
with sync_playwright() as p:
    browser=p.chromium.launch()
    for path,token,status,error in checks:
        headers={'Cache-Control':'no-cache','Accept':'application/json'}
        if token: headers['Authorization']='Bearer '+token
        context=browser.new_context(extra_http_headers=headers,service_workers='block')
        target=BASE+path
        context.route('**/*',lambda route:route.continue_() if route.request.method=='GET' and route.request.url==target else route.abort())
        page=context.new_page()
        r=page.goto(target,wait_until='domcontentloaded',timeout=20000)
        assert r is not None and r.url==target
        try:
            b=r.json()
            if not isinstance(b,dict): b={}
        except Exception:
            b={}
        print('LIVE_BROWSER',path,'demo-token' if token else 'anonymous',r.status,'error_code',b.get('error_code'),'error_name',b.get('error_name'),flush=True)
        assert r.status==status,(path,r.status,b.get('error_code'),b.get('error_name'))
        assert r.headers.get('x-dpro-system')=='dpro_landscape_exterior' and r.headers.get('x-dpro-version')=='1.0.6-r4-photo-candidate',(path,'worker identity missing')
        if path=='/health':
            assert b.get('ok') is True and b.get('system_id')=='dpro_landscape_exterior' and b.get('version')=='1.0.6-r4-photo-candidate' and b.get('environment')=='production'
        else:
            assert b.get('error')==error,(path,b.get('error'))
        print('PASS live browser',path,flush=True)
        context.close()
    browser.close()
print('TOTAL 7 live browser checks PASS; Python client remains separately documented; no real auth or writes',flush=True)
