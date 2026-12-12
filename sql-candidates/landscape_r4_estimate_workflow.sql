-- DRAFT ONLY. Apply after prior R4 candidates and explicit approval.
begin;
create or replace function dpro_landscape_exterior.landscape_estimate_action_r4(p_tenant uuid,p_actor uuid,p_case uuid,p_estimate uuid,p_action text,p_note text)
returns jsonb language plpgsql volatile security invoker set search_path='' as $r4$
declare
 v_user dpro_landscape_exterior.landscape_user_access%rowtype;
 v_case dpro_landscape_exterior.landscape_cases%rowtype;
 v_est dpro_landscape_exterior.landscape_estimates%rowtype;
begin
 if p_tenant is null or p_actor is null or p_case is null or p_estimate is null or p_action is null or p_action not in ('send','accepted','returned') then return jsonb_build_object('ok',false,'error','VALIDATION_ERROR');end if;
 perform pg_advisory_xact_lock(hashtextextended('dpro_landscape_exterior:'||p_tenant::text,0));
 perform 1 from dpro_landscape_exterior.landscape_tenants where id=p_tenant and status='active' for share;
 if not found then return jsonb_build_object('ok',false,'error','TENANT_DENIED');end if;
 select * into v_user from dpro_landscape_exterior.landscape_user_access where user_id=p_actor and tenant_id=p_tenant and active for share;
 if not found then return jsonb_build_object('ok',false,'error','ROLE_DENIED');end if;
 select * into v_case from dpro_landscape_exterior.landscape_cases where id=p_case and tenant_id=p_tenant and deleted_at is null for update;
 if not found then return jsonb_build_object('ok',false,'error','CASE_NOT_FOUND');end if;
 if p_action='send' then
  if v_user.dpro_role<>'owner' then return jsonb_build_object('ok',false,'error','ROLE_DENIED');end if;
 else
  if v_user.dpro_role<>'customer' or v_user.customer_id is distinct from v_case.customer_id then return jsonb_build_object('ok',false,'error','ROLE_DENIED');end if;
  perform 1 from dpro_landscape_exterior.landscape_customers where id=v_user.customer_id and tenant_id=p_tenant and deleted_at is null for share;
  if not found then return jsonb_build_object('ok',false,'error','ROLE_DENIED');end if;
 end if;
 select * into v_est from dpro_landscape_exterior.landscape_estimates where id=p_estimate and case_id=p_case and tenant_id=p_tenant for update;
 if not found then return jsonb_build_object('ok',false,'error','ESTIMATE_NOT_FOUND');end if;
 if p_action='send' then
  if v_case.status<>'estimate_draft' or v_est.status<>'draft' or exists(select 1 from dpro_landscape_exterior.landscape_estimates where tenant_id=p_tenant and case_id=p_case and (version_no>v_est.version_no or status in ('sent','accepted'))) then return jsonb_build_object('ok',false,'error','ESTIMATE_NOT_SENDABLE');end if;
  if not exists(select 1 from dpro_landscape_exterior.landscape_estimate_items where tenant_id=p_tenant and estimate_id=p_estimate) then return jsonb_build_object('ok',false,'error','ESTIMATE_NOT_SENDABLE');end if;
  update dpro_landscape_exterior.landscape_estimates set status='superseded' where tenant_id=p_tenant and case_id=p_case and version_no<v_est.version_no and status='draft';
  update dpro_landscape_exterior.landscape_estimates set status='sent',sent_at=now() where id=p_estimate and tenant_id=p_tenant returning * into v_est;
  update dpro_landscape_exterior.landscape_cases set status='estimate_sent',next_action='お客様の見積回答待ち',updated_at=now() where id=p_case and tenant_id=p_tenant returning * into v_case;
 else
  if v_case.status<>'estimate_sent' or v_est.status<>'sent' then return jsonb_build_object('ok',false,'error','ESTIMATE_NOT_RESPONDABLE');end if;
  update dpro_landscape_exterior.landscape_estimates set status=p_action,response_note=left(p_note,600),responded_at=now() where id=p_estimate and tenant_id=p_tenant returning * into v_est;
  update dpro_landscape_exterior.landscape_cases set status=case when p_action='returned' then 'estimate_draft' else 'estimate_sent' end,next_action=case when p_action='returned' then '差戻し内容を確認し見積を改訂' else '承諾済み・契約内容を確認' end,updated_at=now() where id=p_case and tenant_id=p_tenant returning * into v_case;
 end if;
 insert into dpro_landscape_exterior.landscape_audit_events(tenant_id,actor_id,actor_role,action,entity_type,entity_id,detail) values(p_tenant,p_actor,v_user.dpro_role,case when p_action='send' then 'estimate_send' else 'estimate_respond' end,'estimate',p_estimate::text,jsonb_build_object('case_id',p_case,'decision',p_action));
 return jsonb_build_object('ok',true,'estimate',to_jsonb(v_est),'case',to_jsonb(v_case));
