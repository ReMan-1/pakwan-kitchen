# PAKWAN — Production Deployment Guide

This guide walks you through deploying Pakwan (Django + DRF cloud kitchen platform)
to a production server. It covers environment setup, database, static files, HTTPS,
payments, and process management.

---

## 1. Clone / copy the project

```bash
# Copy the pakwan-kitchen folder to your server
# Ensure Python 3.11+ is installed
```

---

## 2. Create the virtual environment & install dependencies

```bash
cd pakwan-kitchen
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
```

`requirements.txt` now includes:
- **Django** (5.2)
- **Django REST Framework**
- **python-oracledb** (optional, for Oracle production DB)
- **whitenoise** (production static file serving)
- **gunicorn** (production WSGI server)
- **python-dotenv**, **requests**

---

## 3. Configure `.env`

Copy the example and edit for production:

```bash
copy .env.example .env        # Windows
cp .env.example .env          # Linux/macOS
```

Then edit `.env` with **real values**:

| Setting | Production value |
|---------|------------------|
| `DJANGO_SECRET_KEY` | A long random string (use `python -c "import secrets; print(secrets.token_urlsafe(64))"`) |
| `DJANGO_DEBUG` | `False` |
| `DJANGO_ALLOWED_HOSTS` | `yourdomain.com,www.yourdomain.com` |
| `CSRF_TRUSTED_ORIGINS` | `https://yourdomain.com,https://www.yourdomain.com` |
| `PAKWAN_SITE_URL` | `https://yourdomain.com` (no trailing slash) |
| `PAKWAN_DB` | `sqlite` (small scale) or `oracle` (production) |
| `ESEWA_MERCHANT_CODE` / `ESEWA_SECRET_KEY` | From eSewa merchant panel |
| `ESEWA_ENV` | `test` or `live` |
| `KHALTI_SECRET_KEY` | From Khalti merchant dashboard |
| `KHALTI_ENV` | `test` or `live` |
| `KHALTI_SITE_URL` | `https://yourdomain.com` |

**Important:** `DJANGO_ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` must include your real domain, otherwise the site will return 400/403 errors in production.

---

## 4. Database

### SQLite (default, small scale)
No setup needed. `db.sqlite3` is created automatically on first `migrate`.

### Oracle (production scale)
Set `PAKWAN_DB=oracle` and provide Oracle credentials in `.env`. Requires
`python-oracledb` (already in `requirements.txt`, thin mode — no Oracle Client
installation needed).

```bash
python manage.py makemigrations accounts catalog orders inventory
python manage.py migrate
python manage.py seed_pakwan    # optional: loads demo data
```

---

## 5. Collect static files

In production, Django does not serve static files from `static/`. You must run:

```bash
python manage.py collectstatic --noinput
```

This copies all static assets into `staticfiles/`, which **whitenoise** (already in
`MIDDLEWARE`) serves efficiently. `ManifestStaticFilesStorage` adds cache-busting
hashes to filenames.

---

## 6. Run with a production WSGI server

**Never use `runserver` in production.** Use Gunicorn:

```bash
# Windows (PowerShell):
.venv\Scripts\gunicorn.exe -w 4 -k gthread -b 127.0.0.1:8000 config.wsgi:application

# Linux/macOS:
gunicorn -w 4 -k gthread -b 127.0.0.1:8000 config.wsgi:application
```

Options:
- `-w 4` — 4 worker processes
- `-k gthread` — threaded worker (good balance for Django)
- `-b 127.0.0.1:8000` — bind to localhost (put Nginx/Apache in front)

For a public-facing deployment, put **Nginx** or **Apache** in front of Gunicorn
as a reverse proxy with HTTPS (TLS). Django's security middleware already sends
`SECURE_PROXY_SSL_HEADER` so it works behind a proxy that terminates SSL.

---

## 7. Key configuration changes made (summary)

| File | Change | Why |
|------|--------|-----|
| `config/settings.py` | `STATIC_URL = "/static/"` (was `"static/"`) | Fixes broken CSS/JS/images |
| `config/settings.py` | Added `CSRF_TRUSTED_ORIGINS` | Required for POST forms on HTTPS domains |
| `config/settings.py` | Added `whitenoise` to `MIDDLEWARE` | Production static file serving |
| `config/settings.py` | `STATICFILES_STORAGE = ManifestStaticFilesStorage` | Cache-busting |
| `config/settings.py` | `SECURE_PROXY_SSL_HEADER`, `USE_X_FORWARDED_HOST/PORT` | Reverse proxy support |
| `config/settings.py` | Payment URLs derive from `PAKWAN_SITE_URL` | eSewa/Khalti callbacks work on real domain |
| `config/settings.py` | `WHITENOISE_USE_FINDERS`, `WHITENOISE_AUTOREFRESH` | Static file handling |
| `requirements.txt` | Added `whitenoise`, `gunicorn` | Production server & static serving |
| `.env` / `.env.example` | Added `PAKWAN_SITE_URL`, `CSRF_TRUSTED_ORIGINS` | Production domain configuration |

---

## 8. Environment checklist before going live

- [ ] `DJANGO_DEBUG=False`
- [ ] `DJANGO_SECRET_KEY` is a strong random string (not the default)
- [ ] `DJANGO_ALLOWED_HOSTS` includes your real domain(s)
- [ ] `CSRF_TRUSTED_ORIGINS` includes `https://yourdomain.com`
- [ ] `PAKWAN_SITE_URL` matches your public domain (https)
- [ ] `PAKWAN_DB` set to `oracle` if using Oracle; otherwise `sqlite`
- [ ] `ESEWA_*` / `KHALTI_*` credentials configured (test or live)
- [ ] `python manage.py collectstatic --noinput` has been run
- [ ] Running behind gunicorn + Nginx (not `runserver`)
- [ ] SMTP email settings configured if you want password reset emails (`EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`)

---

## 9. First login

After seeding, demo accounts exist (password `Pakwan@123`):

| Username | Role |
|----------|------|
| `superadmin` | Super Administrator |
| `admin` | Administrator |
| `kitchen1-3` | Kitchen Staff |
| `rider1-2` | Rider |
| `rita`, `bipin`, `anjali`, `sushant` | Customers |

Change all seeded passwords immediately in production.

---

## 10. Optional: Oracle production database

If using Oracle instead of SQLite:

1. Install Oracle Free / XE 21c+ (or connect to an existing 19c/21c/23ai service).
2. Set `PAKWAN_DB=oracle` and the `ORACLE_*` variables in `.env`.
3. Run `python manage.py migrate` and `python manage.py seed_pakwan`.
4. `python-oracledb` runs in thin mode — no Oracle Client installation required.

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| **403 CSRF error** | Add your domain to `CSRF_TRUSTED_ORIGINS` in `.env`, reload the page for a fresh token |
| **400 Bad Request** | Add your domain to `DJANGO_ALLOWED_HOSTS` |
| **Static files not loading (404)** | Run `python manage.py collectstatic --noinput` and ensure `whitenoise` is in `MIDDLEWARE` |
| **Payment callback fails** | Set `PAKWAN_SITE_URL` to your public HTTPS domain |
| **Password reset emails not sent** | Configure SMTP settings (`EMAIL_BACKEND`, `EMAIL_HOST`, etc.) in `.env` |
