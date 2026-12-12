-- DRAFT / NOT APPLIED. Existing LANDSCAPE schema only.
begin;
alter table dpro_landscape_exterior.landscape_tenants add column if not exists phone text, add column if not exists address text, add column if not exists hours text;
alter table dpro_landscape_exterior.landscape_customers add column if not exists address text;
alter table dpro_landscape_exterior.landscape_user_access add column if not exists display_name text, add column if not exists job text;
create unique index if not exists landscape_cases_tenant_id_unique on dpro_landscape_exterior.landscape_cases(tenant_id,id);
create table dpro_landscape_exterior.landscape_maintenance (
 id uuid primary key default gen_random_uuid(),tenant_id uuid not null,case_id uuid not null,
 category text not null check(category in ('pruning','weeding','inspection','maintenance')),
 interval_months integer not null check(interval_months in (1,2,3,6,12)),next_date date not null,
 note text not null check(length(note) between 1 and 500),
 status text not null default 'active' check(status in ('active','stopped')),
 history jsonb not null default '[]'::jsonb check(jsonb_typeof(history)='array'),
 created_at timestamptz not null default now(),
 foreign key(tenant_id,case_id) references dpro_landscape_exterior.landscape_cases(tenant_id,id)
);
create table dpro_landscape_exterior.landscape_costs (
 id uuid primary key default gen_random_uuid(),tenant_id uuid not null,case_id uuid not null,
 category text not null check(category in ('material','labor','subcontract','disposal','other')),
 date date not null,amount_yen bigint not null check(amount_yen between 1 and 100000000),
 note text not null check(length(note) between 1 and 500),created_at timestamptz not null default now(),
 foreign key(tenant_id,case_id) references dpro_landscape_exterior.landscape_cases(tenant_id,id)
);
create index on dpro_landscape_exterior.landscape_maintenance(tenant_id,case_id,next_date);
create index on dpro_landscape_exterior.landscape_costs(tenant_id,case_id,date);
alter table dpro_landscape_exterior.landscape_maintenance enable row level security;
alter table dpro_landscape_exterior.landscape_costs enable row level security;
revoke all on dpro_landscape_exterior.landscape_maintenance,dpro_landscape_exterior.landscape_costs from public,anon,authenticated;
grant select,insert,update on dpro_landscape_exterior.landscape_maintenance to service_role;
grant select,insert on dpro_landscape_exterior.landscape_costs to service_role;
create or replace function dpro_landscape_exterior.landscape_owner_write_r4(p_tenant uuid,p_actor uuid,p_action text,p_case uuid,p_target uuid,p_data jsonb)
returns jsonb language plpgsql volatile security invoker set search_path='' as $r4$
declare
 v_today date:=(clock_timestamp() at time zone 'Asia/Tokyo')::date;
 v_date date;v_expected date;v_interval integer;v_amount numeric;
 v_name text;v_phone text;v_address text;v_note text;v_category text;v_active boolean;
 v_result jsonb;v_key text;v_id uuid;
 v_maintenance dpro_landscape_exterior.landscape_maintenance%rowtype;
