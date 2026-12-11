# Render deployment and reviewer access

The Blueprint in `render.yaml` defines one Free Python web service and one Free PostgreSQL database in Singapore. Render generates distinct workspace and connector credentials, sets its external HTTPS origin, and injects the internal database connection string. The PostgreSQL database persists across web service redeployments and restarts. The Free database is time-limited. Check its expiry in Render and keep the review window inside it. Free web services can cold start after idle. Budget time for a warm-up request and a connector retry. Verify that both resources show Free before creating them. [Render Free instances](https://render.com/docs/free)

1. In the authorized Render account, select **New → Blueprint**, connect the GitHub repo, and select the branch containing this revision.
2. Review `render.yaml` and confirm the two Free resources. Apply the Blueprint. Reuse any existing compatible services deliberately to preserve their data.
3. Wait for the service to report healthy. Use its actual assigned HTTPS origin for the workspace URL (`/workspace`), health check (`/health`), and remote MCP endpoint (`/mcp`).
4. From a clean browser, open the workspace and sign in with the generated `WORKSPACE_PASSWORD`. Distribute that password and the generated `MCP_TOKEN` privately. Give reviewers a password-only sign-in instruction. Avoid credentials and review links in the public video.
5. Verify the no-credential MCP response advertises OAuth resource metadata. Verify OAuth discovery and the real Claude invocation below. Restart the web service and confirm the same draft and revision are still present. Repeat the live health and connection checks after idle.

## Claude connector

The server supports Streamable HTTP and OAuth discovery with dynamic client registration, PKCE, and the Claude callback allowlist. The application issues a draft-scoped access token after the user supplies the demo connector key. Account plan and workspace settings may affect access to custom connectors. [Claude custom connector guide](https://support.claude.com/en/articles/11175166-getting-started-with-custom-connectors-using-remote-mcp)

1. In Claude, open **Customize → Connectors**, then **Add custom connector**. If the interface uses **Settings → Connectors**, use the equivalent custom connector action.
2. Name it **Client Change Approval**. Enter the actual public HTTPS URL ending in `/mcp`. Leave optional custom OAuth client credentials blank for dynamic registration.
3. Connect. On the app's **Allow draft access** page, enter the private demo connector key from Render's `MCP_TOKEN`, then choose **Authorize connector**. Continue back in Claude and enable the connector for the conversation.
4. Run the prompt below. Confirm Claude calls `get_active_scope` and `create_change_draft`, then returns a real order ID and link. Open that exact record in the clean reviewer workspace. A successful protocol test alone does not complete this step.

### Copy-ready demo prompt

> For project DEMO-01, the client asked for CSV export of the dashboard report. Use Client Change Approval to retrieve the current signed scope and rate card. If the scope clearly excludes this request, create a change-order draft for exporting filtered rows, estimated at 12 hours and two additional days. Use the approved development rate and the exact clause ID. Use a new stable request reference for this rehearsal and reuse it for retries. Return the saved order ID, server-calculated price, and draft link. If the scope is ambiguous, ask me for clarification before creating a draft.

Expected first fee is **$1,200**. In the workspace, clarify the output columns and change the estimate to **10 hours**. Save and reload to verify **$1,000**. Share the saved revision, open the link in a separate browser session, approve as a synthetic client, and refresh the workspace to verify the decision and approved-to-bill total. Use a fresh synthetic request per recording so the total is attributable to that run.

## Live verification status

The repository test suite covers OAuth, PKCE, MCP calls, browser approval, and persistence after a local app restart. The Render URLs and actual Claude session must be verified from the authorized accounts before submission. No infrastructure purchase is needed for the proposed Free configuration, subject to availability and limits shown in Render.
