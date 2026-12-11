# Architecture and security

One FastAPI process serves static, same-origin browser views; agency and client HTTP endpoints; and an official Python MCP SDK Streamable HTTP application. Both browser and MCP entry points use the same PostgreSQL state. Claude owns the interpretation of the incoming message. The application owns validation, money, authorization, state transitions and durable history. There is no server-side model call.

| Boundary | Access | Capabilities |
| --- | --- | --- |
| MCP | Expiring draft-scoped OAuth access token on deployed HTTPS | Read the active synthetic scope and create a draft |
| Agency | Password-backed, HttpOnly session cookie. Secure over HTTPS | Read all demo changes, edit drafts, share or reopen eligible revisions |
| Client | Expiring unguessable link for one shared revision | Read client-facing terms and record a decision |
| Database | Internal PostgreSQL connection string | Durable orders, events and connector grants |

The server accepts integer hours and rate codes. Amount is hours × server-owned rate in cents. Draft creation validates the active scope and clause; the unique request reference plus original request fingerprint make matching retries idempotent even after an agency edit. A different payload using the same reference conflicts. Records created before the fingerprint migration compare against their current fields because their original payload was unavailable.

PostgreSQL row locks serialize competing edits, shares, withdrawals and decisions. The agency sends the revision it observed. A share freezes its wording, fee and timing. Reopening an eligible order increments the revision and invalidates the old link. A review link expires after seven days. Draft, shared, approved and changes-requested states have distinct actions. A terminal approval is recorded once and contributes once to the approved-to-bill total. Each write and affected history event commit in the same transaction.

OAuth registration restricts redirects to the Claude callbacks. The official SDK handles metadata, PKCE validation and token endpoints. The provider binds grants to the MCP resource, consumes authorization codes and refresh tokens atomically, stores token fingerprints, applies an hour-long access lifetime and rotates refresh tokens. A rotated demo key invalidates stored connector grants. A direct demo bearer key is accepted only on a local loopback HTTP origin for protocol testing. Deployments use OAuth.

Client responses omit agency rationale, raw request, estimate rate and activity. The app uses browser origin checks, strict cookies, no-store responses, a same-origin content security policy, no-referrer responses and no external frontend assets. New review links put the credential in the URL fragment, which browsers do not send in requests. The review interface submits it in the Authorization header. Earlier path-based links remain compatible and can appear in HTTP request logs. Do not log authorization headers. The workspace password and connector key are separate. The demo is a single synthetic workspace with shared credentials. A link proves possession and the decision form records a typed name. Neither establishes legal signatory identity or a qualified electronic signature. Before real customer use, establish named identities, per-tenant authorization, throttling, production monitoring, and data retention. No invoices, payment collection or outbound client notifications are sent.

In production, Vercel runs the root FastAPI ASGI app in Singapore. ASGI lifespan initializes the schema and starts the MCP SDK session manager per instance. Streamable HTTP is stateless and returns JSON for tool calls, so no session affinity or persistent event stream is needed. OAuth grants, orders and events live in Neon across invocations. Short-lived Psycopg connections use the Neon transaction pooler without session-scoped prepared statements. Application templates and static assets are packaged read-only.
