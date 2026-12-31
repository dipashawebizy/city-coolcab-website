# City Coolcab — Backend Handover & Production Readiness Guide

This document describes the Django backend in `backend/`, how it integrates with the frontend (`index.html`) and the upstream Pronto/Gryfl consumer API, known issues/gaps in the current codebase, and the exact changes required before deploying to production.

---

## 1. Tech Stack & Project Structure

- **Framework:** Python 3.10+, Django `5.2.20`, Django REST Framework `3.18.3`
- **Dependencies (**`backend/requirements.txt`**):** `Django`, `djangorestframework`, `requests`, `openpyxl`, `python-dotenv`, `tzdata`
- **Local DB:** SQLite (`backend/db.sqlite3` — currently unused by custom apps; all state is either proxied to Pronto/Gryfl or appended to Excel)

```text
coolcab/
├── index.html                          # Single-page booking frontend
├── openapi (1)/openapi/
│   ├── consumer-app-api.yaml           # Upstream Gryfl/Pronto BFF OpenAPI spec
│   └── consumer-app-api.json           # Older ProntoCabs-titled JSON spec
└── backend/
    ├── config/
    │   ├── settings.py                 # Django + Pronto + CORS + Excel settings
    │   └── urls.py                     # Root routes (/admin/, /health/, /v1/user/...)
    ├── apps/
    │   ├── authentication/             # OTP login & profile proxy views
    │   └── bookings/                   # Packages, terms, enquiry, booking, places proxy views
    ├── services/
    │   ├── pronto_client.py            # HTTP client, token/mobile helpers, error normalization
    │   ├── excel_logger.py             # Thread-locked .xlsx logger + fallback CSV
    │   └── middleware.py               # Custom CorsMiddleware
    ├── data/
    │   └── submissions.xlsx            # Local enquiry/booking log
    ├── .env.example
    ├── manage.py
    └── requirements.txt
```

---



## 2. Architecture & Request Flow

The Django backend acts as a **Backend-for-Frontend (BFF) proxy** in front of the upstream **Pronto / Gryfl Consumer API**, while also logging every booking and enquiry submission locally to `data/submissions.xlsx`.

1. **Frontend (**`index.html`**)** sends requests to `apiBase` (currently hardcoded to `http://127.0.0.1:8000`) with `X-Partner-Code: annapurna` and `Authorization: Bearer <access_token>`.
2. **Django (**`services/pronto_client.py`**)** forwards requests to `PRONTO_API_BASE_URL` (default `https://prontocabs.in/app/__consumer`) with `X-Partner-Code` and `Authorization`.
3. **Response Envelope:** All Django endpoints return a standardized JSON envelope:
  - Success: `{"success": true, "status": <http_status>, "data": <payload>}`
  - Error: `{"success": false, "status": <http_status>, "message": "<error>", "details": ...}`
4. **Local Logging (**`services/excel_logger.py`**):** Every `POST /v1/user/enquiry/` and `POST /v1/user/booking/` call writes a row (with IST timestamp, customer details, route, package, notes, and any provider error) to `SUBMISSIONS_EXCEL_PATH`.

---



## 3. API Endpoints Reference

All user endpoints are mounted under `/v1/user/` (plus `/health/` and `/admin/`):

### Authentication (`apps/authentication/`)


| Method & Path                          | Upstream Path                 | Auth         | Notes                                                                                             |
| -------------------------------------- | ----------------------------- | ------------ | ------------------------------------------------------------------------------------------------- |
| `POST /v1/user/auth/login/otp/`        | `POST /auth/login-otp`        | Public       | Normalizes Indian 10-digit mobile to `+91...`; sends `whatsapp_otp` (default `true`).             |
| `POST /v1/user/auth/login/otp-verify/` | `POST /auth/login-otp-verify` | Public       | Verifies 4-digit OTP + `name`; `normalize_auth_tokens()` ensures `access` & `refresh` keys exist. |
| `GET /v1/user/partner/profile/`        | `GET /partner/profile`        | Optional JWT | Fetches partner details for `X-Partner-Code`.                                                     |
| `GET /v1/user/user/profile/`           | `GET /user/profile`           | Bearer JWT   | Fetches authenticated customer profile.                                                           |




