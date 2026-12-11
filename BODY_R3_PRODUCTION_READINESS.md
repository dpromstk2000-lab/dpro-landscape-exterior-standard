# DPRO LANDSCAPE BODY R3 — 隔離QA・本番接続準備
記録日: 2026-12-11
対象: PRODUCT 53 / dpromstk2000-lab/dpro-landscape-exterior-standard
合格済み基点: fb882f283c8066c2cdc4b3850744515aa0d00cb7
QA: https://github.com/dpromstk2000-lab/dpro-landscape-exterior-standard/actions/runs/48803222164
19 browser-demo API assertions + 20 R13C surfaces + 2 workflow viewport E2E + 4 short viewport sidebar subchecks. 45 recorded checks (short viewport checks are within R13C browser runs; not QA47).
R3 guide synchronization is a subsequent candidate; not yet QA-approved at this record.

## Current infrastructure evidence (read-only)
Existing production FINAL_LOCK_RECORD.yml: version 1.0.0, contract onboarding not yet provisioned at lock.
Supabase project cbknucemarcpbscirzyv / schema dpro_landscape_exterior: list_tables read-only on 2026-12-11 returned 19 tables, all RLS enabled, reported rows 0 for each. This does not verify policies, grants, actual production authorization, Storage or LINE.
Existing Worker: dpro-landscape-exterior-core.dpromstk2000.workers.dev. Live Worker version/config not independently checked in this step. No production operations were performed.
Keep one Worker and existing shared schema. Do not create another project/Worker, enable production writes or send LINE.

## Actual production gap matrix
- /cases POST exists but requires pre-existing matching customer_id and site_id. Need owner-scoped directory, customer/site writes, inquiry conversion, atomic initial photo-point registration and UI wiring. No localStorage production identity.
- /cases/:id/survey, /estimate, /schedule, /followup, /work-log already exist; preserve existing API and tenant scope. Need live/isolated authenticated integration tests.
- Production calendar: list tenant-scoped schedules and cases without retrieving all signed photos; include date limits, schedule cancellation/edit and staff conflicts. Enforce half-hour and past-time guards server-side. Race-safe scheduling transaction required.
- Company settings: existing landscape_tenants only has name/status/timestamps; add necessary fields in existing schema through reviewed migration. No change to tenant status.
- Staff: existing landscape_user_access is authentication mapping; do not turn demo roster records into real auth users. Add roster/display fields or separate roster linked to verified tenant membership. Real invite/provisioning stays READY. Validate assignments server-side against active staff of same tenant; enforce role and tenant filters.
- Recurring maintenance and costs: existing followups are candidate rows, not recurring schedules or cost ledger. Add dedicated tenant-scoped records, constraints, service-role-only privileges and RLS; enforce atomic next-date update/history. Financial display remains accepted quote minus costs, not invoiced revenue/profit.
- Customer estimate/approval: existing production routes, UI gated to DEMO; verify notification queue and explicit send controls. Do not send any LINE during QA.
- Existing productionCaseView source returns work_logs to customer, and estimates include drafts; narrow customer response to allowed fields and sent/accepted/returned estimates, and do not expose internal notes. Verify private photos, signed URLs and tenant isolation.
- Existing production transition endpoint accepts direct completion states; verify completion prerequisites and customer approval cannot be bypassed. Production schedule route currently validates times but not 30-minute grid, past times or active tenant staff; fix before enabling new UI.
- Other gaps: edit/cancel, CSV/print estimate, owner demo access standard, authenticated roles, production QA47/L1-L5, actual device/public confirmation, updated product screenshots/manual evidence. Do not claim these complete.
## Release order
1. Preserve R3 passing commit and finish guide synchronization QA.
2. Public DEMO release only after approval; main merge changes Pages. Clearly label browser-only functionality, do not deploy Worker or migrate database as part of DEMO publication.
3. Prepare backend candidate/migration and tests isolated from real tenant data. Review exact migration diff, rollback, service role grants, RLS, JWT and storage/LINE protection before any production changes.
4. Obtain explicit approval before applying shared-schema DDL, creating live test tenant/auth records, deploying production Worker or changing guards. Verify tenant-specific authentication, deny cross-tenant requests, no LINE sends, rollback and no residual synthetic data.
5. Update public materials only with actually supported capabilities; obtain full QA/public confirmation and CENTRAL return separately. No FINAL LOCK for BODY R3 yet.
