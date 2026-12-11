# Configurable projects

Use **New project** to set a unique uppercase project code, project and client names, an hourly USD rate, and at least one scope clause. Use **Project settings** to edit the selected project's names, rate, inclusions and exclusions. Each clause has a unique ID within the scope. Project codes stay fixed so existing order links and MCP requests keep their meaning. A client name can appear on more than one project.

The project switcher filters the workspace queue, history and approved-to-bill total. The existing MCP tools still retrieve scope and create drafts. In Claude, provide the project code, call `get_active_scope`, then use the returned scope version, clause ID and `DEV-USD` rate code with `create_change_draft`. PostgreSQL supplies the active project's integer-cent hourly rate. The client review still requires a private link and is limited to one revision.

## Migration and preservation

The FastAPI startup path runs the additive migration in a transaction under the existing PostgreSQL advisory lock. It creates `projects`, `project_scopes`, and an index on orders by project and creation time. It inserts `DEMO-01` and its exact original version 1 clauses and $100.00 hourly rate if absent. Repeating startup leaves those rows and the active version intact. The migration makes no changes to existing order rows, prices, approval records, review tokens or connector grants. The application continues to use the existing OAuth configuration and credentials.

Project settings append a scope version and advance the active pointer in the same transaction. Unchanged settings leave the version intact. Draft creation locks the active project row for the transaction, rejects a stale scope version, and calculates the amount using the stored rate. Existing orders continue to use their stored hourly rate and read clause evidence, project name and client name from the historical version. Sharing, approval and recorded activity still follow the existing revision rules.

Before a production rollout, take a normal Neon backup or branch where available and rehearse against a disposable database. The runtime role needs permission to create tables and the index. Index creation may briefly block writes to the existing orders table on first startup. After a deliberate rollout, check that the existing demo still shows the $800 CRM draft and the approved $1,000 CSV revision reported by the user, and exercise a new synthetic project separately. The expansion branch was tested locally only.

The database changes are additive. After creating non-demo orders, a rollback to the pre-expansion UI can render them with the original demo context. Keep the expanded reader deployed or use a verified pre-expansion database snapshot in a rollback that must restore the original behavior. Do not drop scope history from a database containing orders that reference it.

## Verification evidence

All eight previous acceptance tests passed alongside three expansion tests on a disposable PostgreSQL database. The migration test reproduced the pre-expansion schema, compared every stored value of representative $800 and $1,000 orders and their events, and repeated startup twice. The API test covered stale and unknown projects, duplicate codes and clauses, project isolation, historical client details, and cents-based pricing after scope updates. The Chromium flow created a project, opened an MCP-generated order link, changed the project on mobile, confirmed the original price and switched back to DEMO-01. The official Vercel Python builder packaged the app and project settings assets locally.

[Desktop project creation](projects-evidence/create-project-desktop.png) · [Desktop project workspace](projects-evidence/multi-project-desktop.png) · [Mobile scope settings](projects-evidence/configure-project-mobile.png)

## Limits

This remains one shared agency workspace. Every signed-in agency user and authorized MCP connector can address any configured project. The project picker is a view filter and the per-revision client link remains the client authorization boundary. There is no project deletion, multi-currency pricing, project-specific user access, or standalone interface to browse historical scopes. Historical scope evidence is readable on its related orders. Hosting and credentials were unchanged. No live deployment or new Claude call was performed for this branch.