end;
$r4$;
create or replace function dpro_landscape_exterior.landscape_transition_r4(p_tenant uuid,p_actor uuid,p_case uuid,p_from text,p_to text,p_note text)
returns jsonb language plpgsql volatile security invoker set search_path='' as $r4$
declare
 v_user dpro_landscape_exterior.landscape_user_access%rowtype;
 v_case dpro_landscape_exterior.landscape_cases%rowtype;
begin
 if p_tenant is null or p_actor is null or p_case is null or p_from is null or p_to is null then return jsonb_build_object('ok',false,'error','VALIDATION_ERROR');end if;
 perform pg_advisory_xact_lock(hashtextextended('dpro_landscape_exterior:'||p_tenant::text,0));
 perform 1 from dpro_landscape_exterior.landscape_tenants where id=p_tenant and status='active' for share;
 if not found then return jsonb_build_object('ok',false,'error','TENANT_DENIED');end if;
 select * into v_user from dpro_landscape_exterior.landscape_user_access where user_id=p_actor and tenant_id=p_tenant and active for share;
 if not found then return jsonb_build_object('ok',false,'error','ROLE_DENIED');end if;
 select * into v_case from dpro_landscape_exterior.landscape_cases where id=p_case and tenant_id=p_tenant and deleted_at is null for update;
 if not found then return jsonb_build_object('ok',false,'error','CASE_NOT_FOUND');end if;
 if v_user.dpro_role not in ('owner','staff') or (v_user.dpro_role='staff' and (not (v_case.assigned_staff_ids ? p_actor::text) or p_to not in ('surveyed','in_progress'))) then return jsonb_build_object('ok',false,'error','ROLE_DENIED');end if;
 if v_case.status<>p_from then return jsonb_build_object('ok',false,'error','STATE_CONFLICT');end if;
 if p_to in ('completion_review','completed') then return jsonb_build_object('ok',false,'error','COMPLETION_WORKFLOW_REQUIRED');end if;
 if p_to='estimate_sent' then return jsonb_build_object('ok',false,'error','ESTIMATE_WORKFLOW_REQUIRED');end if;
 if not ((p_from='inquiry' and p_to='survey_planned') or (p_from='survey_planned' and p_to='surveyed') or (p_from='surveyed' and p_to='estimate_draft') or (p_from='estimate_sent' and p_to='contracted') or (p_from='contracted' and p_to='scheduled') or (p_from='scheduled' and p_to='in_progress')) then return jsonb_build_object('ok',false,'error','INVALID_TRANSITION');end if;
 if p_to='survey_planned' and not exists(select 1 from dpro_landscape_exterior.landscape_schedule_events where tenant_id=p_tenant and case_id=p_case and type='survey' and status='confirmed') then return jsonb_build_object('ok',false,'error','SURVEY_SCHEDULE_REQUIRED');end if;
 if p_to='surveyed' and not exists(select 1 from dpro_landscape_exterior.landscape_surveys where tenant_id=p_tenant and case_id=p_case and nullif(btrim(summary),'') is not null) then return jsonb_build_object('ok',false,'error','SURVEY_REQUIRED');end if;
 if p_to='estimate_draft' and not exists(select 1 from dpro_landscape_exterior.landscape_estimates where tenant_id=p_tenant and case_id=p_case and status='draft') then return jsonb_build_object('ok',false,'error','ESTIMATE_DRAFT_REQUIRED');end if;
 if p_to='contracted' and not exists(select 1 from dpro_landscape_exterior.landscape_estimates where tenant_id=p_tenant and case_id=p_case and status='accepted') then return jsonb_build_object('ok',false,'error','ESTIMATE_ACCEPTANCE_REQUIRED');end if;
 if p_to in ('scheduled','in_progress') and not exists(select 1 from dpro_landscape_exterior.landscape_schedule_events where tenant_id=p_tenant and case_id=p_case and type='work' and status='confirmed') then return jsonb_build_object('ok',false,'error','WORK_SCHEDULE_REQUIRED');end if;
 update dpro_landscape_exterior.landscape_cases set status=p_to,next_action=left(p_note,160),updated_at=now() where id=p_case and tenant_id=p_tenant returning * into v_case;
 insert into dpro_landscape_exterior.landscape_audit_events(tenant_id,actor_id,actor_role,action,entity_type,entity_id,detail) values(p_tenant,p_actor,v_user.dpro_role,'case_transition','case',p_case::text,jsonb_build_object('from',p_from,'to',p_to));
 return jsonb_build_object('ok',true,'case',to_jsonb(v_case));
end;
$r4$;
revoke all on function dpro_landscape_exterior.landscape_estimate_action_r4(uuid,uuid,uuid,uuid,text,text) from public,anon,authenticated;
revoke all on function dpro_landscape_exterior.landscape_transition_r4(uuid,uuid,uuid,text,text,text) from public,anon,authenticated;
grant execute on function dpro_landscape_exterior.landscape_estimate_action_r4(uuid,uuid,uuid,uuid,text,text) to service_role;
grant execute on function dpro_landscape_exterior.landscape_transition_r4(uuid,uuid,uuid,text,text,text) to service_role;
commit;
