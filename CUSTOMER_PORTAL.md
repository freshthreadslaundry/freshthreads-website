# Staff access through billing only

The standalone `staff.html` login, staff-code file and `/admin/*` endpoints are
removed. Customers continue to use OTP. Staff use the existing billing login,
open Customers and click “View customer portal” on the selected customer.

The billing app authenticates the staff session, enforces its usual POST CSRF
check, loads that customer's ID/phone and issues a signed ticket. The ticket
expires in 60 seconds and is submitted by a form POST (never a URL parameter)
to `/staff-handoff`. The portal accepts it only from the configured billing
origin, verifies its HMAC signature/audience/timestamps, then consumes its nonce
in a private SQLite store. It verifies both customer ID and phone before creating
a 30-minute read-only staff-view session. The persistent consumed-ticket record
also stores actor, customer ID and time for audit. Tickets cannot be replayed
across requests or server restarts. Signed handoffs intentionally grant access
only to the selected customer, with no arbitrary-customer endpoint on the portal.

Staff view has a clear banner, Back to staff customers link and Exit staff view.
The profile update API rejects impersonated sessions. Customer OTP login is
unchanged. No separate staff credentials are required on the portal.

## Local review

The billing preview is running at http://localhost:8087/customers using an
isolated copy of the downloaded database. Sign in using the existing billing
credentials. The portal remains at http://localhost:8085. Restart it from the
Terminal with MSG91_AUTHKEY set to activate the replacement handoff code.
Nothing has been deployed to AWS or Netlify.

Both local backends share the private file
`/private/tmp/freshthreads-customer-portal-private/staff-handoff.key` (0600).
The billing preview sets FT_PORTAL_ORIGIN=http://localhost:8085 and
FT_PORTAL_HANDOFF_SECRET_FILE to that file. The portal's default local billing
origin is http://localhost:8087. FT_BILLING_ORIGIN can override it.

For deployment, configure FT_PORTAL_ORIGIN on billing, FT_BILLING_ORIGIN on the
portal, and the same FT_PORTAL_HANDOFF_SECRET (at least 32 characters) or private
FT_PORTAL_HANDOFF_SECRET_FILE on both. Use HTTPS; local-only HTTP is permitted
for loopback. Billing hides the button until the handoff origin/key is configured.
Production portal/session deployment remains separate work; the current portal
server still binds only to loopback. Its read-only snapshot and local profile
storage have not been replaced by production database access.

# Current authentication: MSG91 default web widget

This section supersedes the phone-only test-login notes below. Real phone-only
login has been removed. The project is buildless HTML/JavaScript plus a local
Python backend. The MSG91 default popup sends, resends and verifies the OTP;
our backend must then verify its access token before creating a customer session.

## Server configuration

Set `MSG91_AUTHKEY` in the server process environment. `.env.example` lists the
variable without a value. `.env` and `.env.*` are ignored (the example is kept).
The Python server reads the environment, not a `.env` file automatically. Set
it with your local environment/secret manager; do not paste it into chat, put
it in source, or expose it in browser configuration. The supplied widget ID and
widget token are public client configuration in `msg91-widget.js`.

Start from this website directory with `MSG91_AUTHKEY` set:

```
python3 dev/local_portal.py --db /private/tmp/freshthreads-customer-portal-private/latest.db --billing-math /private/tmp/freshthreads-customer-portal-private/billing_math.py --port 8085
```

Open http://localhost:8085/login.html in a browser. Missing configuration blocks
real login with a clear message; it never enables the old test bypass. Sample
account access remains fictional and cannot grant access to customer records.

## Verification boundary

The client loads `https://verify.msg91.com/otp-provider.js`, falling back to
`https://verify.phone91.com/otp-provider.js`, with one loader promise and one
`initSendOTP` call per page. `exposeMethods` is the boolean `false`. Mobile
identifiers use `91` plus ten digits, without a plus sign. Loading, invalid-code,
expired-code, resend guidance and start-again/change-number states are handled;
resend timers and code entry remain in MSG91's default popup. Starting over
reloads the page to avoid duplicate SDK initialization. No tokens are logged.

