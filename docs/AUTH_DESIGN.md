# Authentication & Authorization — Design Document

**Project:** Pakwan — multi-brand cloud kitchen platform
**Scope:** How identity, sessions, passwords, roles and access control work end-to-end.
**Status:** Implemented and verified by the test suite (`apps/accounts/tests.py`, 73 tests green).

---

## 1. Principles

| # | Principle | How it is honored |
|---|-----------|-------------------|
| 1 | **Server-side enforcement only.** Every access decision is made in Python (view decorators / service-layer checks). Hiding a nav link in a template is *presentation only* and is never trusted. | `apps/accounts/decorators.py` guards every staff view; templates only decide what to *show*. |
| 2 | **One user, one explicit role.** A single `role` field drives everything — no overlapping flag soup, no group/permission drift to audit. | `accounts.User.role` (`accounts/models.py`). |
| 3 | **Fail closed.** Unknown state ⇒ deny. Wrong role ⇒ 403; no session ⇒ redirect to login. | `role_required()` — `decorators.py:28`. |
| 4 | **Django batteries for security primitives.** Password hashing, session rotation, CSRF, login form semantics come from `django.contrib.auth`, not custom code. | `AbstractUser`, `AuthenticationForm`, `UserCreationForm`, `login()/logout()`. |
| 5 | **Roles are never client-supplied.** Self-service registration can only ever create a Customer; role assignment is an admin-panel action. | `RegisterForm.save()` forces the role (`forms.py:72`). |
| 6 | **Guest commerce, protected checkout.** Browsing and cart-building work anonymously; anything that creates money movement (checkout, payment initiation, order history) requires a session. | `orders/views.py` decorator map (§7). |

---

## 2. The user model and roles

### 2.1 Model

`apps/accounts/models.py` — `class User(AbstractUser)`, wired via
`AUTH_USER_MODEL = "accounts.User"` (`config/settings.py:123`).

Custom fields:

| Field | Purpose |
|---|---|
| `email` | **Unique** (case-normalized to lowercase). Primary contact channel for order receipts. |
| `role` | Single role value, `db_index=True`, default `customer`. Drives every permission decision. |
| `phone` | Optional, digits-only, used for delivery coordination. |
| `address` | Optional default delivery address, prefills checkout. |

Convenience properties (used in views and templates): `is_customer`, `is_rider`,
`is_kitchen_staff` (kitchen **or** management), `is_management` (admin/superadmin),
`is_superadmin`, `initials` (avatar fallback).

Rule: `is_superuser=True` ⇒ role forced to `superadmin` on save — the Django
superuser can never accidentally hold a lesser role.

### 2.2 The five roles

| Role value | Label | Intended holder | Home after login |
|---|---|---|---|
| `customer` | Customer | People ordering food | Storefront (`/`) |
| `kitchen` | Kitchen Staff | Line cooks at a brand kitchen | `/kitchen/` queue |
| `rider` | Rider | Delivery riders | `/delivery/` board |
| `admin` | Administrator | Brand/managers, dispatch, catalog & promos | `/manage/` console |
| `superadmin` | Super Administrator | Platform owner (also any Django superuser) | `/manage/` console |

Roles are defined once as `User.Roles(TextChoices)` and consumed everywhere as
plain strings via the role bundles (§6) — no string literals scattered across apps.

---

## 3. User registration

**Route:** `GET/POST /accounts/register/` → `accounts.views.register_view` (`views.py:16`)
**Form:** `RegisterForm` (`accounts/forms.py:21`), extends Django's `UserCreationForm`.

### Flow

1. Already-authenticated visitors are bounced to the storefront — no re-registration.
2. `POST` validates on the server:
   - **Username/password pair** — Django's `UserCreationForm` machinery: username
     availability, `password1 == password2`, and every validator in
     `AUTH_PASSWORD_VALIDATORS` (§5.2) run against `password1`.
   - **Email** — `clean_email()`: stripped, lowercased, then rejected with
     *"An account already exists with this email address"* on a **case-insensitive**
     (`iexact`) hit. Combined with the model-level `unique=True`, duplicates are
     impossible even under a race.
   - **Phone** — `clean_phone()`: optional, but if present must be digits only
     (spaces/hyphens tolerated, letters rejected).
   - Names/address are optional free text with autocomplete-appropriate widgets.
3. `save()` sets `role = User.Roles.CUSTOMER` **in code** — the form has no role
   field, so no tampered POST can mint a staff account.
4. The user is **logged in immediately** (`login(request, user)`) — Django rotates
   the session key at this point, defeating session-fixation.
5. **Guest cart merge:** anything the visitor added to their cart before
   registering (kept in `request.session`) is merged into their persisted DB cart
   by `CartService.merge_session_cart` — the session survives login, so no
   pre-signup work is lost.
