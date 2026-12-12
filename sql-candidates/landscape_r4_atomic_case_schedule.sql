-- DRAFT / NOT APPLIED. LANDSCAPE R4 transaction candidate.
-- Existing schema only. No changes to public, auth, storage or other DPRO systems.
begin;
create or replace function dpro_landscape_exterior.landscape_schedule_create_r4(
 p_tenant uuid,p_actor uuid,p_case uuid,p_type text,p_start timestamptz,p_end timestamptz,p_staff_ids uuid[]
) returns jsonb language plpgsql volatile security invoker set search_path='' as $$
declare
 v_case dpro_landscape_exterior.landscape_cases%rowtype;
 v_event dpro_landscape_exterior.landscape_schedule_events%rowtype;
 v_staff jsonb;
begin
 if p_tenant is null or p_actor is null or p_case is null then return jsonb_build_object('ok',false,'error','VALIDATION_ERROR'); end if;
 -- Every schedule writer must use this same tenant lock; no direct legacy inserts after cutover.
 perform pg_advisory_xact_lock(hashtextextended('dpro_landscape_exterior:'||p_tenant::text,0));
 perform 1 from dpro_landscape_exterior.landscape_tenants where id=p_tenant and status='active' for share;
 if not found then return jsonb_build_object('ok',false,'error','TENANT_DENIED'); end if;
 perform 1 from dpro_landscape_exterior.landscape_user_access where user_id=p_actor and tenant_id=p_tenant and dpro_role='owner' and active for share;
 if not found then return jsonb_build_object('ok',false,'error','ROLE_DENIED'); end if;
 if p_type is null or p_type not in ('survey','work','visit','followup') or p_start is null or p_end is null or not isfinite(p_start) or not isfinite(p_end) or p_end<=p_start or p_start<clock_timestamp() or mod(extract(epoch from p_start),1800)<>0 or mod(extract(epoch from p_end),1800)<>0 then
  return jsonb_build_object('ok',false,'error','SCHEDULE_TIME_INVALID');
 end if;
 if p_staff_ids is null or cardinality(p_staff_ids)>20 or array_position(p_staff_ids,null::uuid) is not null then return jsonb_build_object('ok',false,'error','STAFF_INVALID'); end if;
 select * into v_case from dpro_landscape_exterior.landscape_cases where id=p_case and tenant_id=p_tenant and deleted_at is null for update;
 if not found then return jsonb_build_object('ok',false,'error','CASE_NOT_FOUND'); end if;
 perform 1 from dpro_landscape_exterior.landscape_user_access where user_id=any(p_staff_ids) and tenant_id=p_tenant and dpro_role='staff' and active order by user_id for share;
 if exists(select 1 from unnest(p_staff_ids) as a(id) where not exists(select 1 from dpro_landscape_exterior.landscape_user_access u where u.user_id=a.id and u.tenant_id=p_tenant and u.dpro_role='staff' and u.active)) then
  return jsonb_build_object('ok',false,'error','STAFF_INVALID');
 end if;
 if exists(select 1 from dpro_landscape_exterior.landscape_schedule_events e where e.tenant_id=p_tenant and e.status in ('tentative','confirmed','reschedule_requested') and e.start_at<p_end and e.end_at>p_start and e.staff_ids ?| array(select x::text from unnest(p_staff_ids) x)) then
  return jsonb_build_object('ok',false,'error','SCHEDULE_CONFLICT');
 end if;
 select coalesce(jsonb_agg(distinct x),'[]'::jsonb) into v_staff from unnest(p_staff_ids) x;
 insert into dpro_landscape_exterior.landscape_schedule_events(tenant_id,case_id,type,start_at,end_at,status,staff_ids) values(p_tenant,p_case,p_type,p_start,p_end,'confirmed',v_staff) returning * into v_event;
 update dpro_landscape_exterior.landscape_cases set assigned_staff_ids=(select coalesce(jsonb_agg(distinct x),'[]'::jsonb) from jsonb_array_elements(assigned_staff_ids||v_staff) x),updated_at=now() where id=p_case and tenant_id=p_tenant;
 insert into dpro_landscape_exterior.landscape_audit_events(tenant_id,actor_id,actor_role,action,entity_type,entity_id,detail) values(p_tenant,p_actor,'owner','schedule_create','schedule_event',v_event.id::text,jsonb_build_object('case_id',p_case));
 return jsonb_build_object('ok',true,'schedule',to_jsonb(v_event));
