# PAKWAN — Multi-Brand Cloud Kitchen Platform (Nepal)

A full-stack food-ordering platform for a Kathmandu cloud kitchen running **five restaurant brands**
(Momo Junction · Thakali Ghar · Burger Lab · Chowmein Express · Sweet Treats) from one central kitchen,
with a live kitchen dashboard, a management console, role-based access, inventory-driven cooking,
and real Nepali payment gateways (COD, eSewa v2, Khalti ePayment).

A companion **static premium website** also lives in this workspace under `pakwan/`
(served separately — it is a pure HTML/CSS/JS showcase and is not part of the Django app).

---

## 1. Tech stack

| Layer      | Technology                                                        |
|------------|-------------------------------------------------------------------|
| Backend    | Django 5.2 + Django REST Framework 3.16                           |
| Database   | **Oracle 19c/21c/23ai** (python-oracledb *thin mode*) or SQLite for local dev |
| Frontend   | Django templates, vanilla CSS design system, vanilla JS (fetch + polling) |
| Payments   | eSewa v2 (HMAC-SHA256 signed form) · Khalti ePayment (initiate/lookup) |
| Auth       | Django sessions + custom 5-role user model                         |

---

## 2. Quick start (local, SQLite)

> Requires **Python 3.11+**. No Oracle needed to try everything end-to-end.

```powershell
cd pakwan-kitchen

# 1 — virtual env + dependencies
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt

# 2 — environment
copy .env.example .env      # then edit DJANGO_SECRET_KEY

# 3 — schema (generate migrations for the 5 apps, then apply)
python manage.py makemigrations accounts catalog orders inventory
python manage.py migrate

# 4 — realistic Nepali demo data (users, 5 brands, 12 dishes, options,
#     45 ingredients + recipes, 28 delivery slots, promos, sample orders)
python manage.py seed_pakwan

# 5 — run
python manage.py runserver
```

Open **http://127.0.0.1:8000/** — the storefront. Everything below is live after seeding.

### Automated tests

```powershell
python manage.py test
```

Covers catalog filtering, guest-cart persistence, checkout permissions, COD totals
(subtotal + Rs. 100 delivery), empty-cart rejection, tracking ownership, and the API.

---

## 3. Oracle Database setup (production profile)

```sql
-- connect as SYSDBA to your PDB (e.g. XEPDB1)
CREATE USER pakwan IDENTIFIED BY "change-me" QUOTA UNLIMITED ON USERS;
GRANT CREATE SESSION TO pakwan;
```

In `.env`:

```ini
PAKWAN_DB=oracle
ORACLE_HOST=localhost
ORACLE_PORT=1521
ORACLE_SERVICE=XEPDB1
ORACLE_USER=pakwan
ORACLE_PASSWORD=change-me
```

`python-oracledb` runs in **thin mode** — no Oracle Client / Instant Client installation needed.
Then run the same `makemigrations` + `migrate` + `seed_pakwan` sequence. Switch back to
`PAKWAN_DB=sqlite` at any time for zero-dependency development; both profiles share all code.

The schema is normalized: brands → categories → products → option groups/options (M2M),
users (4 roles) → orders → order items (snapshot) → payments, ingredients → recipe lines,
stock movements (append-only ledger), delivery slots with per-slot capacity.

---

## 4. Demo accounts

All seeded accounts share the password `Pakwan@123` (override with `PAKWAN_SEED_PASSWORD` before seeding).

| Username    | Role                 | Lands on                     |
|-------------|----------------------|------------------------------|
| `superadmin`| Super Administrator  | `/manage/` + Django `/admin/`|
| `admin`     | Administrator        | `/manage/` + Django `/admin/`|
| `kitchen1-3`| Kitchen Staff        | `/kitchen/`                  |
| `rider1-2`  | Rider                | `/delivery/`                 |
| `rita`, `bipin`, `anjali`, `sushant` | Customers | storefront, order history |

**Roles are enforced server-side** via `@role_required` decorators — every `/kitchen/`, `/delivery/`
and `/manage/` view checks the session user's role, not just the UI.

| Capability                  | Customer | Kitchen | Rider | Admin | Super Admin |
|-----------------------------|:--:|:--:|:--:|:--:|:--:|
| Browse, cart, checkout, track | ✔ | ✔ | ✔ | ✔ | ✔ |
| Live queue, stock, order actions | – | ✔ | – | ✔ | ✔ |
| My runs: pick up / deliver / report failed | – | – | ✔ | ✔ | ✔ |
| Console CRUD, reports, staff/roles | – | – | – | ✔ | ✔ |
| Manage super-admin accounts  | – | – | – | – | ✔ |

---

## 5. Payment gateways (real, no fake confirmations)