`POST /api/customer/v1/auth/msg91` accepts exactly `{accessToken}`. The backend
calls `https://control.msg91.com/api/v5/widget/verifyAccessToken` with
`{authkey: <environment value>, "access-token": <token>}`. It requires an HTTP
200 response with `type: "success"` and an Indian phone identifier in `message`.
Only that verified identifier can select the customer. Missing/expired/rejected
responses, email identifiers, unknown customers and ambiguous customer records
never create a session. No browser-provided phone or decoded JWT is trusted.
The integration uses Python HTTPS directly at runtime with a timeout and no
redirect forwarding; no provider call is made during mocked tests.

Sessions use random HttpOnly, SameSite=Strict cookies, expire after eight hours
and rotate on login. Replay hashes and a local verification attempt limit are
kept in server memory. Logout invalidates the session. Host/Origin checks and
JSON request validation apply. Main-process restart invalidates existing sessions.
The server remains loopback-only, uses the downloaded read-only invoice snapshot,
and keeps profile overrides local. It is not a production deployment. A hosted
release still needs the authenticated API deployed with HTTPS, Secure cookies,
shared session/rate-limit storage and live owning database integration; the
static Netlify site alone cannot run this Python backend.

## Test

- `python3 -m unittest discover -s dev/tests` (includes local HTTP tests).
- `node dev/tests/test_msg91_widget.mjs` (mocked SDK fallback/init/state tests).
- `node dev/tests/test_engagement.mjs` (engagement regression tests).
- Set the server variable and restart, then enter a mobile number you control
  that matches an existing customer. Complete the popup and confirm the account.
- Sign out, then confirm the account requires login. Try an incorrect/expired
  code and resend in the popup; inspect MSG91 Logs for delivery and server-token
  verification. Test customer isolation using separately controlled numbers.
- In MSG91, ensure this widget uses mobile/SMS, the intended template/channel,
  permits your test/production host and has an adequate sending limit/balance.

Automated tests use synthetic identities and mocked provider responses. They do
not send paid OTPs. Live delivery and visual popup testing remain unverified
until the authkey and widget dashboard configuration are available.

Playbook: https://control.msg91.com/app/assets/ai-skills/msg91-otp-widget/SKILL.md
References: `references/web.md` and `references/server.md` in that same folder.

---

# Earlier implementation notes (historical)

# Customer portal — first UI release

Pages: `login.html` and `account.html`. The homepage links to customer login.
Use `account.html?preview=1` for fictional sample invoices. Preview mode does not
create a session and does not call the customer API. Nothing here grants access
to billing records. OTP and the customer API are not implemented or deployed.

The existing Netlify website is retained. No changes to the billing database,
existing invoice calculation, price feed or payment-token routes are required
for this UI preview. Do not expose the staff API or ship database exports.

## API boundary for web and future mobile clients

`portal-api.js` is the web adapter for the proposed `/api/customer/v1` contract.
Implement an authenticated backend and same-origin Netlify proxy before enabling
real login. These are proposed routes, not existing billing endpoints:

- POST `/auth/otp`: `{phone}` in E.164 form; returns `{challengeId}` after dispatch.
- POST `/auth/verify`: `{challengeId, code}`; creates the customer session.
- GET `/account`: returns the structure illustrated in `portal-demo.js`.
- POST `/auth/logout`: invalidates the session; returns 204.

Use server-side authentication and customer ownership checks on every request.
The backend derives the customer from the verified session, never a phone number
or customer ID provided by the client. Web sessions should use Secure, HttpOnly,
SameSite cookies, CSRF protection, rate limits and no-store responses. A future
mobile client can use the same account service with its own session transport.
OTP expiry, resend, recovery and number-change policies remain to be designed.
The web UI currently supports a six-digit code; align this with the selected
provider. Do not enable phone submission until backend protections are ready.

