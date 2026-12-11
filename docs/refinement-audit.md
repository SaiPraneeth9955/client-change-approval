# Product refinement and quality audit

The audit compares the original UI at `b1a7fa8` with the refinement branch. Screenshots were captured in Chromium using the same local fixture and separate disposable PostgreSQL databases. The fixture was created via the MCP tool and exercised through the browser. The screenshots contain synthetic data. The user separately reported the previous live Claude Free demonstration with order `CO-FFBCEE76`; this audit did not rerun that production flow.

## 1. Enter the workspace

The original login screen accepted the correct password but offered little context. The updated screen identifies the agency role and synthetic demo, makes sign-in the clear primary action, and directs clients to their private links. The empty state gives the next three actions, beginning with the Claude connector and project code.

[Before sign-in](refinement/before-login-desktop.png) · [After sign-in](refinement/after-login-desktop.png)

## 2. Find and edit the draft

At 1440×900 the original project banner and stacked scope evidence pushed estimated hours and the primary actions below the viewport. The compact project strip, searchable queue, central revision editor, and scope-and-history column keep the fee, revision, clause, and next action in view. The keyboard test verifies that selecting a result focuses its order heading. Unsaved edits trigger a confirmation before leaving, and sharing stays unavailable until the edit is saved. The mobile layout places the editor immediately after the bounded queue and moves supporting context below it.

[Before draft editor](refinement/before-draft-desktop.png) · [After draft editor](refinement/after-draft-desktop.png)

## 3. Review the locked revision

On mobile the original always displayed the note field, pushing the second decision action below the viewport. The updated review keeps fee and schedule at the top, collapses the optional note, and shows the two decisions at 390×844 without scrolling in this fixture. The client sees the exact revision and a focused decision receipt after submitting. Returned, expired, or reopened links have an explicit unavailable state when applicable.

[Before client review](refinement/before-client-mobile.png) · [After client review](refinement/after-client-mobile.png)

## 4. Confirm the outcome

The revised work area places the approved amount, approved status, progression, exact revision, and activity event in the same desktop view. The metric explicitly says payment is not tracked. The private link is concealed and its input is empty by default. Copy writes the link to the clipboard, Open launches a separate tab without an opener, and Show deliberately reveals the value. On clipboard failure the interface reveals and selects the link for manual copying.

[Before approved state](refinement/before-approved-desktop.png) · [After approved state](refinement/after-approved-desktop.png)

## Regression and adversarial checks

Eight PostgreSQL-backed tests passed. Coverage includes:

- Agency sign-in, wrong credentials, cross-origin writes, secure cookies in simulated production, and suppression of invalid credential values in API validation responses.
- MCP authentication and schema validation, OAuth PKCE and callback restrictions, code and refresh replay rejection, revocation, and token exchange after restart.
- Browser editing, server-calculated $1,200 to $1,000, saving, sharing, separate client approval, changes requested with an optional note, and stale-link recovery.
- Share disabled on unsaved edits, keyboard search and selection, draft-discard confirmation, focus after navigation, and no horizontal overflow at 320, 390, 768, and 1440 CSS pixels in the tested states.
- Review credentials absent from default rendered markup, actual clipboard round-trip and popup opener isolation, client denial at agency endpoints, cross-origin decision denial, and rejection of the MCP key as a review credential.
- Concurrent idempotent draft creation, exact-revision locks, stale-revision rejection, simultaneous decisions with one successful approval, and edited state across a process restart.

This is a browser and code audit, with targeted keyboard and viewport checks. Full assistive-technology coverage and formal accessibility conformance were outside this audit.

## Existing production limits

The app is a single synthetic workspace. Agency users share a password, and the existing signed cookie does not provide individual sessions or server-side session revocation on logout. The review link is a bearer credential that expires after seven days. An approved review remains readable until expiry, and a typed name records a decision without verifying the person’s identity. Legacy path-based links can appear in request logs. Explicit reveal and copy make the value available to the agency user as intended, including clipboard history where supported. This branch makes no change to the stored-token model, OAuth provider, mutation APIs, database, or hosting configuration. Users should continue to share secrets and active review links privately. See the [architecture and security notes](architecture.md).

## Two-minute reviewer walkthrough

A suggested recording sequence is 25 seconds to ask Claude for a draft and open its link, 35 seconds to read the clause, edit and save the estimate, 35 seconds to share the locked revision and approve it in an independent browser context, and 25 seconds to refresh and show the approved-to-bill value and audit event. These are recording targets. The automated run exercised the sequence locally with an MCP client.

The branch is ready for merge review based on the local suite and visual evidence. It has not been merged or deployed. The production connector and order were left untouched.