Ordering with COD works out of the box. The two online gateways stay **disabled until merchant
keys are configured** — the checkout UI greys them out and the server refuses them (no dead ends,
no simulated "payment successful" screens).

### eSewa v2

```ini
ESEWA_MERCHANT_CODE=EPAYTEST      # from the eSewa merchant panel
ESEWA_SECRET_KEY=8gBm::&ER;H#     # test secret
ESEWA_ENV=test                    # test → uat.esewa.com.np, live → esewa.com.np
```

Flow: server builds the signed form (`total_amount`, `transaction_uuid=PKW…`, HMAC signature)
→ customer pays on eSewa → eSewa redirects back to `/orders/payments/esewa/verify/`
→ the server base64-decodes the response, **verifies the signature and amount**, then marks the
payment `PAID` (or `FAILED` with a retry page).

### Khalti

```ini
KHALTI_SECRET_KEY=test_secret_... # from merchant.khalti.com
KHALTI_ENV=test                   # test → a-dev.khalti.com, live → a.khalti.com
```

Flow: server calls `epay/initiate/`, stores the returned `pidx`, redirects the customer to
Khalti; on return the server calls `epay/lookup/` and matches **amount in paisa + `COMPLETED`**
before marking paid. Return URL is derived from `KHALTI_SITE_URL` in settings.

Every payment stores its gateway payload on the `Payment` row for audit.

---

## 6. URL map

**Storefront**

| URL | Purpose |
|-----|---------|
| `/` | Home: brands, featured dishes, live promo codes |
| `/menu/` (with `?brand=&category=&veg=`) | Filterable full menu |
| `/brands/`, `/brands/<slug>/` | Brand landing pages |
| `/products/<id>/` | Dish detail: option customisation, live line total, reviews |
| `/search/?q=`, `/offers/`, `/contact/` | Search, offers, contact form |
| `/accounts/…` | Register, login, profile, password change, **forgot-password reset** (signed emailed link, valid 24 h — dev writes mails to `.email_outbox/`) |
| `/cart/`, `/checkout/`, `/orders/`, `/orders/<PKW…>/` | Cart, checkout, my orders, **live tracking** (auto-reloads on status change) |
| `/orders/<PKW…>/again/` | **Order again** — POST only, rebuilds the cart from a past order's snapshot (sold-out dishes are reported, never silently dropped) |
| `/orders/payments/esewa/…`, `/orders/payments/khalti/…` | Payment initiation + verification |
| `/chat/start/`, `/chat/message/` | Chat assistant API (floating widget on every customer page) |

**Operations**

| URL | Purpose |
|-----|---------|
| `/kitchen/` | Live queue board (10 s polling, priority-sorted, filters, assignment, status moves) |
| `/kitchen/inventory/` | Restock & wastage with movement ledger |
| `/manage/dispatch/` | **Dispatch board**: assign riders to dispatched orders, watch active runs, reassign failed ones |
| `/delivery/` | **Rider board**: my active runs with customer address/phone, pick up → deliver → report failed, history |
| `/manage/` | Overview: 7-day revenue chart, KPIs, top dishes |
| `/manage/orders/`, `/manage/brands|products|promotions/` | CRUD + availability/code toggles |
| `/manage/inventory/`, `/manage/slots/` | Ingredient CRUD, delivery-window capacity |
| `/manage/customers/`, `/manage/staff/` | Customer 360, staff accounts & role changes| `/manage/reviews/`, `/manage/messages/` | Moderation, contact inbox |
| `/manage/report/` (+ `?date_from=&date_to=`, CSV export) | Sales report |
| `/admin/` | Django admin (staff/superadmin only) |

**JSON API (`/api/`, session-auth, paginated 24/page)**

| Endpoint | Methods | Notes |
|----------|---------|-------|
| `/api/brands/`, `/api/categories/` | GET | slug lookup, `dish_count` |
| `/api/products/` | GET | filters: `brand, category, veg, q, min_price, max_price, featured` |
| `/api/cart/` | GET / POST | POST `{action: add\|update\|remove\|clear}` — server-priced |
| `/api/promo/` | GET / POST | live promos; POST applies/validates a code |
| `/api/slots/` | GET | bookable delivery windows with remaining capacity |
| `/api/checkout/` | POST | **auth required**; validates cart + slot, creates order + payment |
| `/api/track/?number=PKW…` | GET | owner or kitchen staff only |

---

### Chat assistant