## Invoice response

Use permanent customer IDs independent of phone numbers. Resolve duplicate or
shared numbers explicitly before allowing access. Only return that customer's
records, with money as integer paise and dates as ISO calendar dates. Return
all invoices for this first contract; add server pagination plus a separate
account-wide balance summary if needed as data grows.

Keep the billing backend as the source of invoice and outstanding totals. Map
`invoice_context` / `totals` fields to the customer DTO rather than recreating
billing rules in JavaScript. Include the original invoice number, date, expected
ready date, cancellation status, item descriptions, quantities, rates, discounts,
express charges, total, wallet applied, advances, other payments and amount due.
The sample's other-payments field is illustrative: return it only from payment
records or verified bill-settlement logic, not an assumption about a paid flag.
Wallet credit is the current account balance, distinct from a historical invoice
wallet balance. Explicitly represent unavailable historical values rather than
silently substituting zero. The preview includes unpaid, partially paid,
wallet-paid, paid and cancelled examples. Cancelled invoices do not contribute
to outstanding totals. No order progress or transaction timestamps are invented.

The UI escapes customer and invoice text before rendering. It provides search,
filters, an invoice detail dialog, browser print/save-as-PDF and WhatsApp drafts.
No payment is initiated and no WhatsApp message is sent automatically.

## Local review

Run `python3 -m http.server 8084` from this directory, then open:

- http://localhost:8084/ — homepage entry
- http://localhost:8084/login.html — mobile-number login
- http://localhost:8084/account.html?preview=1 — sample account

Live authentication must never use sample fixtures as a fallback. An unavailable
API shows an error; a 401 returns to login. Before production activation, verify
OTP, customer isolation, account totals against billing, expired sessions, sign
out, responsive layouts, keyboard navigation and printing in a browser.

## Local AWS snapshot test (12 December 2026)

`dev/local_portal.py` runs the portal on loopback with phone-only test login.
The snapshot and AWS billing calculation module live outside the website root
in `/private/tmp/freshthreads-customer-portal-private/`. The snapshot was taken
with SQLite's online backup API and is opened read-only. No changes are sent to
AWS. The local files may be cleared by the OS; obtain another snapshot if needed.

Start from the website directory:

```
python3 dev/local_portal.py --db /private/tmp/freshthreads-customer-portal-private/latest.db --billing-math /private/tmp/freshthreads-customer-portal-private/billing_math.py --port 8085
```

Open http://localhost:8085/login.html and enter an existing customer's 10-digit
phone number. No OTP is required. The local config route activates this UI;
public Netlify deployments do not run this Python server or enable the bypass.
Unknown numbers return a clear error; duplicate normalized customer numbers
require review. No customer list is exposed. Login sessions are scoped to one
customer and held in memory; sign-out and server restarts invalidate them.

The local adapter uses the downloaded AWS `billing_math.totals` implementation.
A paid status is shown as “remaining balance marked paid”, not an invented
payment transaction. Historical invoices rejected by the billing calculation
are listed for review with unavailable amounts, excluded from balance totals.
Phone normalization supports ten digits, a leading zero, and the +91 prefix.
The server binds only to 127.0.0.1, validates Host/Origin and only serves an
explicit list of public assets. Never deploy this test server or expose it
through a tunnel. Implement verified authentication before hosted use.

## Profile editing

The account page includes name, optional email and optional address fields, plus
a read-only phone number. `PATCH /api/customer/v1/profile` accepts exactly
`{name, email, address}` and derives the customer ID from the session. It validates
field types, lengths, required name and email format on the server. The web form
provides save status and a cancel button to restore the last saved values.

