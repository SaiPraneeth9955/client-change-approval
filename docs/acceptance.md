# Submission evidence

## Volopay requirements

| Source | Requirement | Evidence |
| --- | --- | --- |
| Assignment p. 1 | Claude reasons and app runs without AI | Source has no inference, model API or AI key. The app provides only scope-read and draft-write MCP tools. |
| Assignment pp. 1–2 | Actual Claude prompt creates a persisted item | Local MCP and OAuth tests passed. **Actual Claude invocation pending** on a public deployment. |
| Assignment p. 2 | A person opens and edits the same record | Chromium created a clean agency session, edited 12 hours to 10, refreshed and verified the $1,000 amount. |
| Assignment pp. 1–3 | Application remains useful after chat | Local PostgreSQL retained edited terms after Uvicorn restart. A separate Chromium context reviewed and approved the exact shared revision. **Live deployment and cold-start check pending.** |
| Assignment pp. 2–3 | Founder video, public app and MCP links, private access instructions | Pitch outline and copied prompt below and in the deployment guide. **Record and verify the actual video and live URLs before submitting.** |
| Internship JD pp. 1–2 | Define a focused problem, build and test a workflow, and prepare rollout | The evaluation report compares direct substitutes and prioritizes one fixed-fee workflow. Automated coverage includes real PostgreSQL, two browser roles, API and OAuth boundaries. The commercial plan below is a hypothesis. |

## Test evidence

Six acceptance tests cover the Chromium flow, MCP authorization and contract validation, concurrent idempotency and approvals, a real application restart, expired and revoked links, OAuth registration, PKCE, token rotation and revocation, and canonical Vercel-origin behavior under a simulated production environment. Early checks found a browser selector that matched both the save notification and the live fee output, and an SDK revocation request missing the confidential client credentials. The suite now targets the save notification specifically and verifies revocation with the client credentials issued at registration.

The official Vercel Python builder ran locally and produced one FastAPI function with all application HTML, CSS and JavaScript. Its framework route preserves the original request path, including the well-known OAuth paths. The production-origin test verifies HTTPS metadata, secure cookies, and rejection of the alternate preview origin. The live Vercel and Neon environment has yet to be exercised.

## Business case

For fixed-fee agency project leads already using Claude, the test is whether exact approval before work improves on an email template plus a spreadsheet. ScopeGuardian and ScopePilot advertise overlapping workflows. The proposed fit is a draft-to-approval handoff without billing migration or continuous inbox monitoring. The evaluation report is desk research. It contains no customer interviews, confirmed demand or revenue.

Test **$29 per workspace per month**. At 100 active workspaces, the report models **$4.49** direct cost per workspace in its base case and **$11.94** with higher support. Support time accounts for most of the difference. App-paid inference is $0. The first-100 acquisition hypothesis combines founder-led agency pilots, targeted outreach, fractional-finance partners and a change-order template. Year 1 targets 50 active workspaces ($1,450 MRR if met). Year 3 illustrates 500 active workspaces ($14,500 MRR if met). These figures are scenarios. Test repeat use, decision time and willingness to pay against a competent template before extending the product.

## Founder pitch rehearsal · 4:45

| Time | Evidence to show |
| --- | --- |
| 0:00–0:40 | Introduce yourself and the fixed-fee agency problem in one sentence. |
| 0:40–1:05 | Show one verifiable result from your own prior work and explain your contribution. |
| 1:05–2:00 | Explain why a saved, editable, externally reviewable revision has value. Name a direct competitor and describe the hypothesis. |
| 2:00–4:00 | Type the real prompt in Claude, show returned order ID and $1,200, edit to $1,000, share, approve in a separate session and show the audit event. Say “approved to bill.” |
| 4:00–4:45 | Give the $29 price hypothesis, direct cost range, first-100 plan and conditional year 1 and year 3 milestones. |

Once live, verify the video plays for a signed-out viewer and runs at most five minutes. Verify the live app and connector from a clean reviewer account. Submit the actual video, HTTPS app and MCP links, and private demo-access instructions through the assignment email's form.
