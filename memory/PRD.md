# SHREE SAMARTH CONSULTANCY CRM — PRD

## Original Problem Statement
"Make CRM like this and add staff." Screenshots referenced Radiance ERP with modules for Customer List, MIS Report, Payment Type, Company Info, and a Role-Permission matrix.

## User Choices (2026-02)
- Modules: Customers, Agents, Services, Receipts, Daily Status, MIS Report, Payment Types, Company, Staff/Users, Role Permissions
- Auth: JWT-based (Admin + Staff roles)
- Permissions: Granular per-module (View / Add / Edit / Delete / Print / Message / Email)
- Brand: **SHREE SAMARTH CONSULTANCY**
- Export: **Excel** (openpyxl)

## Architecture
- **Backend**: FastAPI + Motor (MongoDB) + PyJWT + bcrypt + openpyxl. Single `server.py` with `/api` router. Auth via `Authorization: Bearer` header (token in localStorage) and httpOnly cookie fallback.
- **Frontend**: React 19 + React Router 7 + TailwindCSS + Shadcn UI + Recharts + Sonner. AuthContext + Protected/AdminOnly guards.
- **Design**: Dark navy sidebar (`#0A1124`), off-white canvas (`#F3F4F6`), teal/ochre accents (`#186A65`/`#C87A2C`), Chivo + IBM Plex Sans typography.

## Core Requirements (Static)
- Admin can manage all data + staff + permissions.
- Staff can be granted per-module CRUD/print/message/email permissions.
- Excel export for every list resource + MIS report.
- Receipts auto-generate Doc No (`CSC/{YYYY}/####`).

## Personas
- **Admin (owner)**: full access, manages staff, permissions, company info.
- **Staff (operator)**: creates customers/receipts, enters daily status, according to granted permissions.

## Implemented (v7.11 — 2026-02-29 · Admin-Only Receipts Excel Export)
- Frontend: `Receipts.jsx` passes `exportName={isAdmin ? "receipts" : null}` so the **Export Excel** button in the toolbar renders only for admins (matches the pattern already used for Customers).
- Backend: `GET /api/export/{resource}` now returns `403 "Admin only"` when `resource == "receipts"` and the caller is not an admin — closes the loophole where a non-admin could still hit the endpoint by URL.
- Verified: admin `curl` returns a valid xlsx (7 KB); staff `curl` returns `403`. UI: admin sees the button, staff (KHUSHI) does not.

## Implemented (v7.10 — 2026-02-29 · Bulk "WhatsApp Ready" Broadcast)
- **Backend**: new endpoint `GET /api/dashboard/ready-for-broadcast` — returns branch-scoped list of receipts whose `status="Completed"` (ready for collection but not yet Delivered), skipping records with no mobile number. Sorted by most recently completed.
- **Frontend**: new component `ReadyBroadcastDialog.jsx` opened from a green **"WhatsApp Ready"** button on the Dashboard header (with pending-count badge). Features:
  - Shared editable message body (default: *"Your document is ready for collection…"*) — personalised greeting `"Hello {customer_name},"` prepended per row at send-time.
  - Checkbox list of all Completed customers (all selected by default) with Select All / Clear All shortcuts.
  - **"Send Next"** button opens ONE `wa.me` tab per click — stays inside the user gesture so browser popup blockers never fire.
  - Per-row **Send** button + **Skip** shortcut. Sent rows are marked green and greyed out. Progress counter (`X / Y sent`) + Reset Progress option.
- Verified end-to-end via Playwright: dialog opens with the correct count badge, "Send Next" pops a `wa.me` tab with `"Hello {name},\nYour document is ready…"`, progress increments and row turns green.

