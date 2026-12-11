# Vercel and Neon deployment

Use Vercel Hobby for the FastAPI app and Neon Free PostgreSQL in AWS Singapore (`aws-ap-southeast-1`). The repository's `vercel.json` requests the Singapore function region (`sin1`) and includes the same-origin HTML, JavaScript and CSS in the Python function bundle. The FastAPI preset discovers the root `app.py` export. No custom routes or build script are needed. [FastAPI on Vercel](https://vercel.com/docs/frameworks/backend/fastapi) · [Vercel regions](https://vercel.com/docs/regions) · [Neon regions](https://neon.com/docs/introduction/regions)

1. In Vercel, import the GitHub repository with **FastAPI** as the framework preset and the repository root as the root directory. Deploy the commit containing `vercel.json` to the **Production** environment. For example, merge the pull request if `main` is the configured Production Branch. A preview deployment does not inherit Production-only credentials.
2. Verify that the three existing Production variables are present. Use the Neon **pooled** connection string for `DATABASE_URL` (the hostname contains `-pooler`). Keep the TLS parameters from Neon's connection dialog, including `sslmode=require` and `channel_binding=require` when supplied. The database role needs permission to initialize and update the app tables. `WORKSPACE_PASSWORD` and `MCP_TOKEN` must be distinct random values of at least 20 characters. [Neon connection pooling](https://neon.com/docs/connect/connection-pooling)
3. Use the project's stable production alias for the app and connector. By default the app uses Vercel's `VERCEL_PROJECT_PRODUCTION_URL` and adds `https://`. Enable automatic system environment variables in Vercel if that variable is unavailable, or set `PUBLIC_BASE_URL` to the one canonical HTTPS origin and redeploy. Set that override if reviewers should use a custom domain. Use that exact origin for all reviewer links. [Vercel system environment variables](https://vercel.com/docs/environment-variables/system-environment-variables)
4. Keep the intended Production domain publicly reachable so Claude can access `/mcp` and OAuth discovery. The app itself authenticates the agency workspace and connector. Wait for deployment, then check `/health`, `/workspace`, and optionally `/assets/style.css` to confirm database readiness and static assets. A new or resumed Neon compute or Vercel instance may take longer on its first request.
5. Check that an unauthenticated request to `/mcp` returns HTTP 401 with a `WWW-Authenticate` header. Open `/.well-known/oauth-protected-resource/mcp` and `/.well-known/oauth-authorization-server`. Both should identify the same HTTPS origin used for the connector. Exercise the Claude workflow below from a clean session. Redeploy without changing the credentials and confirm that the same draft revision and client decision still exist.

Share the actual `/workspace` and `/mcp` HTTPS URLs with reviewers. Privately give them the demo workspace password and connector key. The workspace uses password-only sign-in. Keep credentials and active review links out of the public video and repository.

## Claude connector

The server supports Streamable HTTP and OAuth discovery with dynamic client registration, PKCE, and the Claude callback allowlist. The application issues a draft-scoped access token after the user supplies the demo connector key. Account plan and workspace settings may affect access to custom connectors. [Claude custom connector guide](https://support.claude.com/en/articles/11175166-getting-started-with-custom-connectors-using-remote-mcp)

1. In Claude, open **Customize → Connectors**, then **Add custom connector**. If the interface uses **Settings → Connectors**, use the equivalent custom connector action.
2. Name it **Client Change Approval**. Enter the actual public HTTPS URL ending in `/mcp`. Leave optional custom OAuth client credentials blank for dynamic registration.
3. Connect. On the app's **Allow draft access** page, enter the private demo connector key stored in Vercel as `MCP_TOKEN`, then choose **Authorize connector**. Continue back in Claude and enable the connector for the conversation.
4. Run the prompt below. Confirm Claude calls `get_active_scope` and `create_change_draft`, then returns a real order ID and link. Open that exact record in the clean reviewer workspace. A successful protocol test alone does not complete this step.

### Copy-ready demo prompt

> For project DEMO-01, the client asked for CSV export of the dashboard report. Use Client Change Approval to retrieve the current signed scope and rate card. If the scope clearly excludes this request, create a change-order draft for exporting filtered rows, estimated at 12 hours and two additional days. Use the approved development rate and the exact clause ID. Use a new stable request reference for this rehearsal and reuse it for retries. Return the saved order ID, server-calculated price, and draft link. If the scope is ambiguous, ask me for clarification before creating a draft.

Expected first fee is **$1,200**. In the workspace, clarify the output columns and change the estimate to **10 hours**. Save and reload to verify **$1,000**. Share the saved revision, open the link in a separate browser session, approve as a synthetic client, and refresh the workspace to verify the decision and approved-to-bill total. Use a fresh synthetic request per recording so the total is attributable to that run.

## Live verification status

The repository test suite covers OAuth, PKCE, MCP calls, browser approval, and persistence after a local app restart. The Vercel URLs and actual Claude session must be verified from the authorized accounts before submission. The intended tiers are Vercel Hobby and Neon Free, subject to their eligibility and usage limits.