end;
$$;
create or replace function dpro_landscape_exterior.landscape_case_create_r4(
 p_tenant uuid,p_actor uuid,p_customer uuid,p_site uuid,p_site_name text,p_title text,p_category text,p_timing text,p_request text,p_inquiry uuid
) returns jsonb language plpgsql volatile security invoker set search_path='' as $$
declare
 v_site uuid;
 v_case dpro_landscape_exterior.landscape_cases%rowtype;
begin
 if p_tenant is null or p_actor is null or p_customer is null or nullif(btrim(p_title),'') is null or length(p_title)>120 then return jsonb_build_object('ok',false,'error','VALIDATION_ERROR');end if;
 perform pg_advisory_xact_lock(hashtextextended('dpro_landscape_exterior:'||p_tenant::text,0));
 perform 1 from dpro_landscape_exterior.landscape_tenants where id=p_tenant and status='active' for share;
 if not found then return jsonb_build_object('ok',false,'error','TENANT_DENIED');end if;
 perform 1 from dpro_landscape_exterior.landscape_user_access where user_id=p_actor and tenant_id=p_tenant and dpro_role='owner' and active for share;
 if not found then return jsonb_build_object('ok',false,'error','ROLE_DENIED');end if;
 perform 1 from dpro_landscape_exterior.landscape_customers where id=p_customer and tenant_id=p_tenant and deleted_at is null for share;
 if not found then return jsonb_build_object('ok',false,'error','CUSTOMER_SITE_MISMATCH');end if;
 if p_inquiry is not null then
  perform 1 from dpro_landscape_exterior.landscape_inquiries where id=p_inquiry and tenant_id=p_tenant and case_id is null for update;
  if not found then return jsonb_build_object('ok',false,'error','INQUIRY_NOT_AVAILABLE');end if;
 end if;
 if p_site is not null then
  select id into v_site from dpro_landscape_exterior.landscape_sites where id=p_site and customer_id=p_customer and tenant_id=p_tenant and deleted_at is null for share;
  if not found then return jsonb_build_object('ok',false,'error','CUSTOMER_SITE_MISMATCH');end if;
 else
  if nullif(btrim(p_site_name),'') is null or length(p_site_name)>120 then return jsonb_build_object('ok',false,'error','SITE_NAME_REQUIRED');end if;
  insert into dpro_landscape_exterior.landscape_sites(tenant_id,customer_id,name) values(p_tenant,p_customer,btrim(p_site_name)) returning id into v_site;
 end if;
 insert into dpro_landscape_exterior.landscape_cases(tenant_id,customer_id,site_id,title,category,status,desired_timing,customer_request,assigned_staff_ids,next_action)
 values(p_tenant,p_customer,v_site,btrim(p_title),coalesce(nullif(left(btrim(p_category),80),''),'外構'),'inquiry',left(p_timing,80),left(p_request,1000),'[]'::jsonb,'現調候補を設定') returning * into v_case;
 insert into dpro_landscape_exterior.landscape_photo_points(tenant_id,case_id,name,required_before,required_after,sort_order) values(p_tenant,v_case.id,'施工箇所',true,true,0);
 if p_inquiry is not null then update dpro_landscape_exterior.landscape_inquiries set case_id=v_case.id where id=p_inquiry and tenant_id=p_tenant and case_id is null;end if;
 insert into dpro_landscape_exterior.landscape_audit_events(tenant_id,actor_id,actor_role,action,entity_type,entity_id,detail) values(p_tenant,p_actor,'owner','case_create','case',v_case.id::text,jsonb_build_object('inquiry_id',p_inquiry));
 return jsonb_build_object('ok',true,'case',to_jsonb(v_case));
end;
$$;
revoke all on function dpro_landscape_exterior.landscape_schedule_create_r4(uuid,uuid,uuid,text,timestamptz,timestamptz,uuid[]) from public,anon,authenticated;
revoke all on function dpro_landscape_exterior.landscape_case_create_r4(uuid,uuid,uuid,uuid,text,text,text,text,text,uuid) from public,anon,authenticated;
grant execute on function dpro_landscape_exterior.landscape_schedule_create_r4(uuid,uuid,uuid,text,timestamptz,timestamptz,uuid[]) to service_role;
grant execute on function dpro_landscape_exterior.landscape_case_create_r4(uuid,uuid,uuid,uuid,text,text,text,text,text,uuid) to service_role;
commit;