Every customer page carries a floating chat widget (orange bubble, bottom-right). It is **not** a canned
script — each answer is a live database lookup served by two JSON endpoints:

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/chat/start/` | GET | Greeting + suggestion chips when the widget opens |
| `/chat/message/` | POST | One user message → one answer (`{"message": "…"}` JSON, CSRF-protected, rate-limited 20 msg/min/session) |

What it answers (all from live data): the menu and current prices (including *veg only* / *under Rs. 250*
filters and per-brand browsing), popular dishes, active promo codes with their exact conditions, delivery
fee and free-delivery threshold from `settings.py`, open delivery windows with remaining capacity, payment
options, opening hours, and **order tracking** — scoped like every other view: only your own orders,
only while signed in. `apps/chat/services.py` is dependency-free; an LLM brain can later replace
`respond()` behind the same return contract.

## 7. Business rules enforced server-side

- Prices are **always recomputed** from `Product.price + Option.price_delta` — the client can
  never send an amount.
- Totals: `subtotal − promo discount + delivery fee` (Rs. 100, free above Rs. 1,500; `FREEDL`
  promo forces free delivery).
- Promos validate window (`valid_from/valid_to`), `min_subtotal`, usage limit, `max_discount`
  cap — *before* discount is applied.
- Order lifecycle: `new → accepted → preparing → ready → dispatched → delivered`, cancel allowed
  until dispatched. Illegal moves raise `ValidationError` (API answers 400, UI shows a toast).
- **Rider dispatch**: only *dispatched* orders can be handed to a rider (one active run per order).
  The run walks `assigned → picked_up → delivered` (or `failed`, after which management reassigns
  and the run resets). Marking a run *delivered* calls the same `OrderService.transition`, so the
  order status and COD settlement can never be bypassed.
- **Inventory**: moving an order to *Preparing* consumes ingredients per its recipe lines and
  stamps `eta = max(prep) + 10`; cancelling returns stock; a dish whose ingredients fall short of
  reorder-driven availability is flagged and stock-outs roll the whole order back atomically.
- Marking *Delivered* records a pending COD payment as paid — online payments only become `PAID`
  via verified gateway callbacks.
- Delivery slots: capacity excludes cancelled orders, expired windows disappear, checkout books
  the slot inside the same transaction.

---

## 8. Project structure

```
pakwan-kitchen/
├─ manage.py · requirements.txt · .env.example · README.md
├─ config/                 settings (DB switch, DRF, payments) · urls · wsgi/asgi
├─ apps/
│  ├─ accounts/            custom User (5 roles incl. rider), forms, role decorators
│  ├─ catalog/             Brand/Category/Product/OptionGroup/Option/Review/ContactMessage
│  │  └─ management/commands/seed_pakwan.py   ← demo data seeder
│  ├─ orders/              Cart/Order/OrderItem/Payment/Promotion/DeliverySlot/Delivery
│  │  ├─ services.py       cart · promo · slots · order lifecycle (the rules above)
│  │  ├─ payments.py       eSewa v2 signer/verifier · Khalti client
│  │  └─ context_processors.py   cart badge in every page
│  ├─ inventory/           Ingredient/RecipeLine/StockMovement + consume/restock/return/wastage
│  ├─ dashboard/           kitchen views (/kitchen) · console views (/manage) · forms
│  └─ api/                 DRF serializers, viewsets, cart/checkout/slots/track endpoints, tests
├─ templates/              43 templates (storefront, auth, orders, dashboards, error pages)
└─ static/                 css/pakwan.css (design system) · js/app,menu,cart,checkout,tracking,kitchen
```

---

## 9. Design system

- Primary **#F05A24** (orange) on charcoal **#23262B** / warm cream **#FFF7EF**; radius 14 px,
  pill buttons, soft card shadows.
- **Typography**: Fraunces (display serif) for headings + Inter for body, self-hosted via Google
  Fonts with system-font fallbacks when offline.
- **Dark mode**: sun/moon toggle in the storefront header and ops topbar; choice persists in
  `localStorage` and is applied before first paint (no flash). Only semantic CSS variables flip,
  so every component themes automatically.
- Semantic badges: order status (new/accepted/preparing/ready/dispatched/delivered/cancelled),
  payment state (pending/paid/failed), roles, veg/non-veg dots.
- **Free-delivery meter** on the cart: live "Rs. X away from free delivery" progress toward the
  `FREE_DELIVERY_ABOVE` threshold (updated in place by cart.js, promo-aware).
- Motion: card hover lift, cart-badge pop on add, pulsing tracking dot, animated free-delivery
  meter, confetti burst on delivery — all disabled under `prefers-reduced-motion`.
- **Live countdown pills** on the offers page ("Ends in 3d 4h 12m", refreshed every 30 s).
- **Brand accent tinting**: each brand's `accent_color` tints its dish cards (brand label +
  hover border) across home, menu, search and brand pages.
- **Premium homepage**: rounded 28px hero (self-hosted overhead South Asian food photo, left-to-right
  forest-green scrim so white copy stays readable, lime accent) with the "GOOD FOOD. GOOD MOOD."
  eyebrow, "Your next favourite meal is closer." heading and a white 14px-radius search bar
  (`Find food` → `/menu/?q=…`, which matches kitchen names as well as dish names). Below it:
  category quick-chips built from the real `Category` rows (each links to its `?category=` filter),
  a live open/closed line computed from `KITCHEN_OPEN_HOUR`/`KITCHEN_CLOSE_HOUR` in Kathmandu time,
  the real free-delivery threshold (`FREE_DELIVERY_ABOVE`) and the honest rating/orders-delivered
  counters. Then the scrolling brand marquee (pauses on hover), dark "How Pakwan works" band with
  three steps and a live stats row
  (kitchens / dishes / daily delivery windows / delivered orders — all real counts), and a
  customer-reviews strip reading the three newest approved `Review` rows. Sections fade up on scroll
  via IntersectionObserver; the sticky navbar frosts (backdrop blur) once the page scrolls.
- **"Our brands" bento grid**: five brand tiles in a responsive grid (3-col → 2-col ≤900px → 1-col
  ≤560px), first tile spans 2 columns with overlaid gradient caption, brand accent dot, live
  dish-count pill, and "Explore menu →" pill that fills with the brand's accent color on hover.
  Header shrinkable search (`flex: 0 1 300px`, input full-width) with `white-space: nowrap` on
  header actions; account name truncates with `min-width: 0` at ≤1120px to prevent clipping.
  Brand cards show each brand's live dish count.
- **Featured today** product cards: brand-tinted cards with real photos, live average rating and
  review count from approved `Review` rows, veg/non-veg dots, and one-tap "Add" to cart. The
  "Featured" badge marks `is_featured` dishes.
- **Self-hosted imagery**: all seed photos (hero, brands, dishes) live in `static/img/` — pages
  have zero third-party CDN dependencies, so the site (and its offline PWA shell) renders
  correctly without internet access.
- **Kitchen map** (contact page): Leaflet + OpenStreetMap tiles — no API key required. Leaflet
  JS/CSS is self-hosted in `static/vendor/leaflet/`; a brand-colored pin marks the Balaju kitchen
  with an info popup, an "Open directions" deep-link opens OSM routing, and if tile loading
  fails (offline) a styled fallback card shows the address instead.
- **Tracking route map** (order tracking page): kitchen → delivery address on a Leaflet map.
  Free-text addresses are geocoded server-side via Nominatim (no API key; one lookup per order,
  cached on `Order.delivery_lat/lon`; auto-disabled under the test runner). The orange dashed
  line is labelled an approximate path — no fake live GPS. Destination pin is green; offline
  tile failures fall back to a styled address card like the contact page.
- **Live rider tracking**: the rider console has a "Share live location" toggle — the browser's
  geolocation streams the rider's real position (throttled to one report per 12 s) to
  `POST /delivery/position/` (role-guarded), which stores it on the active `Delivery`
  (`rider_lat/rider_lon/rider_reported_at`). The customer's tracking page polls `status_json`
  every 12 s, moves a pulsing white/orange rider dot on the map, and shows "last seen" time.
  The dot exists only while the rider's console actually reports — nothing is simulated.
- **Dispatch live map** (`/manage/dispatch/`, management only): one Leaflet map of every active
  run, fed by `GET /manage/dispatch/positions/` (role-guarded JSON). Riders appear as pulsing
  dots only when their console has reported a position; destination pins and the dashed
  approximate path appear only for already-geocoded addresses. The map refreshes every 15 s
  (paused while the tab is hidden), removes markers for finished runs, and shows an honest
  "N of M riders reporting" chip plus a note when nobody is sharing.
- **Product detail premium pass**: option groups as selectable brand-tinted pills (live line
  total via `menu.js`), brand-tinted image treatment, sticky info panel on desktop, Fraunces
  price. Real rating data only: honest filled/empty star row (no hardcoded 5-star show),
  Fraunces score + per-star distribution bars from approved reviews, avatar initials on review
  cards, a "✓ Verified order" badge shown only when the reviewer's order history includes the
  dish, and a pure-CSS star picker on the review form.
- **PWA**: `manifest.json` + generated orange "P." app icons + a conservative service worker
  (cache-first for `/static/` only — pages are never served stale); installable from the browser,
  offline-capable shell assets.
- Responsive down to phones (collapsible nav, stacked layouts, scrollable tables).

## 10. Production notes

- Set `DJANGO_DEBUG=False`, a strong `DJANGO_SECRET_KEY`, real `DJANGO_ALLOWED_HOSTS`.
- eSewa success/failure URL defaults to `http://127.0.0.1:8000/orders/payments/esewa/verify/`
  (`orders:esewa_verify`) — register your public domain in the eSewa/Khalti panels and set
  `KHALTI_SITE_URL` accordingly.
- Run under `gunicorn`/`waitress` + Nginx behind TLS; Oracle connection pooling is handled by
  python-oracledb; change all seeded passwords.