For the local AWS snapshot test, edits persist in the private sibling file
`profile-overrides.sqlite3`, never in the downloaded database or AWS. Profile
values are merged into account responses. The UI explicitly identifies local
saves. The sample account changes only in memory for the current visit. No email
verification is performed and email cannot be used as a login credential.
The local override store is test storage, not the future production profile
backend; production must authenticate and apply changes to its owning customer
record. Profile edits do not alter stored invoice/customer associations.

## Time saved insights

The landing screen shows an all-time estimate from delivered, non-cancelled
invoices, independent of payment status and invoice search/filter selection.
The reusable backend calculation is in `dev/time_savings.py` and is returned as
`timeSaved` on the account API. Policy `active-effort-v1` uses provisional,
adjustable assumptions: 3 minutes per steam-ironed item, 6 minutes per kg of wash
& fold, and 15 minutes per kg of wash & iron. These are product assumptions,
not measured or externally validated time savings. The customer can expand the
methodology directly on the card. The headline rounds down to five minutes.

Classify washing before ironing so wash & iron is never counted twice. Use
stored invoice quantity for kg services, never piece counts embedded in the
service description. Match clearly described steam ironing only; ambiguous
misspellings, non-kg washing services, missing/invalid/non-positive quantities,
fractional ironing piece counts and unavailable invoice amounts are excluded.
Machine cycles, drying duration, dry cleaning and shoes are excluded. Sample
fixtures include a matching two-hour illustrative estimate. Run calculation
checks with `python3 -m unittest discover -s dev/tests` from the website folder.

## Contextual engagement preview

`engagement.js` generates rotating approved headlines, service stories and one
soft suggestion based on completed and booked services. The visit counter is
stored in sessionStorage without customer identifiers; repeat account visits
advance the copy even without new invoices. If storage is unavailable, choose
copy randomly. Facts never change with wording. The page shows estimated hours,
not laundry quantities or calculation methodology. No research claim is made.

The backend now returns booked/completed service categories and policy
`active-effort-v2`, adding 15 minutes per billed shoe-service unit as an explicit
provisional product assumption. Dry cleaning and recognisable home-linen
services produce text-only cards. Ambiguous descriptions remain unclassified.
Only delivered services contribute estimated time. Booked, uncompleted services
suppress suggestions for those same services without claiming savings. Monetary
review exclusions still apply. Shoe assumptions should be calibrated before
production. The customer sees only the estimated-hours label.

Stories are shown for all recognised completed services; suggestions avoid
already-booked washing, ironing and shoe care. No-invoice accounts receive
introductory copy without invented personal savings or unsupported research
statistics. WhatsApp links open drafts and never send messages automatically.

### Invoice-based savings correction

At the user's request, estimates now include all non-cancelled invoiced services,
even if delivery is pending. This supersedes the completed-only policy above.
The estimate stays labelled; delivery and payment status do not gate it. Service
stories acknowledge eligible invoiced activity immediately. Hours round to the
nearest tenth; very small positive estimates display “Under 0.1 hours”. The
4.7 kg wash & fold regression case contributes 28.2 minutes, shown as ~0.5 hours.

### Ten-hour engagement threshold

Only display an hours-saved figure once the unrounded estimate reaches 600
minutes. Below that threshold, existing customers get rotating acknowledgement
and encouragement to return, without numbers. New customers retain introductory
copy. Each individual service card also requires its own 600 minutes before
showing a numeric hours badge, even when the combined estimate exceeds ten
hours. Underlying estimates continue accumulating unchanged. Verify boundaries
with `node dev/tests/test_engagement.mjs` from the website folder.

### Three-hour threshold update

The display threshold is now 180 minutes (3 hours), superseding the ten-hour
threshold. Estimates below 3 hours retain the rotating encouragement messages.

## Required release workflow

Save/test locally, commit locally, push to GitHub, verify the remote SHA, then
have AWS fetch and deploy that exact GitHub commit. Never deploy local uncommitted
application files directly to AWS. Keep this unreleased website work on the
customer-portal-preview branch; do not publish the homepage login entry yet.