### Bookings & Places (`apps/bookings/`)


| Method & Path                       | Upstream Path              | Auth       | Notes                                                                                                                                                                                                                       |
| ----------------------------------- | -------------------------- | ---------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `GET /v1/user/enquiry/packages/`    | `GET /enquiry/packages`    | Bearer JWT | Enriches upstream `packages` with sorted unique `categories`.                                                                                                                                                               |
| `GET /v1/user/enquiry/terms/`       | `GET /enquiry/terms`       | Bearer JWT | Requires `trip_type` query param; optional `car_category`.                                                                                                                                                                  |
| `POST /v1/user/enquiry/`            | `POST /enquiry`            | Bearer JWT | **Get a Fare.** `package_id` optional. Strips local metadata (`customer_name`, `customer_mobile`, `service`, `package_name`, `estimated_fare`, `flight_number`) before forwarding to Pronto, then logs all fields to Excel. |
| `POST /v1/user/booking/`            | `POST /booking`            | Bearer JWT | **Book now.** Strictly requires `package_id` (`>= 1`). Strips local metadata before forwarding to Pronto, then logs to Excel.                                                                                               |
| `GET /v1/user/booking-history/`     | `GET /booking-history`     | Bearer JWT | Optional `offset` query param (default `0`).                                                                                                                                                                                |
| `GET /v1/user/places/autocomplete/` | `GET /places/autocomplete` | Public     | Requires `input` query param.                                                                                                                                                                                               |
| `GET /v1/user/places/details/`      | `GET /places/details`      | Public     | Requires `placeId` query param.                                                                                                                                                                                             |


---



## 4. Environment Variables (`backend/.env`)

Defined in `backend/config/settings.py` (template in `backend/.env.example`):


| Variable                 | Current Default                        | Production Action                                                              |
| ------------------------ | -------------------------------------- | ------------------------------------------------------------------------------ |
| `DJANGO_SECRET_KEY`      | Hardcoded `django-insecure-...`        | **Must set** a strong random secret key.                                       |
| `DJANGO_DEBUG`           | `true`                                 | **Must set** to `false`.                                                       |
| `DJANGO_ALLOWED_HOSTS`   | `localhost,127.0.0.1`                  | Set to your production domain(s) / server IP.                                  |
| `CORS_ALLOWED_ORIGINS`   | `*`                                    | **Restrict** to exact frontend origin(s), e.g. `https://www.citycoolcab.com`.  |
| `PRONTO_API_BASE_URL`    | `https://prontocabs.in/app/__consumer` | Confirm whether production should point to `https://gryfl.com/app/__consumer`. |
| `PRONTO_PARTNER_CODE`    | `annapurna`                            | Confirm partner code for live City Coolcab account.                            |
| `PRONTO_TIMEOUT_SECONDS` | `25`                                   | Keep ~`20–30`.                                                                 |
| `SUBMISSIONS_EXCEL_PATH` | `data/submissions.xlsx`                | Point to persistent storage (or replace Excel with DB/Google Sheets).          |


---



## 5. Known Issues & Current Gaps

1. **Missing Token Refresh Endpoint (**`404` **on expired JWT):**
  - `index.html` calls `POST /v1/user/auth/token/refresh/` when an authenticated call returns `401`, **but no** `auth/token/refresh/` **route exists in** `apps/authentication/urls.py`.
  - Result: Users are logged out whenever their access token expires instead of refreshing silently.
2. **Upstream Environment & Missing Outstation/Car Packages:**
  - `settings.py` points to `https://prontocabs.in/app/__consumer` (listed in `consumer-app-api.yaml` as the *Internal/test BFF base*; production is `https://gryfl.com/app/__consumer`).
  - For `annapurna` on `prontocabs.in`, `GET /enquiry/packages` currently returns only 3 `Suv` packages (`369`, `702`, `703`) and **no Outstation, Hatchback, Sedan, or Innova packages**.
  - Because `POST /v1/user/booking/` requires a valid upstream `package_id`, spot bookings for other car types/outstation will not work until those packages are created and marked `is_visible_to_customer=true` in the Pronto/Gryfl partner dashboard.
