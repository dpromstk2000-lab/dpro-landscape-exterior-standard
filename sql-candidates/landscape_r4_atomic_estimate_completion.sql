-- DRAFT / NOT APPLIED. Apply only after atomic case/schedule candidate and explicit approval.
begin;
create or replace function dpro_landscape_exterior.landscape_estimate_create_r4(p_tenant uuid,p_actor uuid,p_case uuid,p_items jsonb,p_note text)
returns jsonb language plpgsql volatile security invoker set search_path='' as $$
declare
 v_est dpro_landscape_exterior.landscape_estimates%rowtype;
 v_item jsonb;
 v_total bigint:=0;
 v_version integer;
 v_sort integer:=0;
 v_point uuid;
begin
 if p_tenant is null or p_actor is null or p_case is null then return jsonb_build_object('ok',false,'error','VALIDATION_ERROR'); end if;
 perform pg_advisory_xact_lock(hashtextextended('dpro_landscape_exterior:'||p_tenant::text,0));
 perform 1 from dpro_landscape_exterior.landscape_tenants where id=p_tenant and status='active' for share;
 if not found then return jsonb_build_object('ok',false,'error','TENANT_DENIED');end if;
 perform 1 from dpro_landscape_exterior.landscape_user_access where user_id=p_actor and tenant_id=p_tenant and dpro_role='owner' and active for share;
 if not found then return jsonb_build_object('ok',false,'error','ROLE_DENIED');end if;
 perform 1 from dpro_landscape_exterior.landscape_cases where id=p_case and tenant_id=p_tenant and deleted_at is null and status<>'completed' for update;
 if not found then return jsonb_build_object('ok',false,'error','CASE_NOT_FOUND');end if;
 if jsonb_typeof(p_items) is distinct from 'array' then return jsonb_build_object('ok',false,'error','ESTIMATE_ITEMS_REQUIRED');end if;
 if jsonb_array_length(p_items) not between 1 and 50 then return jsonb_build_object('ok',false,'error','ESTIMATE_ITEMS_REQUIRED');end if;
 for v_item in select value from jsonb_array_elements(p_items) loop
  if jsonb_typeof(v_item) is distinct from 'object' or nullif(btrim(v_item->>'name'),'') is null or length(v_item->>'name')>120
   or jsonb_typeof(v_item->'qty') is distinct from 'number' or jsonb_typeof(v_item->'amount_yen') is distinct from 'number' then return jsonb_build_object('ok',false,'error','ESTIMATE_ITEMS_REQUIRED');end if;
  if (v_item->>'qty')::numeric not between 0.01 and 99999999.99 or round((v_item->>'qty')::numeric,2)<>(v_item->>'qty')::numeric or (v_item->>'amount_yen')::numeric not between 0 and 100000000 or trunc((v_item->>'amount_yen')::numeric)<>(v_item->>'amount_yen')::numeric then return jsonb_build_object('ok',false,'error','ESTIMATE_ITEMS_REQUIRED');end if;
  if nullif(v_item->>'evidence_photo_point_id','') is not null then
   if (v_item->>'evidence_photo_point_id') !~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' then return jsonb_build_object('ok',false,'error','ESTIMATE_EVIDENCE_POINT_INVALID');end if;
   v_point:=(v_item->>'evidence_photo_point_id')::uuid;
   perform 1 from dpro_landscape_exterior.landscape_photo_points where id=v_point and case_id=p_case and tenant_id=p_tenant for share;
   if not found then return jsonb_build_object('ok',false,'error','ESTIMATE_EVIDENCE_POINT_INVALID');end if;
  end if;
  v_total:=v_total+(v_item->>'amount_yen')::bigint;
 end loop;
 select coalesce(max(version_no),0)+1 into v_version from dpro_landscape_exterior.landscape_estimates where case_id=p_case and tenant_id=p_tenant;
 insert into dpro_landscape_exterior.landscape_estimates(tenant_id,case_id,version_no,status,total_yen,customer_note) values(p_tenant,p_case,v_version,'draft',v_total,left(p_note,1000)) returning * into v_est;
 for v_item in select value from jsonb_array_elements(p_items) loop
  insert into dpro_landscape_exterior.landscape_estimate_items(tenant_id,estimate_id,item_name,qty,unit,amount_yen,evidence_photo_point_id,sort_order)
   values(p_tenant,v_est.id,btrim(v_item->>'name'),(v_item->>'qty')::numeric,left(v_item->>'unit',30),(v_item->>'amount_yen')::bigint,nullif(v_item->>'evidence_photo_point_id','')::uuid,v_sort);
  v_sort:=v_sort+1;
 end loop;
 insert into dpro_landscape_exterior.landscape_audit_events(tenant_id,actor_id,actor_role,action,entity_type,entity_id,detail) values(p_tenant,p_actor,'owner','estimate_version_create','estimate',v_est.id::text,jsonb_build_object('version_no',v_version));
 return jsonb_build_object('ok',true,'estimate',to_jsonb(v_est)||jsonb_build_object('items',p_items));
end;
$$;
create or replace function dpro_landscape_exterior.landscape_completion_r4(p_tenant uuid,p_actor uuid,p_case uuid,p_action text,p_note text)
returns jsonb language plpgsql volatile security invoker set search_path='' as $$
declare
 v_user dpro_landscape_exterior.landscape_user_access%rowtype;
 v_case dpro_landscape_exterior.landscape_cases%rowtype;
 v_approval dpro_landscape_exterior.landscape_completion_approvals%rowtype;
 v_missing jsonb;
