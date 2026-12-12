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
psql(f"""create function {sc}.qa_fail_audit() returns trigger language plpgsql as 'begin raise exception ''QA_INDUCED'';end;';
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
psql(Path("sql-candidates/landscape_r4_atomic_estimate_completion.sql").read_text())
assert psql(f"select count(*) from pg_proc p join pg_namespace n on n.oid=p.pronamespace where n.nspname='{sc}' and p.proname in ('landscape_estimate_create_r4','landscape_completion_r4') and (has_function_privilege('anon',p.oid,'EXECUTE') or has_function_privilege('authenticated',p.oid,'EXECUTE') or not has_function_privilege('service_role',p.oid,'EXECUTE'));")=="0"
print("PASS estimate/completion RPC grants")
def estimate(actor=O,amount=1000):
    items=json.dumps([{"name":"work","qty":1,"amount_yen":amount}])
    return f"select {sc}.landscape_estimate_create_r4('{T}','{actor}','{cid}','{items}'::jsonb,'test');"
assert result(estimate(actor=S))["error"]=="ROLE_DENIED"
assert result(estimate(amount=-1))["error"]=="ESTIMATE_ITEMS_REQUIRED"
with ThreadPoolExecutor(max_workers=2) as pool:
    futures=[pool.submit(psql,"set role service_role;begin;"+estimate()+"select pg_sleep(0.5);commit;") for _ in range(2)]
    estimates=[json.loads(f.result().splitlines()[0]) for f in futures]
assert sorted(x["estimate"]["version_no"] for x in estimates)==[1,2]
assert psql(f"select count(*) from {sc}.landscape_estimate_items;")=="2"
print("PASS concurrent estimate versions and validation")
psql(f"""create function {sc}.qa_fail_audit() returns trigger language plpgsql as 'begin raise exception ''QA_INDUCED'';end;';
create trigger qa_fail_audit before insert on {sc}.landscape_audit_events for each row execute function {sc}.qa_fail_audit();""")
assert "QA_INDUCED" in psql("set role service_role;"+estimate(),fail=True)
assert psql(f"select count(*) from {sc}.landscape_estimates;select count(*) from {sc}.landscape_estimate_items;")=="2\n2"
psql(f"drop trigger qa_fail_audit on {sc}.landscape_audit_events;drop function {sc}.qa_fail_audit();")
print("PASS estimate header/items rollback")
CU,CU2=uid(30),uid(31)
psql(f"""insert into auth.users values('{CU}'),('{CU2}');
insert into {sc}.landscape_user_access(user_id,tenant_id,dpro_role,customer_id) values('{CU}','{T}','customer','{C}'),('{CU2}','{U}','customer','{D}');
update {sc}.landscape_cases set status='in_progress' where id='{cid}';""")
def complete(actor,action):
    return f"select {sc}.landscape_completion_r4('{T}','{actor}','{cid}','{action}','fixture');"
assert result(complete(S2,"submit"))["error"]=="ROLE_DENIED"
assert result(complete(CU,"submit"))["error"]=="ROLE_DENIED"
assert result(complete(O,"submit"))["error"]=="REQUIRED_PHOTOS_MISSING"
point=psql(f"select id from {sc}.landscape_photo_points where case_id='{cid}';")
psql(f"""insert into {sc}.landscape_photos(tenant_id,case_id,photo_point_id,phase,storage_path,shared_with_customer) values('{T}','{cid}','{point}','before','fixture-before',true),('{T}','{cid}','{point}','after','fixture-after',true);""")
assert result(complete(S,"submit"))["case"]["status"]=="completion_review"
assert result(complete(O,"submit"))["error"]=="COMPLETION_STATE_INVALID"
assert result(complete(CU2,"approved"))["error"]=="ROLE_DENIED"
assert result(complete(CU,"returned"))["case"]["status"]=="in_progress"
assert result(complete(S,"submit"))["approval"]["response_note"] is None
print("PASS completion scope, required photo metadata and return/resubmit")
psql(f"""create function {sc}.qa_fail_audit() returns trigger language plpgsql as 'begin raise exception ''QA_INDUCED'';end;';
create trigger qa_fail_audit before insert on {sc}.landscape_audit_events for each row execute function {sc}.qa_fail_audit();""")
assert "QA_INDUCED" in psql("set role service_role;"+complete(CU,"approved"),fail=True)
assert psql(f"select status from {sc}.landscape_cases where id='{cid}';select status from {sc}.landscape_completion_approvals where case_id='{cid}';")=="completion_review\npending"
psql(f"drop trigger qa_fail_audit on {sc}.landscape_audit_events;drop function {sc}.qa_fail_audit();")
print("PASS completion atomic rollback")
with ThreadPoolExecutor(max_workers=2) as pool:
    futures=[pool.submit(psql,"set role service_role;begin;"+complete(CU,"approved")+"select pg_sleep(0.5);commit;") for _ in range(2)]
    approvals=[json.loads(f.result().splitlines()[0]) for f in futures]
assert sum(x["ok"] for x in approvals)==1,approvals
assert [x["error"] for x in approvals if not x["ok"]]==["COMPLETION_STATE_INVALID"]
assert psql(f"select status from {sc}.landscape_cases where id='{cid}';")=="completed"
print("PASS concurrent approval exactly once")
print("Subtotal 13 PostgreSQL transaction check groups PASS")

psql(Path("sql-candidates/landscape_r4_owner_management.sql").read_text())
def manage(action,data,actor=O,case_id=None,target=None):
    def uuidarg(v):return "'"+v+"'" if v else "null"
    payload=json.dumps(data,ensure_ascii=False).replace("'","''")
    return f"select {sc}.landscape_owner_write_r4('{T}','{actor}','{action}',{uuidarg(case_id)},{uuidarg(target)},'{payload}'::jsonb);"
assert psql(f"select count(*) from pg_class c join pg_namespace n on n.oid=c.relnamespace where n.nspname='{sc}' and c.relname in ('landscape_maintenance','landscape_costs') and c.relrowsecurity and not has_table_privilege('anon',c.oid,'SELECT') and not has_table_privilege('authenticated',c.oid,'SELECT');")=="2"
assert psql(f"select has_function_privilege('anon','{sc}.landscape_owner_write_r4(uuid,uuid,text,uuid,uuid,jsonb)','EXECUTE');")=="f"
assert result(manage("company",{"name":"denied"},actor=S))["error"]=="ROLE_DENIED"
assert result(manage("company",{"name":"denied"},actor=O2))["error"]=="ROLE_DENIED"
print("PASS management RPC privileges and RLS")
assert result(manage("company",{"name":"new company","phone":"00000000000","hours":"9-17"}))["company"]["name"]=="new company"
assert result(manage("customer",{"name":"new customer","phone":"00000000000","address":"fixture"}))["customer"]["address"]=="fixture"
assert result(manage("customer",{"name":"bad","phone":"x","address":"fixture"}))["error"]=="CUSTOMER_VALIDATION"
print("PASS company and customer persistence")
assert result(manage("staff_edit",{"name":"test","job":"work","active":False},target=S))["error"]=="STAFF_HAS_SCHEDULE"
assert result(manage("staff_edit",{"name":"test","job":"work","active":True},target=S2))["error"]=="STAFF_NOT_FOUND"
assert result(manage("staff_edit",{"name":"test","job":"work","active":True},target=O))["error"]=="STAFF_NOT_FOUND"
assert result(manage("staff_edit",{"name":"test","job":"work","active":True},target=S))["staff"]["name"]=="test"
print("PASS existing staff-only edits and scheduled staff guard")
today=psql("select (clock_timestamp() at time zone 'Asia/Tokyo')::date;")
data={"category":"pruning","interval_months":3,"next_date":today,"note":"fixture"}
m=result(manage("maintenance",data,case_id=cid))["maintenance"]
assert result(manage("maintenance",{**data,"next_date":"2000-01-01"},case_id=cid))["error"]=="MAINTENANCE_VALIDATION"
assert result(manage("maintenance",{**data,"next_date":"2026-02-30"},case_id=cid))["error"]=="MAINTENANCE_VALIDATION"
assert result(manage("maintenance_complete",{"expected_date":today},case_id=cid,target=m["id"]))["maintenance"]["next_date"]>today
assert result(manage("maintenance_complete",{"expected_date":today},case_id=cid,target=m["id"]))["error"]=="MAINTENANCE_STALE"
assert result(manage("maintenance_stop",{},case_id=cid,target=m["id"]))["maintenance"]["status"]=="stopped"
print("PASS recurring maintenance due date, stale replay and stop")
cost={"category":"material","date":today,"amount_yen":3000,"note":"fixture"}
assert result(manage("cost",cost,case_id=cid))["cost"]["amount_yen"]==3000
assert result(manage("cost",{**cost,"amount_yen":-1},case_id=cid))["error"]=="COST_VALIDATION"
assert result(manage("cost",cost,case_id=uid(99)))["error"]=="CASE_NOT_FOUND"
assert result(manage("cost",cost,case_id=cid,actor=CU))["error"]=="ROLE_DENIED"
print("PASS cost validation and role/case isolation")
psql(f"""create function {sc}.qa_fail_audit() returns trigger language plpgsql as 'begin raise exception ''QA_INDUCED'';end;';
create trigger qa_fail_audit before insert on {sc}.landscape_audit_events for each row execute function {sc}.qa_fail_audit();""")
assert "QA_INDUCED" in psql("set role service_role;"+manage("cost",cost,case_id=cid),fail=True)
assert psql(f"select count(*) from {sc}.landscape_costs;")=="1"
psql(f"drop trigger qa_fail_audit on {sc}.landscape_audit_events;drop function {sc}.qa_fail_audit();")
print("PASS owner management atomic audit rollback")
print("Subtotal 19 PostgreSQL transaction check groups PASS")

psql(Path("sql-candidates/landscape_r4_estimate_workflow.sql").read_text())
assert psql(f"select count(*) from pg_proc p join pg_namespace n on n.oid=p.pronamespace where n.nspname='{sc}' and p.proname in ('landscape_estimate_action_r4','landscape_transition_r4') and (has_function_privilege('anon',p.oid,'EXECUTE') or has_function_privilege('authenticated',p.oid,'EXECUTE') or not has_function_privilege('service_role',p.oid,'EXECUTE'));")=="0"
cid=result(case())["case"]["id"]
def transit(a,b,actor=O):
    return f"select {sc}.landscape_transition_r4('{T}','{actor}','{cid}','{a}','{b}','fixture');"
def state():
    return psql(f"select status from {sc}.landscape_cases where id='{cid}';")
assert result(transit("inquiry","survey_planned"))["error"]=="SURVEY_SCHEDULE_REQUIRED"
# Record survey appointment and survey through local fixtures.
psql(f"insert into {sc}.landscape_schedule_events(tenant_id,case_id,type,start_at,end_at,status) values('{T}','{cid}','survey','{day}T07:00:00+09:00','{day}T08:00:00+09:00','confirmed');")
assert result(transit("inquiry","survey_planned"))["ok"]
assert result(transit("survey_planned","surveyed"))["error"]=="SURVEY_REQUIRED"
psql(f"insert into {sc}.landscape_surveys(tenant_id,case_id,summary) values('{T}','{cid}','fixture');")
assert result(transit("survey_planned","surveyed"))["ok"]
assert result(transit("surveyed","estimate_draft"))["error"]=="ESTIMATE_DRAFT_REQUIRED"
e1=result(estimate())["estimate"]["id"]
e2=result(estimate())["estimate"]["id"]
assert result(transit("surveyed","estimate_draft"))["ok"]
assert result(transit("estimate_draft","estimate_sent"))["error"]=="ESTIMATE_WORKFLOW_REQUIRED"
print("PASS workflow prerequisites and service role grants")
def estact(actor,e,action):
    return f"select {sc}.landscape_estimate_action_r4('{T}','{actor}','{cid}','{e}','{action}','fixture');"
assert result(estact(S,e2,"send"))["error"]=="ROLE_DENIED"
assert result(estact(O,e1,"send"))["error"]=="ESTIMATE_NOT_SENDABLE"
assert result(estact(O,e2,"send"))["case"]["status"]=="estimate_sent"
assert psql(f"select status from {sc}.landscape_estimates where id='{e1}';")=="superseded"
assert result(estact(O,e2,"send"))["error"]=="ESTIMATE_NOT_SENDABLE"
assert result(transit("estimate_sent","contracted"))["error"]=="ESTIMATE_ACCEPTANCE_REQUIRED"
assert result(estact(CU2,e2,"accepted"))["error"]=="ROLE_DENIED"
assert result(estact(CU,e2,"returned"))["case"]["status"]=="estimate_draft"
assert result(estact(CU,e2,"accepted"))["error"]=="ESTIMATE_NOT_RESPONDABLE"
print("PASS estimate publish, isolation, return and unauthorized contract denial")
e3=result(estimate())["estimate"]["id"]
assert result(estact(O,e3,"send"))["ok"]
psql(f"""create function {sc}.qa_fail_audit() returns trigger language plpgsql as 'begin raise exception ''QA_INDUCED'';end;';
create trigger qa_fail_audit before insert on {sc}.landscape_audit_events for each row execute function {sc}.qa_fail_audit();""")
assert "QA_INDUCED" in psql("set role service_role;"+estact(CU,e3,"accepted"),fail=True)
assert psql(f"select status from {sc}.landscape_estimates where id='{e3}';")=="sent"
assert state()=="estimate_sent"
psql(f"drop trigger qa_fail_audit on {sc}.landscape_audit_events;drop function {sc}.qa_fail_audit();")
with ThreadPoolExecutor(max_workers=2) as pool:
    futures=[pool.submit(psql,"set role service_role;begin;"+estact(CU,e3,"accepted")+"select pg_sleep(0.5);commit;") for _ in range(2)]
    answers=[json.loads(f.result().splitlines()[0]) for f in futures]
assert sum(x["ok"] for x in answers)==1,answers
assert [x["error"] for x in answers if not x["ok"]]==["ESTIMATE_NOT_RESPONDABLE"]
assert result(transit("estimate_sent","contracted"))["ok"]
assert result(transit("contracted","scheduled"))["error"]=="WORK_SCHEDULE_REQUIRED"
assert result(schedule(start="11:00",end="12:00",case_id=cid))["ok"]
assert result(transit("contracted","scheduled"))["ok"]
assert result(transit("scheduled","in_progress"))["ok"]
print("PASS estimate rollback, concurrent response and approved workflow")
print("TOTAL 22 PostgreSQL transaction check groups PASS")