3. **Excel Logging Concurrency & File Locking (**`services/excel_logger.py`**):**
  - Opening `submissions.xlsx` in Microsoft Excel on Windows locks the file (`PermissionError`), causing writes to fall back to `submissions.fallback.csv` (which is **not** automatically merged back into `.xlsx`).
  - `_LOCK = threading.Lock()` only synchronizes threads within a **single** process. Running multiple WSGI workers (e.g., Gunicorn with `--workers 4`) can cause file corruption or lost writes.
4. **Hardcoded Localhost API URL in Frontend (**`index.html`**):**
  - `const apiBase = "http://127.0.0.1:8000";` is hardcoded in `index.html`. It must be updated to the production API origin (or served behind the same domain).
5. **Admin / Auth App Configuration:**
  - `django.contrib.admin`, `auth`, and `sessions` are enabled in `INSTALLED_APPS`, while DRF `DEFAULT_AUTHENTICATION_CLASSES` is empty (`[]`). Currently `/admin/` is exposed with default SQLite DB; verify whether `/admin/` is needed in production.

---



## 6. Production-Readiness Checklist



### Security & Django Hardening

- [ ] Generate a new `DJANGO_SECRET_KEY` and set `DJANGO_DEBUG=false`.
- [ ] Set exact `DJANGO_ALLOWED_HOSTS` and `CORS_ALLOWED_ORIGINS` (remove `*`).
- [ ] Terminate HTTPS at Nginx/Cloudflare/load balancer and configure Django HTTPS settings in `settings.py`:
  - `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")`
  - `SECURE_SSL_REDIRECT = True`
  - `SESSION_COOKIE_SECURE = True` and `CSRF_COOKIE_SECURE = True`
  - `SECURE_HSTS_SECONDS = 31536000` (once HTTPS is verified)
- [ ] Disable or restrict `/admin/` if unused, or run `python manage.py createsuperuser` with a strong password if used.



### Server, WSGI & Deployment

- [ ] Add a production WSGI server (e.g., `gunicorn` on Linux or `waitress` on Windows) to `requirements.txt` — **never** use `manage.py runserver` in production.
- [ ] Serve `index.html` over HTTPS (same domain via Nginx/CDN, or separate static host with matching `CORS_ALLOWED_ORIGINS`) and update `apiBase` in `index.html`.
- [ ] Add structured `LOGGING` configuration in `settings.py` (console/rotating file logs; ensure `redact_secrets` stays active so OTPs/JWTs are never logged).
- [ ] Use `/health/` for load-balancer/uptime health checks.



### Data Persistence & Owner Notifications (Recommended)

- [ ] **Replace or supplement** `submissions.xlsx`**:**
  - Store submissions in a proper database (PostgreSQL or persistent SQLite) so concurrent multi-worker requests never lock or collide.
  - Provide the CoolCab owner with either **Google Sheets live sync**, a **read-only** `/export/submissions.xlsx` **download endpoint**, or a lightweight password-protected owner view instead of opening a live `.xlsx` file on the server.
- [ ] **Owner Alerts (Optional):** Add WhatsApp Business (Meta Cloud API or BSP) or email notifications in `EnquiryCreateView` and `BookingCreateView` (in a non-blocking background thread) so the owner is alerted immediately when a customer submits a ride request.



### Upstream Pronto / Gryfl Verification

- [ ] Confirm production `PRONTO_API_BASE_URL` (`https://gryfl.com/app/__consumer` vs `https://prontocabs.in/app/__consumer`) and `PRONTO_PARTNER_CODE`.
- [ ] Publish all required City Coolcab packages (Airport, Local, Outstation across Hatchback, Sedan, Ertiga, Innova/Carens, Innova Crysta) in the Pronto/Gryfl partner dashboard so `GET /v1/user/enquiry/packages/` returns them.
- [ ] Implement `POST /v1/user/auth/token/refresh/` (if supported upstream by Pronto/Gryfl) or remove the refresh call in `index.html` to avoid unnecessary `404`s.

---



## 7. Running Tests Locally

```bash
cd backend
venv\Scripts\activate      # or: source venv/bin/activate
python manage.py test apps.authentication apps.bookings
```

*(Existing unit tests mock* `services.pronto_client.requests.request` *and verify auth, booking/enquiry validation, Excel logging, and places endpoints.)*