begin
 if p_tenant is null or p_actor is null or p_case is null or p_action is null or p_action not in ('submit','approved','returned') then return jsonb_build_object('ok',false,'error','VALIDATION_ERROR');end if;
 perform pg_advisory_xact_lock(hashtextextended('dpro_landscape_exterior:'||p_tenant::text,0));
 perform 1 from dpro_landscape_exterior.landscape_tenants where id=p_tenant and status='active' for share;
 if not found then return jsonb_build_object('ok',false,'error','TENANT_DENIED');end if;
 select * into v_user from dpro_landscape_exterior.landscape_user_access where user_id=p_actor and tenant_id=p_tenant and active for share;
 if not found then return jsonb_build_object('ok',false,'error','ROLE_DENIED');end if;
 select * into v_case from dpro_landscape_exterior.landscape_cases where id=p_case and tenant_id=p_tenant and deleted_at is null for update;
 if not found then return jsonb_build_object('ok',false,'error','CASE_NOT_FOUND');end if;
 if p_action='submit' then
  if v_user.dpro_role not in ('owner','staff') or (v_user.dpro_role='staff' and not (v_case.assigned_staff_ids ? p_actor::text)) then return jsonb_build_object('ok',false,'error','ROLE_DENIED');end if;
  if v_case.status<>'in_progress' then return jsonb_build_object('ok',false,'error','COMPLETION_STATE_INVALID');end if;
  if not exists(select 1 from dpro_landscape_exterior.landscape_photo_points where case_id=p_case and tenant_id=p_tenant) then return jsonb_build_object('ok',false,'error','REQUIRED_PHOTOS_MISSING','missing',jsonb_build_array('PHOTO_POINTS_REQUIRED'));end if;
  select coalesce(jsonb_agg(p.name||':'||f.phase),'[]'::jsonb) into v_missing
   from dpro_landscape_exterior.landscape_photo_points p cross join (values ('before'),('after')) f(phase)
   where p.case_id=p_case and p.tenant_id=p_tenant and ((f.phase='before' and p.required_before) or (f.phase='after' and p.required_after))
    and not exists(select 1 from dpro_landscape_exterior.landscape_photos ph where ph.tenant_id=p_tenant and ph.case_id=p_case and ph.photo_point_id=p.id and ph.phase=f.phase and ph.deleted_at is null and ph.shared_with_customer is true);
  if jsonb_array_length(v_missing)>0 then return jsonb_build_object('ok',false,'error','REQUIRED_PHOTOS_MISSING','missing',v_missing);end if;
  insert into dpro_landscape_exterior.landscape_completion_approvals(tenant_id,case_id,status,requested_at,responded_at,response_note) values(p_tenant,p_case,'pending',now(),null,null)
   on conflict(case_id) do update set status='pending',requested_at=now(),responded_at=null,response_note=null
   where landscape_completion_approvals.tenant_id=p_tenant and landscape_completion_approvals.status in ('draft','returned') returning * into v_approval;
  if not found then return jsonb_build_object('ok',false,'error','COMPLETION_STATE_INVALID');end if;
  update dpro_landscape_exterior.landscape_cases set status='completion_review',next_action='お客様の完了承認待ち',updated_at=now() where id=p_case and tenant_id=p_tenant returning * into v_case;
 else
  if v_user.dpro_role<>'customer' or v_user.customer_id is distinct from v_case.customer_id then return jsonb_build_object('ok',false,'error','ROLE_DENIED');end if;
  perform 1 from dpro_landscape_exterior.landscape_customers where id=v_user.customer_id and tenant_id=p_tenant and deleted_at is null for share;
  if not found then return jsonb_build_object('ok',false,'error','ROLE_DENIED');end if;
  if v_case.status<>'completion_review' then return jsonb_build_object('ok',false,'error','COMPLETION_STATE_INVALID');end if;
  update dpro_landscape_exterior.landscape_completion_approvals set status=p_action,responded_at=now(),response_note=left(p_note,1000) where case_id=p_case and tenant_id=p_tenant and status='pending' returning * into v_approval;
  if not found then return jsonb_build_object('ok',false,'error','COMPLETION_NOT_RESPONDABLE');end if;
  update dpro_landscape_exterior.landscape_cases set status=case when p_action='approved' then 'completed' else 'in_progress' end,next_action=case when p_action='approved' then '季節アフター候補を確認' else '差戻し内容を確認し再提出' end,updated_at=now() where id=p_case and tenant_id=p_tenant returning * into v_case;
 end if;
 insert into dpro_landscape_exterior.landscape_audit_events(tenant_id,actor_id,actor_role,action,entity_type,entity_id,detail) values(p_tenant,p_actor,v_user.dpro_role,case when p_action='submit' then 'completion_submit' else 'completion_respond' end,'completion_approval',v_approval.id::text,jsonb_build_object('case_id',p_case,'decision',p_action));
 return jsonb_build_object('ok',true,'approval',to_jsonb(v_approval),'case',to_jsonb(v_case));
end;
$$;
revoke all on function dpro_landscape_exterior.landscape_estimate_create_r4(uuid,uuid,uuid,jsonb,text) from public,anon,authenticated;
revoke all on function dpro_landscape_exterior.landscape_completion_r4(uuid,uuid,uuid,text,text) from public,anon,authenticated;
grant execute on function dpro_landscape_exterior.landscape_estimate_create_r4(uuid,uuid,uuid,jsonb,text) to service_role;
grant execute on function dpro_landscape_exterior.landscape_completion_r4(uuid,uuid,uuid,text,text) to service_role;
commit;
