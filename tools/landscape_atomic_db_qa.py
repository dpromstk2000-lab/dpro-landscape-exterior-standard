"""Disposable PostgreSQL service only. No Supabase credentials or network access outside local DB."""
import json, os, subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime, timedelta, timezone
assert os.environ.get("PGHOST") == "127.0.0.1" and os.environ.get("PGDATABASE") == "landscape_qa"
def psql(s, fail=False):
    r=subprocess.run(["psql","-X","-qAt","-v","ON_ERROR_STOP=1"],input=s,text=True,capture_output=True,timeout=30)
    if fail:
        assert r.returncode != 0, r.stdout
        return r.stderr
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()
psql("""create role anon;create role authenticated;create role service_role bypassrls;
create schema auth;create table auth.users(id uuid primary key);
create schema storage;create table storage.buckets(id text primary key,name text,public boolean,file_size_limit bigint,allowed_mime_types text[]);
create schema extensions;""")
psql(Path("schema.sql").read_text())
psql(Path("sql-candidates/landscape_r4_atomic_case_schedule.sql").read_text())
def uid(n): return f"00000000-0000-4000-8000-{n:012d}"
T,U,O,S,C,D,I,O2,S2=[uid(n) for n in range(1,10)]
sc="dpro_landscape_exterior"
psql(f"""insert into auth.users values('{O}'),('{S}'),('{O2}'),('{S2}');
insert into {sc}.landscape_tenants(id,name) values('{T}','A'),('{U}','B');
insert into {sc}.landscape_user_access(user_id,tenant_id,dpro_role) values('{O}','{T}','owner'),('{S}','{T}','staff'),('{O2}','{U}','owner'),('{S2}','{U}','staff');
insert into {sc}.landscape_customers(id,tenant_id,name) values('{C}','{T}','A'),('{D}','{U}','B');
insert into {sc}.landscape_inquiries(id,tenant_id,message) values('{I}','{T}','test');""")
def case(inquiry="null",customer=C,actor=O,tenant=T):
    return f"select {sc}.landscape_case_create_r4('{tenant}','{actor}','{customer}',null,'test site','test case','work','','',{inquiry});"
def result(sql):
    return json.loads(psql("set role service_role;"+sql))
assert psql(f"select count(*) from pg_proc p join pg_namespace n on n.oid=p.pronamespace where n.nspname='{sc}' and p.proname in ('landscape_case_create_r4','landscape_schedule_create_r4') and (has_function_privilege('anon',p.oid,'EXECUTE') or has_function_privilege('authenticated',p.oid,'EXECUTE') or not has_function_privilege('service_role',p.oid,'EXECUTE'));")=="0"
print("PASS RPC grants")
assert "permission denied" in psql("set role anon;"+case(),fail=True)
assert result(case(customer=D))["error"]=="CUSTOMER_SITE_MISMATCH"
assert result(case(actor=O2))["error"]=="ROLE_DENIED"
print("PASS tenant and role checks")
r=result(case(inquiry=f"'{I}'"))
assert r["ok"],r
cid=r["case"]["id"]
assert psql(f"select count(*) from {sc}.landscape_photo_points where case_id='{cid}' and required_before and required_after;")=="1"
assert psql(f"select case_id from {sc}.landscape_inquiries where id='{I}';")==cid
assert result(case(inquiry=f"'{I}'"))["error"]=="INQUIRY_NOT_AVAILABLE"
assert psql(f"select count(*) from {sc}.landscape_cases;")=="1"
print("PASS case, photo point, inquiry conversion and duplicate guard")
# Induced audit failure must roll back all inserts, including new site.
psql(f"""create function {sc}.qa_fail_audit() returns trigger language plpgsql as $$begin raise exception 'QA_INDUCED';end;$$;
create trigger qa_fail_audit before insert on {sc}.landscape_audit_events for each row execute function {sc}.qa_fail_audit();""")
assert "QA_INDUCED" in psql("set role service_role;"+case(),fail=True)
assert psql(f"select count(*) from {sc}.landscape_cases;select count(*) from {sc}.landscape_sites;select count(*) from {sc}.landscape_photo_points;")=="1\n1\n1"
psql(f"drop trigger qa_fail_audit on {sc}.landscape_audit_events;drop function {sc}.qa_fail_audit();")
print("PASS atomic case rollback")
day=(datetime.now(timezone.utc)+timedelta(days=7)).date().isoformat()
def schedule(staff=S,start="09:00",end="10:00",actor=O,case_id=cid):
    return f"select {sc}.landscape_schedule_create_r4('{T}','{actor}','{case_id}','work','{day}T{start}:00+09:00','{day}T{end}:00+09:00',array['{staff}'::uuid]);"
assert result(schedule(start="09:15"))["error"]=="SCHEDULE_TIME_INVALID"
assert result(schedule(staff=S2))["error"]=="STAFF_INVALID"
assert result(schedule(actor=O2))["error"]=="ROLE_DENIED"
print("PASS schedule validation")
with ThreadPoolExecutor(max_workers=2) as pool:
    futures=[pool.submit(psql,"set role service_role;begin;"+schedule()+"select pg_sleep(0.5);commit;") for _ in range(2)]
    results=[json.loads(f.result().splitlines()[0]) for f in futures]
assert sum(x["ok"] for x in results)==1,results
assert [x["error"] for x in results if not x["ok"]]==["SCHEDULE_CONFLICT"],results
assert psql(f"select count(*) from {sc}.landscape_schedule_events;")=="1"
assert json.loads(psql(f"select assigned_staff_ids from {sc}.landscape_cases where id='{cid}';"))==[S]
print("PASS concurrent overlap: exactly one commit and one conflict")
assert result(schedule(start="10:00",end="11:00"))["ok"]
assert psql(f"select count(*) from {sc}.landscape_audit_events where action='schedule_create';")=="2"
print("PASS adjacent appointment and atomic audit")
print("TOTAL 7 PostgreSQL transaction check groups PASS")