## Implemented (v7.9 — 2026-02-29 · Editable WhatsApp Reminder Modal)
- New reusable `WhatsAppMessageModal` component (`/app/frontend/src/components/WhatsAppMessageModal.jsx`) with editable textarea, Reset-to-default and Send-via-WhatsApp actions. Exports a `buildCollectionReadyMessage(customerName)` helper that returns the personalised default text: *"Hello {name},\nYour document is ready for collection. Please visit our office between 10:00 AM to 7:00 PM at your convenience to collect it."*
- Wired into **every** WhatsApp trigger point in the CRM — the old service-specific / balance-mention templates were removed to keep customer-facing text uniform and privacy-safe:
  - **Overdue Follow-Ups** dialog (Dashboard)
  - **Daily Assigned Service** — button appears on `Completed` rows
  - **Follow-Up** page (list rows)
  - **Pending Reminders** dialog
  - **Urgent Work** dialog
  - **Document Pending** dialog
  - **Dashboard search results** (row-level WA button)
- Phone number handling: mobile is used as-is (only non-digit characters stripped) — country code must already be stored on the record if required.
- Verified via Playwright: every entry point opens the modal, default template pre-fills with the customer name, edit/reset/cancel/send-via-WhatsApp all working.

## Implemented (v7.8 — 2026-02 · Removed Data Fetch Limits)
- Removed the previously-hardcoded `to_list(2000/5000/10000/20000)` limits on every customer-facing list & export endpoint. Replaced with `to_list(length=None)` (Motor's "return all matching docs").
- Endpoints affected: `/receipts`, `/customers`, `/agents`, `/services`, `/payment-types`, `/mis-report`, `/dashboard/*` (services & receipts details, aging buckets), `/reports/branch-wise`, `/reports/operator-wise`, `/reports/service-summary`, `/reports/staff-summary`, `/export/{resource}`, `/export-pdf/{resource}`.
- Login sessions & attendance retain their existing 5,000 / 20,000 caps (already high for those modules).
- **Note:** Very large datasets (10k+ rows) will make pages slower to load. Recommend using the date-range filter + search box first, then paginating the filtered result.

## Implemented (v7.8 — 2026-02 · Removed Data Fetch Limits)
- Removed all hardcoded `to_list(N)` caps (2000 / 5000 / 10000 / 20000) on customer-facing list & export endpoints. Replaced with `to_list(length=None)` (Motor's "return all matching docs").
- Endpoints affected: `/receipts`, `/customers`, `/agents`, `/services`, `/payment-types`, `/mis-report`, `/dashboard/*` (services & receipts details, aging buckets), `/reports/branch-wise`, `/reports/operator-wise`, `/reports/service-summary`, `/reports/staff-summary`, `/export/{resource}`, `/export-pdf/{resource}`, `/daily-assigned-service`, `/daily-login-service`, `/bank-transactions`, `/bank-transactions/export`, `/bank-transactions/export-pdf`.
- Login sessions (5,000) & attendance (20,000) retain existing caps — already high enough for those modules.
- **Note:** Very large datasets (10k+ rows) will make pages slower to load. Recommend using the date-range filter + search box first, then paginating the filtered result.
- Regression tested post-recovery: receipts/customers/agents/services/mis-report endpoints return data correctly; receipt PDF generates as before (1MB, 1 page with services directory).

## Implemented (v7.7 — 2026-02 · Receipt Directory — Icons + Reordered Items)
- Installed DejaVu Sans (bold) for Unicode symbol rendering. Registered as `IconFont` in the receipt PDF generator with a Helvetica-Bold fallback.
- LEGAL SERVICES column now shows **⚖ LEGAL SERVICES**, **☎ Contact: 9209463396**, and ends with **✓ Home Visit Service Available** (bold green).
- PROPERTY CONSULTANT column reordered per user's exact sequence: Residential & Commercial Property → Property Documentation Guidance → Sale → Purchase → Rent → Flat → Shop → Plot → Property Valuation → Legal Verification of Property → Site Visit & Consultation → End-to-End Property Support → ✓ Home Visit Service Available. Header: **⌂ PROPERTY CONSULTANT**, **☎ Contact: 9833852433**. Removed "Loan Assistance & Tie-up".
- Footer line: **⌘ Website: www.sconsultancy.in | Thank you for choosing …**.
- Verified via pdfplumber text extraction: all icons (⚖ ⌂ ☎ ✓ ⌘) render correctly.

## Implemented (v7.6 — 2026-02 · Single-Page Receipt with Services Directory + Office Hours)
- Rebuilt the customer receipt PDF to fit **everything on one A5 page**: receipt block + Office Hours line ("Mon to Sun, 10:00 AM to 8:00 PM") + two-column services directory + website & thank-you footer.
- Removed ONLINE SERVICES column per user request.
- Updated PROPERTY CONSULTANT list with new items: Property Documentation Guidance, Loan Assistance & Tie-up, Legal Verification of Property, End-to-End Property Support, plus Home Visit Service Available (bold).
- LEGAL SERVICES column unchanged (12 items, Contact 9209463396). PROPERTY column (14 items, Contact 9833852433). Compact 6.5pt body + tight padding fits it all on page 1.

## Implemented (v7.5 — 2026-02 · Services Directory on Customer Receipt PDF)
- Customer-receipt PDF (`GET /api/receipts/{id}/pdf`) now spans 2 pages. Page 1 is the existing branded A5 receipt (unchanged). Page 2 is a 3-column "Our Services Directory":
  - **LEGAL SERVICES** (Contact 9209463396): Sale Agreement, Registered Rent Agreement, Partnership Deed, Gift Deed, Release Deed, Will Deed, Power of Attorney, NOI, Newspaper Notification, ITR Filing, Trust Registration, Society Registration.
  - **ONLINE SERVICES** (Contact 9067753683): PAN Card, Gazette Notification, Residence / Domicile / Senior Citizen / Income / Non-Creamy Layer certificates, Smart Aadhaar, Udyam (MSME), Gumasta, FSSAI, Passport Assistance, Electricity Bill Name Transfer, Life Certificate.
  - **PROPERTY CONSULTANT** (Contact 9833852433): Sale, Purchase, Rent, Flat, Shop, Plot, Residential & Commercial Property, Documentation, Valuation, Loan Assistance, Site Visit & Consultation, **Home Visit Service Available**.
  - Footer line: Website: www.sconsultancy.in
- Each column has a colour-coded header (navy / teal / ochre) matching the brand palette.
- Verified via pdfplumber text extraction: all headers, contact numbers, and website confirmed on page 2 of the generated receipt PDF.

## Implemented (v7.4 — 2026-02 · Export Urgent Work to Excel / PDF)
- Added Excel and PDF download buttons directly inside the Urgent Work dialog on the Dashboard.
- Backend: `GET /api/urgent-work/export` (Excel — 11 columns: Sr, Doc No, Date, Customer, Mobile, Service, Operator, Status, Amount, Balance, Urgent Reason + TOTALS row) and `GET /api/urgent-work/export-pdf` (landscape A4, branded header, totals footer with Amount + Balance sums). Both use the same branch-scoped query as `GET /api/dashboard/urgent` (is_urgent=true, status ≠ Delivered).
- Verified end-to-end: Excel returns 5.1KB with correct headers/rows/TOTALS; PDF returns 2.5KB with valid `%PDF-` magic; buttons visible in dialog next to Refresh.

## Implemented (v7.3 — 2026-02 · Rows-per-page Selector)
- Added a "Rows per page" dropdown to the shared `<Pagination>` component with options `25 / 50 / 100 / 200 / 500`. Default remains 50. Each list page independently maintains its own page-size choice (client state); changing it auto-resets to page 1.
- Rolled out to every paginated page: Customers, Agents, Services, Receipts, MIS Report, Service Report, Staff Report, Daily Assigned Service, Daily Login Service, Daily Status (both tables), Branches, Payment Types.

## Implemented (v7.2 — 2026-02 · Pagination — 50 per page)
- Added a reusable `<Pagination>` component + `usePagination` hook (`/app/frontend/src/components/Pagination.jsx`). Client-side, 50 records per page, page numbers `1, 2, 3, … N` with First / Prev / Next / Last buttons and a compact ellipsis for large sets. Auto-resets to page 1 whenever the search / filter key changes.
- Wired into every list page requested: **Customers, Agents, Services, Receipts, Daily Assigned Service, Daily Login Service, MIS Report (both normal + Balance views), Service Report, Staff Report, Daily Status (Service Details + Receipt Details)**. Also propagates through the shared `makeResourcePage` factory used by Branches / Payment Types.
- Downloads (Excel / PDF) unchanged — they continue to hit the export endpoints with the full filter set, so the entire filtered dataset is exported (not just the visible page). Filter/search/date changes still apply first, then pagination slices the result.

## Implemented (v7.1 — 2026-02 · Notice Popup on Every Login)
- Fixed bug where the Important Notice popup only appeared once per browser session. Now, on every fresh login (login() clears `notice_dismissed_*` keys from sessionStorage), the popup re-appears while `active=true`. Dismissal key also includes `updated_at`, so if admin edits or re-activates the notice, the popup re-triggers even mid-session. Admin users still don't see their own notice.

## Implemented (v7 — 2026-02 · BALANCE Option in MIS Report)
- MIS Report page now has a **"Balance"** entry in the subtype dropdown AND a separate **"Only Pending Balance"** checkbox — either activates the balance-only view.
- Balance view renders a simplified 7-column table (Customer, Mobile, Doc No, Service, Total, Paid, Balance) with a red "Pending Balance Totals" footer.
- Backend endpoints `GET /api/mis-report`, `GET /api/export/mis-report`, `GET /api/export-pdf/mis-report` all accept `balance_only=true` and filter `{"balance": {"$gt": 0}}`. Excel + PDF exports switch to the same simplified 7-column layout and use a "Pending Balance" PDF title.

## Implemented (v6 — 2026-07-25 · Document Pending on Dashboard)
- New "Document Pending" red button on Dashboard header (admin/branch/manager) with live count badge. Clicking opens a dialog listing every service where an operator has saved a Remark (Pending Reason) on the Daily Assigned Service page and status is still Pending / In Progress. Branch-scoped so each branch sees only its own hold list.
- Table columns: Date, Doc No, Customer, Mobile, Service, Application ID, Assigned To, Login By, Pending Reason (red-highlighted), Actions (Call / WhatsApp with pre-filled reminder message).
- Backend: `GET /api/dashboard/document-pending` with `branch_scope_query()`; filters `remark_1` non-empty and status in {Pending, In Progress}, excludes Receipt-type rows.

## Implemented (v5 — 2026-07-25 · SHREE SAMARTH Marketing Website)
- Built the public marketing website at `/` — premium corporate design (navy `#0B2E5C`, teal `#186A65`, gold `#C89B4A`, Playfair + Poppins fonts) with sections: Sticky Header, Hero (with CTAs & stats), About+Property Hubs, Legal Services (17 cards), Government Services (17), Property Hubs services (8), Why Choose Us + 5-step Process Timeline, 6 Testimonials, 10-question FAQ, Contact (info + Google Map iframe + form), Footer.
- Floating WhatsApp/Call/Back-to-Top buttons.
- SEO: updated `index.html` with title, description, keywords, OG tags, Playfair/Poppins Google fonts.
- CRM moved from `/` to `/app/*` (all sidebar links, Layout, Login redirect updated). Marketing site now lives at `/`. Public `/receipt/:id` and `/login` unchanged. Fallback `*` redirects to `/app`.
- Backend: added `POST /api/inquiries` (public, no auth) and admin `GET/PATCH /api/inquiries` for Website Inquiries inbox. New sidebar item "Website Inquiries" (admin/manager/branch) at `/app/inquiries` with filter tabs (new/contacted/closed/all), Call/WhatsApp/Email quick-actions, Mark Contacted / Close buttons.

## Implemented (v4 — 2026-07-24 · MIS Report Bug Fix)
- **Fixed**: MIS Report PDF/Excel export was ignoring the date-range picker and dumping every transaction. Now both endpoints (`/api/export-pdf/{resource}` and `/api/export/{resource}`) accept `rng`, `date_from`, `date_to`, `type`, `branch_id` and apply them via the shared `_range_dates()` helper + `branch_scope_query()`.
- **Added**: TOTALS row + Total Amount / Advance / Paid / Balance / Records summary line in the PDF footer. Excel now also has a TOTALS row.
- **Frontend**: MISReport.jsx auto-syncs the date pickers when a preset range (Today, Yesterday, This Month, etc.) is chosen; PDF and Excel download buttons now pass the full filter set.
- Tested by testing_agent (7/7 pass) against `/app/backend/tests/test_mis_report_export.py` regression suite.

## Implemented (v3 — 2026-07-24)
- **Receipt PDF Download** (A5 = A4 half-page): `GET /api/receipts/{id}/pdf`. Header auto-picks the *branch* details (name / address / mobile / email / working hours) when the receipt has a `branch_id` OR when a branch user is downloading; falls back to company profile. Shows short receipt number (`0014` instead of `CSC/2026/0014`), customer name, mobile, service, status, amount table (Service / Advance / Paid / Balance Due), and payment type. Frontend Receipts row has a blue Download-PDF button + auto-prompt after save. Public ReceiptView + WhatsApp share also use the short receipt number.
- **Login Hours Report**: new sidebar item "Login Hours" (admin/manager/branch). Tracks all logins in `login_sessions` collection with `login_at`, `last_active_at`, `logout_at`, `duration_seconds`. AuthContext heartbeats every 60s so still-open sessions keep ticking. `GET /api/reports/login-hours?date_from&date_to` returns per-user per-day aggregation with role filter tabs, live ONLINE badge, and 30s auto-refresh.

## Implemented (v2 — 2026-07-23)
- **15-Day Pending Reminders Popup** (Dashboard): auto-triggers every 15 days per user (localStorage-gated) for Admin/Branch/Manager roles. Lists customers with balance > 0 and doc_date older than 15 days. Row actions: WhatsApp deep-link, Mark Contacted (7-day suppression), Snooze 15 days.
- Header button "Pending Reminders" with live count badge for manual open.
- **Aging Buckets Widget** (Dashboard): shows outstanding balance grouped by 0-15 / 15-30 / 30-60 / 60+ day buckets with counts + amounts + Total Outstanding. Buckets ≥15d are clickable and open the Pending Reminders dialog pre-filtered to that bucket's min_days threshold.
- Backend: `GET /api/dashboard/pending-reminders`, `POST /api/dashboard/pending-reminders/{id}/action`, `GET /api/dashboard/aging-buckets` (all branch-scoped, role-gated).

## Implemented (v1 — 2026-02-23)
- JWT auth with seeded admin (`admin@shreesamarth.com / admin123`)
- Dashboard with 4 stat cards, 7-day revenue bar chart, recent receipts
- Full CRUD: Customers, Agents, Services, Payment Types, Daily Status, Receipts, Users/Staff
- Company profile (admin-only edit)
- Role Permissions matrix (15 modules × 7 actions) with row/column bulk toggles; admin auto-full-access
- MIS Report with date range + Excel export
- Excel export endpoint for every resource
- Backend tests: 100% pass on all 15+ endpoints; admin-only route protection verified

## Implemented (v21 — 2026-07-29 · Permission-gating bug fix — admin-only auto-bypass)
- **User bug**: Branch users could edit/delete receipts and see Aging Buckets/Urgent Work etc. even without explicit permission grants. Root cause: several code paths auto-bypassed both `admin` AND `branch` roles.
- **Fixes applied**:
  - Frontend `Receipts.jsx` — both edit/delete button renders (main list AND collect-balance dialog) now gate on `role === 'admin'` only. Buttons show `opacity-40 pointer-events-none cursor-not-allowed` with helpful tooltip when disabled.
  - Frontend `Dashboard.jsx` — `canSeeAging` and `canFlagUrgent` now admin-only auto-bypass; branch users need `Collection Health.view` / `Urgent Work.edit` explicitly.
  - Frontend `AssignedService.jsx` — `canChangeOperator` / `canChangeStatus` / `canFlagUrgent` — admin-only bypass.
  - **Backend `user_has_perm()`** (single-point fix, `server.py:1472`) — now only admin auto-bypasses. Branch and every other role must have explicit permission.
  - Backend `PUT /api/receipts/{id}` and `DELETE /api/receipts/{id}` — added `403` server-side guard.
- **Testing (testing_agent)**: iteration_5 = **100% pass** on 6 backend scenarios (branch without perm → 403 · admin → 200 · branch WITH granted perm → 200) + iteration_3 = 100% frontend confirmed.

## Implemented (v20 — 2026-07-29 · Login Notice Popup)
- Admin can compose an **Important Notice** that pops up on the first page for staff / branch users after each login.
- New sidebar entry **"Notice"** (admin-only route `/app/notice`) — toggle ON/OFF, edit multi-line message, live preview. Stamps `updated_by` and `updated_at`.
- Backend: `GET/PUT /api/settings/notice` (single-doc `settings` collection with id="notice"). Admin/branch or `Notice.edit` permission required to update; anyone authenticated can read.
- New reusable `NoticePopup` component mounted in `Layout` — fetches notice, shows once per browser session (session-storage keyed by user id/email), skipped for admin users. Dialog cannot be closed by escape/outside click — user must click "I Understand — Continue".
- Added **`Notice`** module to Role & Permissions matrix (now 24 modules).

## Implemented (v19 — 2026-07-29 · Auto-Customer + Empty amount fields)
- **Backend auto-upserts customer on receipt save** — when a Service/Receipt is created or updated with a customer name + mobile, the Customers collection gets an entry automatically. Matches by mobile first, then account name; existing customers are patched, not overwritten. Silently skipped when name or mobile is missing.
- Applied to both `POST /api/receipts` and `PUT /api/receipts/{id}`.
- **Receipts form** — number fields (`amount`, `fee`, `balance`, `advance`, `paid_amount`, `cur_500/200/100/50`) now default to empty string instead of `0`, so operators can type directly without clearing the leading zero.
- **Customer search** — Customers page already had `?q=` search wired to the backend (regex over `account`, `mobile`, `email`, `gst`, `pan`, `display_name`). Verified end-to-end: search by name and by mobile prefix both return the auto-created record.

## Implemented (v18 — 2026-07-28 · Login Hours "Today" quick view)
- New **Today** preset button (emerald) at the top of Login Hours — one-click sets From/To to today (IST) so the whole page focuses on today's activity.
- New **"Only Today"** stat card added next to Total Time — shows aggregated logged-in hours across all staff for today (auto-refreshes with the 30s tick).
- New **Today** column in the sessions table — for rows dated today it shows the row's total elapsed time (green for still-online users, black for logged-out).
- IST-based today calculation (was UTC) so the button matches the backend's IST session date.

## Implemented (v17 — 2026-07-28 · Direct-Delivered Cascade + No Auto-PDF + Edit/Delete gating)
- **Service/Receipt "direct-Delivered" cascade**: when a receipt is created (POST) or updated (PUT) with `status=Delivered`, backend now auto-fills `in_progress_date` + `completed_date` + `delivered_date` = `doc_date` (or today) — so walk-in immediate deliveries reflect correctly on Daily Assigned Service. Same cascade for direct `Completed` (fills In Progress + Completed).
- **Removed auto-download PDF prompt** after saving a Service/Receipt (Receipts.jsx). PDF is still available on demand via the row's Download icon.
- **Role-permission gated Edit / Delete** on Receipts list — buttons now grey-out & tooltip explain when the current user lacks `Receipt.edit` or `Receipt.delete`. Admin/branch bypass. Admin controls this via **Role Permissions** matrix.

## Implemented (v16 — 2026-07-28 · Collector Name Lock + In-Progress Auto-Stamp)
- New receipt field **`collector_name`** — captured during delivery. Once saved, the field is **locked**: only admin/branch can overwrite it. Auto-stamps `collector_saved_at` and `collector_saved_by`.
- `PATCH /api/receipts/{id}/status` now **requires `collector_name`** when moving to `Delivered` (400 if missing).
- `PUT /api/receipts/{id}` now also auto-stamps `in_progress_date`, `completed_date`, `delivered_date` on first status transition — so clicking **Start Work** with an App ID reliably populates the In-Progress column on Daily Assigned Service.
- Daily Assigned Service table has a new **Collector** column:
  - Empty state → text input + Save button (staff can type, save-locks it).
  - After save → shows name badge with lock indicator and hover tooltip showing `saved_by` and `saved_at`.
- Status dropdown → picking "Delivered" without a collector prompts inline for the collector name before submitting.
- Change Status permission (existing) continues to gate the entire status dropdown — admin uses Role & Permissions to grant/deny per role.

## Implemented (v15 — 2026-07-28 · Staff Attendance)
- New **`attendance`** MongoDB collection. Each staff login **auto-inserts a `present` record** for today (idempotent — only if no manual override exists).
- Admin / branch / anyone with `Attendance.edit` can override:
  - **✓ Present** — one-click tick
  - **✕ Absent** — reason required (preset chips: Sick leave · Personal work · Family function · Casual leave · Half-day · Not informed)
- New page `/app/attendance` — sticky-header matrix: Staff × Days with clickable cells, colour-coded (emerald=present, red=absent, grey=none). Per-staff P/A totals in right-hand columns.
- **Range presets**: This Month · This Quarter · Last 30 Days · Custom (from/to dates).
- **Excel export** (`/api/export/attendance`) and **PDF export** (`/api/export-pdf/attendance`) — includes date range, staff name, role, status, reason, marked-by, and a TOTAL row (Present/Absent counts).
- Added **`Attendance`** module to Role & Permissions matrix (now 23 modules). Admin gates access via `Attendance.view` (see) and `Attendance.edit` (override).

## Implemented (v14 — 2026-07-28 · Clear Pending Reminder)
- New `reminder_cleared` boolean on receipts. Pending Reminders widget hides items where `reminder_cleared=true`.
- `POST /api/dashboard/pending-reminders/{id}/action` accepts two new actions: `clear` (hides row until un-cleared) and `unclear` (restores it). Stamps `reminder_cleared_at` and `reminder_cleared_by`.
- PendingRemindersDialog gets a per-row **Clear** button (outlined, next to Snooze 15d) with confirmation prompt.
- Documented in footer: "Rows are cleared automatically once fully paid. Use **Clear** to hide until un-cleared. Snooze 15d hides temporarily."
- **Consistency across dashboard alerts**: Document Pending, Urgent Work, and Pending Reminders now all share the pattern — item stays visible until admin/branch/manager clicks Clear (or the underlying condition resolves — payment received / status Delivered / no more remark).

## Implemented (v13 — 2026-07-26 · Clear Document Pending)
- New `document_pending_cleared` boolean on receipts. Document Pending widget on Dashboard now hides items where `document_pending_cleared=true`.
- New `PATCH /api/receipts/{id}/document-pending/clear {cleared: bool}` — admin / branch / manager (or anyone with `Receipt.edit`) can dismiss an item; setting `cleared: false` restores it.
- DocumentPendingDialog gets a per-row **Clear** button (with confirmation prompt), optimistic UI removal, and dashboard count refresh via `onCountChange`.
- Urgent Work already had per-row Clear Urgent (unchanged) — persists on dashboard until cleared or status → Delivered.

## Implemented (v12 — 2026-07-26 · Progress dates + Search)
- New receipt fields **`in_progress_date`**, **`completed_date`**, **`delivered_date`** — stamped (IST) on first status transition, preserved on subsequent changes. Populated by `PATCH /api/receipts/{id}/status`.
- Daily Assigned Service and Daily Login Service tables show three new columns: **In Progress**, **Completed**, **Delivered** — right after Status, before the Action buttons.
- Both pages now expose a **search box** (name / mobile / doc no / application id) — 350 ms debounce, clear button (`×`), sends `q=` to backend which regex-searches (branch-scoped).
- Backend endpoints `/daily-assigned-service` and `/daily-login-service` accept optional `q` param.

## Implemented (v11 — 2026-07-26 · Urgent reason + Role permission)
- Urgent flag now requires a **reason** — new `urgent_reason` field on receipts, enforced 400 error if empty. `PATCH /api/receipts/{id}/urgent {is_urgent, urgent_reason}`.
- New reusable `UrgentReasonDialog` component with 5 preset chips (customer travelling, medical, deadline, VIP, government interview) + custom textarea.
- Reason displayed inline under the Doc No in Daily Assigned Service and Dashboard search rows, and as a dedicated column in the Urgent Work dashboard dialog (with `line-clamp-2` + full-text tooltip).
- New **`Urgent Work`** module in Role & Permission matrix (total = 22 modules). Backend endpoints gated: view for `/dashboard/urgent`, edit for `PATCH /urgent`. Admin / branch / manager auto-bypass.
- Frontend also hides the toggle button for users without `Urgent Work.edit` (they still see the red badge if flagged, read-only).

## Implemented (v10 — 2026-07-26 · Urgent Work flag)
- New `is_urgent` boolean field on receipts (persisted). Toggle via `PATCH /api/receipts/{id}/urgent`.
- New `GET /api/dashboard/urgent` returns branch-scoped count + items where `is_urgent=true` and status != Delivered.
- Dashboard header: **"Urgent Work"** button (deep red, alarm icon, pulsing count badge) next to Pending Reminders. Opens dialog listing urgent items with quick actions (call / WhatsApp / clear urgent flag).
- Dashboard search results: new leading toggle column — click alarm icon to mark/unmark URGENT. Urgent rows highlighted with `bg-red-50`, urgent badge pulses.
- Daily Assigned Service table: same urgent toggle column, urgent rows highlighted with red-50 background + red left border.
- Bill No display now uniformly zero-padded to 7 digits everywhere (`CSC/2026/0020` → `0000020`) via shared `formatBill` util.

## Implemented (v9 — 2026-07-26 · Change Password + Mobile-friendly)
- Added self-service **Change Password** dialog reachable from the top-right user menu on every page (works for admin, staff, and branch logins). Backend: `POST /api/auth/change-password` verifies current password + enforces 6-char minimum.
- Full **mobile-friendly layout**: sidebar becomes an off-canvas drawer with hamburger + backdrop on `< md`. Header condenses (short brand label, avatar-only), h1 shrinks, page padding reduced. Cards stack in 2-col grid on mobile.
- Users page continues to allow admin edits of staff name / email / password / role / phone / status (was already in place).
- Bank Transactions Excel & PDF exports now include `Saved At` column (YYYY-MM-DD HH:MM:SS IST) right after `Date`.

## Implemented (v8 — 2026-07-26 · Extended Role & Permission matrix)
- Added 6 new modules to the Role & Permission matrix: `Bank Transactions`, `Collection Health` (Aging Buckets widget), `Service Report`, `Staff Report`, `Change Assigned Operator`, `Change Status`.
- Route guards updated: `bank-transactions`, `service-report`, `staff-report` now use `RequireView` bound to their own modules (staff can be granted access without needing "MIS Report" or manager role).
- Dashboard **Aging Buckets** widget now hidden unless the user has `Collection Health.view` (or is admin/branch).
- Daily Assigned Service: operator-override dropdown gated by `Change Assigned Operator.view`; status-override dropdown gated by `Change Status.view` (staff read-only otherwise).
- Role Permissions screen remains `AdminOnly` (only admin can modify permissions).

## Implemented (v7 — 2026-07-26 · Bank Transactions polish)
- Bank Debit Name & Bank Credit Name on the OUT (Payment for Service Fees) form are now dropdowns populated from the already-added Banks list, preventing free-text drift.
- Excel & PDF exports for Bank Transactions now include a **`Sr. No`** column before the Date and a bold **`TOTAL AMOUNT`** row at the bottom that sums all `amount` values in the current filter range (works for IN, OUT, and combined views).

## Test Credentials
See `/app/memory/test_credentials.md`.
- Admin: `digital2csc@gmail.com` / `laptopM@459`

## Backlog / Next Actions
- **P1**: Twilio SMS auto-reminders for balances older than 7 days (requires user's Twilio Account SID / Auth Token / sender number — call `integration_playbook_expert_v2` before coding).
- **P2**: "Send WhatsApp" reminder button on each Search Service result row for overdue balances.
- **P3**: Refactor monolithic `/app/backend/server.py` (~2500 lines) into a `/routes` directory (tech debt).
- **P2**: Two-factor login for admin.