6. Success message + redirect home.

### Why no email-verification gate (yet)

Registration is usable immediately, and email is unique but *unproven*. The
hardening roadmap (§9) adds a confirmation loop; blocking first purchase on it
was judged worse for a demo-scale deployment than an unverified email address.

---

## 4. Login and logout

### 4.1 Login

**Route:** `GET/POST /accounts/login/` → `accounts.views.login_view` (`views.py:37`)
**Form:** `PakwanAuthForm(AuthenticationForm)` — Django's proven credential
checker (hash comparison in constant time, inactive-user rejection, error
messages that don't reveal *which* of username/password was wrong), restyled
with Pakwan labels/placeholders.

Flow on successful POST:

1. `login(request, user)` — new session id issued (fixation defense).
2. Guest session cart merged into the DB cart (`CartService.merge_session_cart`).
3. **Redirect decision, in priority order:**
   1. `next` parameter from POST or GET — honored **only if** it starts with `/`
      and does **not** start with `//` (blocks `//evil.example` protocol-relative
      and `https://evil.example` open redirects; relative paths stay on-site).
   2. Role-based landing: `is_management` → `/manage/`, `is_kitchen_staff` →
      `/kitchen/`, everyone else → storefront `/`.
   3. Fallbacks are governed by `LOGIN_URL = "accounts:login"`,
      `LOGIN_REDIRECT_URL = "home"` (`settings.py:124-126`).

### 4.2 Logout

**Route:** `POST /accounts/logout/` → `accounts.views.logout_view` (`views.py:62`)

- **POST-only** (`@require_http_methods(["POST"])`) — a logout link in an email or
  `<img src>` cannot log a user out, and the POST carries the CSRF token.
- Calls Django `logout()` (destroys session data, rotates cookie), flash message,
  redirect to storefront (`LOGOUT_REDIRECT_URL = "home"`).
- Every template renders this as a small `<form>` button, never a bare link.

### 4.3 Session mechanics

- Standard Django cookie sessions; session id rotates on every login/password change.
- Session age = Django default (2 weeks idle sliding). Cart-in-session survives.
- **Production posture** (`settings.py:192-200`, all enabled when `DEBUG=False`):
  `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`,
  30-day HSTS (+preload), `X_FRAME_OPTIONS = DENY`, nosniff. Cookies are
  intentionally not `HttpOnly=False` anywhere; CSRF middleware is never bypassed
  (all mutating views are POST-only or POST-scoped).

---

## 5. Password management

### 5.1 Storage

PBKDF2-SHA256 with a per-password salt and a very high iteration count — Django's
default hasher chain, unchanged (`PASSWORD_HASHERS` not overridden on purpose:
upgrades arrive with Django upgrades).

### 5.2 Password policy — `config/settings.py:112-118`

`AUTH_PASSWORD_VALIDATORS` applies to **both** registration and any future
password-change surface:

| Validator | Rule |
|---|---|
| `UserAttributeSimilarityValidator` | Rejects passwords similar to username/email/name. |
| `MinimumLengthValidator` (`min_length: 8`) | 8 characters minimum. |
| `CommonPasswordValidator` | Rejects the top-20k leaked password list. |
| `NumericPasswordValidator` | Rejects all-digit passwords. |

### 5.3 Change password (self-service, logged in)

**Route:** `POST /accounts/profile/password/` → `accounts.views.change_password_view` (`views.py:98`)

1. `@login_required` + POST-only. Rendered from the profile page.
2. **Re-authentication:** `check_password(current)` must pass — a stolen
   laptop/abandoned tab cannot hijack the account without the current password.
3. New password must equal its confirmation and be ≥ 8 characters (field-level
   mirror of the policy above).
4. `set_password()` re-hashes; `update_session_auth_hash(request, user)` keeps the
   user's *current* session logged in after the hash change — password rotation
   without surprise logouts, while **other** sessions are invalidated by the hash
   change (Django invalidates sessions whose auth hash no longer matches).
5. All failures are explicit user-facing messages; no information leaks.

### 5.4 Reset password (forgot password)

**Implemented.** Django's signed-token machinery, restyled for Pakwan:

- **Request:** `GET/POST /accounts/password-reset/` → `PasswordResetView`
  (configured in `apps/accounts/urls.py`, form `PakwanPasswordResetForm`).
  Always redirects to the same "check your email" page — nonexistent addresses
  produce **no email and no different response** (no account enumeration).
- **Email:** subject `registration/password_reset_subject.txt`, body
  `registration/password_reset_email.html` (branded, includes the one-use link
  and the 24-hour validity note). Delivery: **file backend by default** — each
  mail is written as a `.log` file into `.email_outbox/` so development works
  with zero SMTP credentials; set `EMAIL_BACKEND=…smtp.EmailBackend` + SMTP
  vars in `.env` for production (`config/settings.py`, "Email" block).
- **Token:** `default_token_generator` — HMAC-signed from the user id +
  current password hash + timestamp. Single-use by construction (invalidated
  the moment the password changes), time-limited by `PASSWORD_RESET_TIMEOUT`
  (24 h, `settings.py`).
- **Confirm:** `GET /accounts/reset/<uidb64>/<token>/` → Django validates and
  **redirects to `/reset/<uid>/set-password/`** (token moved to the session so
  it can't leak via Referer). `PakwanSetPasswordForm` (extends
  `SetPasswordForm`) applies every `AUTH_PASSWORD_VALIDATORS` rule.
- **After success:** password re-hashed; `SetPasswordForm.save()` calls
  `update_session_auth_hash`, so the current browser session survives while
  **all other sessions are invalidated automatically** by the hash change.
- A dead, reused or expired link renders a friendly "Link expired" card with a
  way to request a new one.
- The login page links to the flow ("Forgot your password?").

### 5.5 Profile editing (not authentication, adjacent)

`ProfileForm` (`forms.py:78`) lets any logged-in user edit names/email/phone/address.
Email is validated for format and uniqueness; phone digits-only. Role is absent
from the form fields — it cannot be self-modified.

---

## 6. Role-based access control

### 6.1 The decision function — `apps/accounts/decorators.py`

```python
resolve_user_role(user)      # "" for anonymous, else user.role
user_has_role(user, roles)   # role ∈ roles; is_superuser always passes
```

`user_has_role` is the single comparison point — nothing else in the codebase
decides "may this user pass".

### 6.2 `role_required(*roles)` — the view decorator (the RBAC core)

Behavior, per request, in order:

| Caller state | Result |
|---|---|
| Anonymous | `302 → /accounts/login/?next=<original full path>` — after login they land where they were headed. |
| Authenticated, role ∈ allowed (or superuser) | View runs. |
| Authenticated, role ∉ allowed | `PermissionDenied` raised → Django renders **403**. |

`RoleRequiredMixin` provides the identical contract for class-based views
(`required_roles` attribute; `handle_no_permission()` for anonymous).

### 6.3 Role bundles — declared once, imported everywhere

```python
CUSTOMER_ONLY     = ("customer",)
KITCHEN_ROLES     = ("kitchen", "admin", "superadmin")   # kitchen queue + dispatch visibility
MANAGEMENT_ROLES  = ("admin", "superadmin")              # management console
ALL_STAFF_ROLES   = KITCHEN_ROLES
RIDER_ROLES       = ("rider", "admin", "superadmin")     # rider board (dashboard/views.py:853)
```

Management is a **superset** of kitchen (admins see the kitchen queue), and both
supersede rider. Bundles live in one module so a future role addition is a
one-line change reviewed in one place.

### 6.4 Object-level authorization (beyond role checks)

Where a user can only act on their own data, the check is explicit at the
object level — role checks alone are not trusted:

- **Customer orders:** `order_tracking_view` / `order_again_view` /
  `checkout_success_view` resolve the order through `_get_order_for(number, user)`
  (`orders/views.py:59`), which 404s for any order not owned by the requester.
  No sequential-ID probing between accounts.
- **Rider runs:** `rider_action` refuses to transition a delivery not assigned to
  the requesting rider unless the caller `is_management` (`dashboard/views.py:884`).
- **Checkout identity:** checkout and payment initiation bind to
  `request.user` — orders are created against the session's user, never a
  client-supplied account id.

### 6.5 Presentation-layer gating (non-authoritative)

- `templates/base.html` header nav: management → *Console*, kitchen → *Kitchen*,
  rider → *My deliveries*; customers/guests see none of them.
- `templates/dashboard/base_dashboard.html` sidebar builds its menu from
  `user.is_rider` / `user.is_kitchen_staff` / `user.is_management`.
- These blocks only decide what to *render*. The same URL typed directly is
  still stopped by `role_required` — UI gating is UX, not security.

### 6.6 API authentication

`REST_FRAMEWORK` (`settings.py:147-161`):

- `SessionAuthentication` only — browser, storefront and API share one
  authentication state; no token system to leak or rotate at this scale.
  (Session auth enforces CSRF on unsafe methods by design.)
- Default permission `AllowAny` **for read-shaped public endpoints only**;
  every sensitive view is additionally wrapped in `@login_required` /
  `@role_required` as per the matrix below.
- Throttles as a first line against abuse: `anon 120/min`, `user 300/min`.

---

## 7. Enforcement matrix

What actually guards every route area (grep-verified):

| Area | Example routes | Guard | Effect |
|---|---|---|---|
| Storefront catalog | `/`, `/menu/`, `/brands/…`, dish detail, `/offers/`, `/search/` | *(none — public)* | Anyone may browse. |
| Guest cart | `/cart/` add/update/remove/clear, promo apply/clear | POST-only + CSRF, session-keyed | Works anonymously; cart merges at login. |
| Customer orders | `/orders/checkout/`, `/orders/` (mine), `/orders/PKW…/` tracking, order-again, order-status JSON | `@login_required` | Anonymous → login with `?next=`; any authenticated user may see **only their own** orders (object check §6.4). |
| Checkout success & payments | `/orders/<n>/success/`, eSewa/Khalti initiate + return, payment-failed | `@login_required` (verify callback public by necessity, hash-verified server-side) | Payment initiation always tied to `request.user`. |
| Account & password | `/accounts/profile/`, `/accounts/profile/password/` | `@login_required` | Self-service only, current password re-checked. |
| Kitchen queue | `/kitchen/`, queue actions | `@role_required(*KITCHEN_ROLES)` | kitchen/admin/superadmin; customer/rider → 403. |
| Management console | `/manage/…` — overview, dispatch, users, catalog CRUD, promos, inventory, reviews, CSV exports | `@role_required(*MANAGEMENT_ROLES)` | admin/superadmin only; kitchen/rider/customer → 403. |
| Rider board | `/delivery/`, delivery action | `@role_required(*RIDER_ROLES)` + object ownership | Rider sees/moves **own** runs; management may reassign. |
| Auth pages | `/accounts/login/`, `/accounts/register/`, `/accounts/password-reset/` | Inverse: authenticated visitors are redirected away (login/register) | No login-behind-login. |
| Password reset | `/accounts/reset/<uid>/<token>/`, done/complete pages | Signed single-use 24 h token; validators on the new password | Token dies when the password changes. |
| Logout | `/accounts/logout/` | POST + CSRF | No drive-by logout. |
| Chat assistant | `/chat/start/`, `/chat/message/` | GET/POST + CSRF; answers computed from DB per request | Public but read-only; no user data exposed beyond the caller's own. |

**Identity-management rule:** creating/deleting staff users and changing roles is
done in the Django admin (`is_staff`/`is_superuser`-gated, superadmin by
definition) — there is deliberately no storefront "user management" screen.

---

## 8. Test coverage (what the suite proves)

`apps/accounts/tests.py`:

- `RegistrationTests` — signup creates a Customer with hashed password and
  auto-login; duplicate (case-insensitive) email rejected.
- `RoleGateTests` — anonymous → login redirect; customer on `/kitchen/` → 403;
  kitchen on `/manage/` → 403; admin opens `/manage/`.
- `PasswordResetTests` — request sends the signed email; unknown addresses get
  the same response with no mail (no enumeration); the full link-follow
  changes the password; reused links are rejected ("Link expired"); weak
  passwords (e.g. all-digit) are rejected by the validators; the login page
  links to the flow.

Plus the suites that exercise auth *through behavior*: checkout/my-orders flows,
kitchen queue transitions, dispatch assignment, rider-owned delivery actions
(`RiderDispatchTests`) — i.e., the matrix above is asserted, not just described.

---

## 9. Security hardening roadmap (planned, not yet built)

Ordered by value/effort:

1. **Email verification on signup** — send confirmation on register; gate
   password-reset and (optionally) first order on a verified address.
2. **Login rate limiting / lockout** — per-username and per-IP attempt counters
   with exponential backoff (cache-based), plus a generic "invalid credentials"
   message (already the case via `AuthenticationForm`).
3. **Audit log** — record role changes, staff order-status overrides, promo
   edits and dispatch reassignments (actor, object, before/after, IP, time);
   expose read-only in the management console.
4. **Two-factor authentication** — TOTP (django-otp) for management roles first;
   riders/customers optional.
5. **OAuth / social login** — Google sign-in for customers, mapping onto the
   same `role=customer` creation path (guest-cart merge logic already generic).
6. **Session hardening extras** — shorter idle timeout for staff sessions,
   "log out everywhere" button (rotate session key + drop `sessionid`), device list.
7. **Optional schema evolution** — if permissions ever need per-brand scoping,
   add `User.brand` (nullable FK) and filter object querysets by it, rather than
   adding new role values.

*(Roadmap item "forgot-password reset" shipped — see §5.4.)*

---

*Document generated from the shipped code — file/line references point at the
implementation on `main`. Update alongside code; the matrix in §7 is the
quickest thing to re-verify by grep.*