begin
 if p_tenant is null or p_actor is null or p_action is null or jsonb_typeof(p_data) is distinct from 'object' then return jsonb_build_object('ok',false,'error','VALIDATION_ERROR');end if;
 perform pg_advisory_xact_lock(hashtextextended('dpro_landscape_exterior:'||p_tenant::text,0));
 perform 1 from dpro_landscape_exterior.landscape_tenants where id=p_tenant and status='active' for share;
 if not found then return jsonb_build_object('ok',false,'error','TENANT_DENIED');end if;
 perform 1 from dpro_landscape_exterior.landscape_user_access where user_id=p_actor and tenant_id=p_tenant and dpro_role='owner' and active for share;
 if not found then return jsonb_build_object('ok',false,'error','ROLE_DENIED');end if;
 v_name:=btrim(coalesce(p_data->>'name',''));v_phone:=replace(btrim(coalesce(p_data->>'phone','')),'-','');v_address:=btrim(coalesce(p_data->>'address',''));v_note:=btrim(coalesce(p_data->>'note',''));v_category:=p_data->>'category';
 if p_action='company' then
  if length(v_name) not between 1 and 100 or length(v_address)>200 or length(coalesce(p_data->>'hours',''))>100 or (v_phone<>'' and v_phone!~'^[0-9]{10,11}$') then return jsonb_build_object('ok',false,'error','COMPANY_VALIDATION');end if;
  update dpro_landscape_exterior.landscape_tenants t set name=v_name,phone=v_phone,address=v_address,hours=coalesce(p_data->>'hours',''),updated_at=now() where id=p_tenant returning to_jsonb(t) into v_result;
  v_key:='company';v_id:=p_tenant;
 elsif p_action='customer' then
  if length(v_name) not between 1 and 100 or length(v_address) not between 1 and 200 or v_phone!~'^[0-9]{10,11}$' then return jsonb_build_object('ok',false,'error','CUSTOMER_VALIDATION');end if;
  insert into dpro_landscape_exterior.landscape_customers as c(tenant_id,name,phone_normalized,address) values(p_tenant,v_name,v_phone,v_address) returning c.id,jsonb_build_object('id',c.id,'name',c.name,'phone',c.phone_normalized,'address',c.address) into v_id,v_result;
  v_key:='customer';
 elsif p_action='staff_edit' then
  if length(v_name) not between 1 and 80 or length(btrim(coalesce(p_data->>'job',''))) not between 1 and 80 or jsonb_typeof(p_data->'active') is distinct from 'boolean' then return jsonb_build_object('ok',false,'error','STAFF_VALIDATION');end if;
  v_active:=(p_data->>'active')::boolean;
  perform 1 from dpro_landscape_exterior.landscape_user_access where user_id=p_target and tenant_id=p_tenant and dpro_role='staff' for update;
  if not found then return jsonb_build_object('ok',false,'error','STAFF_NOT_FOUND');end if;
  if not v_active and exists(select 1 from dpro_landscape_exterior.landscape_schedule_events where tenant_id=p_tenant and status in ('tentative','confirmed','reschedule_requested') and end_at>clock_timestamp() and staff_ids ? p_target::text) then return jsonb_build_object('ok',false,'error','STAFF_HAS_SCHEDULE');end if;
  -- Existing provisioned membership only. Cannot create auth user, assign role or move tenant.
  update dpro_landscape_exterior.landscape_user_access set display_name=v_name,job=btrim(p_data->>'job'),active=v_active,updated_at=now() where user_id=p_target and tenant_id=p_tenant and dpro_role='staff';
  v_id:=p_target;v_key:='staff';v_result:=jsonb_build_object('id',v_id,'name',v_name,'job',p_data->>'job','active',v_active);
 elsif p_action in ('maintenance','maintenance_complete','maintenance_stop','cost') then
  perform 1 from dpro_landscape_exterior.landscape_cases where id=p_case and tenant_id=p_tenant and deleted_at is null for update;
  if not found then return jsonb_build_object('ok',false,'error','CASE_NOT_FOUND');end if;
  if p_action='maintenance' then
   if coalesce(v_category,'') not in ('pruning','weeding','inspection','maintenance') or length(v_note) not between 1 and 500 or coalesce(p_data->>'interval_months','') not in ('1','2','3','6','12') or coalesce(p_data->>'next_date','')!~'^[0-9]{4}-[0-9]{2}-[0-9]{2}$' then return jsonb_build_object('ok',false,'error','MAINTENANCE_VALIDATION');end if;
   begin v_date:=(p_data->>'next_date')::date;exception when datetime_field_overflow or invalid_datetime_format then return jsonb_build_object('ok',false,'error','MAINTENANCE_VALIDATION');end;
   if v_date<v_today then return jsonb_build_object('ok',false,'error','MAINTENANCE_VALIDATION');end if;
   v_interval:=(p_data->>'interval_months')::integer;
   insert into dpro_landscape_exterior.landscape_maintenance as m(tenant_id,case_id,category,interval_months,next_date,note) values(p_tenant,p_case,v_category,v_interval,v_date,v_note) returning m.id,to_jsonb(m) into v_id,v_result;
   v_key:='maintenance';
  elsif p_action in ('maintenance_complete','maintenance_stop') then
   select * into v_maintenance from dpro_landscape_exterior.landscape_maintenance where id=p_target and tenant_id=p_tenant and case_id=p_case and status='active' for update;
   if not found then return jsonb_build_object('ok',false,'error','MAINTENANCE_NOT_ACTIVE');end if;
   if p_action='maintenance_complete' then
    if coalesce(p_data->>'expected_date','')<>to_char(v_maintenance.next_date,'YYYY-MM-DD') then return jsonb_build_object('ok',false,'error','MAINTENANCE_STALE');end if;
    if v_maintenance.next_date>v_today then return jsonb_build_object('ok',false,'error','MAINTENANCE_NOT_DUE');end if;
    update dpro_landscape_exterior.landscape_maintenance m set next_date=(m.next_date+make_interval(months=>m.interval_months))::date,history=m.history||jsonb_build_array(jsonb_build_object('scheduled_date',m.next_date,'completed_date',v_today)) where id=p_target and tenant_id=p_tenant and case_id=p_case returning to_jsonb(m) into v_result;
   else
    update dpro_landscape_exterior.landscape_maintenance m set status='stopped' where id=p_target and tenant_id=p_tenant and case_id=p_case returning to_jsonb(m) into v_result;
   end if;
   v_key:='maintenance';v_id:=p_target;
  else
   if coalesce(v_category,'') not in ('material','labor','subcontract','disposal','other') or length(v_note) not between 1 and 500 or jsonb_typeof(p_data->'amount_yen') is distinct from 'number' or coalesce(p_data->>'date','')!~'^[0-9]{4}-[0-9]{2}-[0-9]{2}$' then return jsonb_build_object('ok',false,'error','COST_VALIDATION');end if;
   v_amount:=(p_data->>'amount_yen')::numeric;
   begin v_date:=(p_data->>'date')::date;exception when datetime_field_overflow or invalid_datetime_format then return jsonb_build_object('ok',false,'error','COST_VALIDATION');end;
   if v_date>v_today or v_amount not between 1 and 100000000 or trunc(v_amount)<>v_amount then return jsonb_build_object('ok',false,'error','COST_VALIDATION');end if;
   insert into dpro_landscape_exterior.landscape_costs as c(tenant_id,case_id,category,date,amount_yen,note) values(p_tenant,p_case,v_category,v_date,v_amount::bigint,v_note) returning c.id,to_jsonb(c) into v_id,v_result;
   v_key:='cost';
  end if;
 else return jsonb_build_object('ok',false,'error','VALIDATION_ERROR');end if;
 insert into dpro_landscape_exterior.landscape_audit_events(tenant_id,actor_id,actor_role,action,entity_type,entity_id,detail) values(p_tenant,p_actor,'owner',p_action,v_key,v_id::text,jsonb_build_object('case_id',p_case));
 return jsonb_build_object('ok',true,v_key,v_result);
end;
$r4$;
revoke all on function dpro_landscape_exterior.landscape_owner_write_r4(uuid,uuid,text,uuid,uuid,jsonb) from public,anon,authenticated;
grant execute on function dpro_landscape_exterior.landscape_owner_write_r4(uuid,uuid,text,uuid,uuid,jsonb) to service_role;
commit;
