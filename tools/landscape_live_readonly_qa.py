"""Read-only live safety checks, preserving all seven original assertions."""
import json
import re
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
BASE='https://dpro-landscape-exterior-core.dpromstk2000.workers.dev/api/landscape/v1'
ORIGIN='https://dpromstk2000-lab.github.io'
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**kw): return None
opener=build_opener(NoRedirect())
def safe(value):
    value=str(value or '')
    return value[:160] if re.fullmatch(r'[A-Za-z0-9 ._:/;=,+()-]{0,160}',value) else '[redacted]'
def get(path,token=None,origin=None):
    h={'Cache-Control':'no-cache','Accept':'application/json'}
    if token: h['Authorization']='Bearer '+token
    if origin: h['Origin']=origin
    try:
        r=opener.open(Request(BASE+path,headers=h,method='GET'),timeout=15)
    except HTTPError as e:
        r=e
    with r:
        raw=r.read(65536)
        try:
            b=json.loads(raw)
            if not isinstance(b,dict): b={}
        except (ValueError,UnicodeError):
            b={}
        info={'path':path,'origin':bool(origin),'status':r.status,
              'headers':{k:safe(r.headers.get(k)) for k in ('server','content-type','cf-ray','cf-mitigated','x-dpro-system','x-dpro-version','access-control-allow-origin') if r.headers.get(k)},
              'json_keys':[safe(k) for k in list(b)[:20]],
              'error':safe(b.get('error')) if isinstance(b.get('error'),str) else None,
              'code':safe(b.get('code')) if isinstance(b.get('code'),(str,int)) else None,
              'cloudflare_error_code':safe(b.get('error_code')),
              'cloudflare_error_name':safe(b.get('error_name')),
              'cloudflare_error_category':safe(b.get('error_category')),
              'title':safe(b.get('title')),
              'owner_action_required':b.get('owner_action_required') if isinstance(b.get('owner_action_required'),bool) else None,
              'message':safe(b.get('message')) if isinstance(b.get('message'),str) and b.get('message') in ('Forbidden','Access denied','Request blocked','Network access denied') else None,
              'cloudflare_access_marker':b'cloudflare access' in raw.lower(),
              'challenge_marker':b'cf-chl' in raw.lower(),
              'proxy_marker':any(x in raw.lower() for x in (b'egress',b'network policy',b'proxy',b'allowlist',b'allow list'))}
        print('HTTP_DIAGNOSTIC',json.dumps(info,ensure_ascii=True),flush=True)
        return r.status,b
s,b=get('/health')
healthy=s==200 and b.get('ok') is True and b.get('system_id')=='dpro_landscape_exterior' and b.get('version')=='1.0.6-r4-photo-candidate' and b.get('environment')=='production'
if not healthy:
    # Diagnostic for the existing Pages browser origin only; never a substitute for health PASS.
    get('/health',origin=ORIGIN)
    raise AssertionError(('LIVE_HEALTH_FAILED',s,b.get('version'),b.get('environment')))
print('PASS live production health and exact version',flush=True)
for path,token,status,error in [('/cases',None,401,'UNAUTHENTICATED'),('/cases','demo-owner',401,'UNAUTHENTICATED'),('/cases','demo-staff',401,'UNAUTHENTICATED'),('/cases','demo-customer',401,'UNAUTHENTICATED'),('/system-check',None,401,'UNAUTHENTICATED'),('/demo/prepare',None,403,'DEMO_DISABLED_IN_PRODUCTION')]:
    s,b=get(path,token)
    assert s==status and b.get('error')==error,(path,s,b.get('error'))
    print('PASS',path,'synthetic demo token' if token else 'anonymous',s,flush=True)
print('TOTAL 7 live read-only checks PASS; no real-auth, data mutation, storage roundtrip or LINE verification',flush=True)
