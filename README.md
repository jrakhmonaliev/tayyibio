# Tayyib.io

**Halal ingredient analyzer & REST API with madhab-specific rulings.**

**Live Demo:** http://9.205.254.38 · **API Docs:** http://9.205.254.38/api/docs/

Paste an ingredient list, look up a product barcode, or upload a label photo to get a per-ingredient breakdown tailored to **Hanafi**, **Maliki**, **Shafi'i**, or **Hanbali** jurisprudence.

![Tayyib.io Home](screenshots/home-dark.png)

---

## Screenshots

| Ingredient Analysis | Ingredient & E-Code Explorer |
|---|---|
| ![Analysis Result](screenshots/analysis-result.png) | ![Ingredient Explorer](screenshots/ingredients-explorer.png) |

| Barcode Lookup | Light Theme |
|---|---|
| ![Barcode Lookup](screenshots/barcode-lookup.png) | ![Light Mode](screenshots/home-light.png) |

---

## What's Inside

Tayyib.io is split into two clean layers in one Django project:

### 1. REST API
- **Text Analysis** (`POST /api/analyze/text/`) — Parses ingredient lists, checks 156+ indexed ingredients/E-codes, and falls back to Groq AI for unknown items.
- **Barcode Lookup** (`POST /api/analyze/barcode/`) — Fetches ingredients from Open Food Facts with country-aware local caching.
- **Label Photo OCR** (`POST /api/analyze/image/`) — Extracts ingredients and detects halal certification logos via Groq Vision.
- **Ingredient Reference** (`GET /api/ingredients/`) — Search and filter indexed additives and E-numbers.
- **Auth & Community** — JWT authentication (SimpleJWT) for user preferences and crowdsourced barcode votes.
- **Interactive Docs** — OpenAPI 3.0 schema & Swagger UI at `/api/docs/`.

### 2. Web App
- Instant text, barcode, and label photo checking without requiring an account.
- One-click sample presets and live madhab switcher across all four schools.
- Searchable Ingredient & E-Code Reference page (`/ingredients/`).
- Dark and light themes, shareable result permalinks (`/result/<id>/`), and user profile settings.
- Mobile-only note for live camera scanning; manual barcode entry and image upload work on desktop.

![Swagger API Docs](screenshots/api-docs.png)

---

## Madhab Differences (Example)

| Ingredient | Hanafi | Maliki | Shafi'i | Hanbali |
|---|---|---|---|---|
| Shrimp / Prawns | Haram | Halal | Halal | Halal |
| Crab / Lobster | Haram | Haram | Halal | Halal |
| Shark | Haram | Halal | Halal | Halal |
| Scaled Bony Fish | Halal | Halal | Halal | Halal |

---

## Tech Stack

- **Backend:** Django 6, Django REST Framework, SimpleJWT, drf-spectacular
- **AI / Vision:** Groq (`qwen/qwen3.8-27b`, configurable via env)
- **Product Data:** Open Food Facts API
- **Database:** SQLite (local dev) / PostgreSQL 16 (Docker & production)
- **Frontend:** Django Templates, Tailwind CSS, Vanilla JS
- **Packaging:** Docker + Gunicorn + WhiteNoise

---

## Local Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Add your GROQ_API_KEY in .env (https://console.groq.com)

python manage.py migrate
python manage.py seed_ingredients
python manage.py runserver
```

Open `http://127.0.0.1:8000` for the web app and `http://127.0.0.1:8000/api/docs/` for Swagger UI.

### Docker (with PostgreSQL)

```bash
APP_PORT=8000 docker compose up --build
```

### Tests

```bash
python manage.py test
```

### Azure Deployment (Terraform + GitHub Actions)

Infrastructure lives in `infra/` and provisions a `Standard_B1s` Ubuntu VM with Docker and 2GB swap:

```bash
cd infra
terraform init
terraform apply -var="subscription_id=<your-azure-subscription-id>"
```

Production admin access is controlled exclusively by the `ADMIN_URL` environment variable on the server (leaving it unset when `DEBUG=False` disables the admin panel completely).

Push to `main` triggers `.github/workflows/deploy.yml` (runs tests, then deploys via SSH using `AZURE_VM_HOST`, `AZURE_VM_USER`, and `AZURE_VM_SSH_KEY` repository secrets).

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health/` | Service status & indexed ingredient count |
| `GET` | `/api/ingredients/` | Search ingredients (`?q=`, `?status=`) |
| `POST` | `/api/analyze/text/` | Analyze raw ingredient text |
| `POST` | `/api/analyze/barcode/` | Analyze by EAN/UPC barcode |
| `POST` | `/api/analyze/image/` | Analyze uploaded label photo |
| `GET` | `/api/results/` | Recent analysis history |
| `GET` | `/api/results/<id>/` | Single analysis result |
| `POST` | `/api/auth/register/` | Register account + JWT tokens |
| `POST` | `/api/auth/login/` | Sign in + JWT tokens |
| `POST` | `/api/auth/token/refresh/` | Refresh access token |
| `GET` | `/api/auth/profile/` | Get authenticated user profile |
| `PATCH` | `/api/auth/profile/update/` | Update default madhab / country |
| `POST` | `/api/community/report/` | Submit or update barcode vote |
| `GET` | `/api/community/score/<barcode>/` | Aggregated community consensus |
| `GET` | `/api/docs/` | Interactive Swagger documentation |

---

## Project Structure

```
tayyib.io/
├── core/
│   ├── api_views.py        # REST analysis, health, and ingredient endpoints
│   ├── auth_views.py       # JWT registration, login, and profile endpoints
│   ├── community_views.py  # Community barcode voting
│   ├── classifier.py       # Ingredient parser & madhab-aware classifier
│   ├── ai_fallback.py      # Groq text fallback for unknown ingredients
│   ├── ocr.py              # Groq vision label extraction & halal logo check
│   ├── barcode.py          # Open Food Facts client + DB cache
│   ├── views.py            # Web pages
│   ├── models.py
│   ├── serializers.py
│   └── tests.py
├── tayyib_io/              # Django settings & URL routing
├── templates/              # Web UI templates
├── static/                 # Brand icon & static assets
├── screenshots/            # README screenshots
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

---

## Disclaimer

Tayyib.io is an assistive tool, not a formal religious fatwa. Consult a qualified scholar or certified halal authority for critical dietary decisions.

## License

MIT
