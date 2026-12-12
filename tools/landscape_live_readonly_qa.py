"""Public production read-only checks. No credentials, POST, database writes or LINE calls."""
import json
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
BASE='https://dpro-landscape-exterior-core.dpromstk2000.workers.dev/api/landscape/v1'
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**kw): return None
opener=build_opener(NoRedirect())
def get(path,token=None):
    h={'Cache-Control':'no-cache','Accept':'application/json'}
    if token: h['Authorization']='Bearer '+token
    try:
        r=opener.open(Request(BASE+path,headers=h,method='GET'),timeout=15)
    except HTTPError as e:
        r=e
    with r:
        return r.status,json.loads(r.read(65536))
s,b=get('/health')
assert s==200 and b.get('ok') is True and b.get('system_id')=='dpro_landscape_exterior' and b.get('version')=='1.0.6-r4-photo-candidate' and b.get('environment')=='production', (s,b.get('version'),b.get('environment'))
print('PASS live production health and exact version',flush=True)
for path,token,status,error in [('/cases',None,401,'UNAUTHENTICATED'),('/cases','demo-owner',401,'UNAUTHENTICATED'),('/cases','demo-staff',401,'UNAUTHENTICATED'),('/cases','demo-customer',401,'UNAUTHENTICATED'),('/system-check',None,401,'UNAUTHENTICATED'),('/demo/prepare',None,403,'DEMO_DISABLED_IN_PRODUCTION')]:
    s,b=get(path,token)
    assert s==status and b.get('error')==error,(path,s,b.get('error'))
    print('PASS',path,'synthetic demo token' if token else 'anonymous',s,flush=True)
print('TOTAL 7 live read-only checks PASS; no real-auth, data mutation, storage roundtrip or LINE verification',flush=True)
