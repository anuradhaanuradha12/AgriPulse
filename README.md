# KrushiIQ Nova – AI-Powered Smart Agriculture & Farm Decision Support System (v3.0, software-only)

Full-stack implementation of the 30-feature KrushiIQ Nova specification as a **pure software project**:
farmer-entered soil data, uploaded crop images, historical datasets, weather APIs and machine-learning
models. All IoT/hardware layers (ESP32 firmware, telemetry simulator, sensor ingestion, valves) have been
removed; every feature works from data the farmer enters in the app.

## Stack

- **Backend**: Python 3.10+ / Flask + Flask-SocketIO, MongoDB (or `mongomock://` in-memory), JWT auth,
  scikit-learn Random Forest models, ReportLab PDF export, Pillow-based image analysis.
- **Frontend**: React 18 (Vite) + Tailwind CSS v4, Socket.IO live updates, multilingual UI (8 languages).

## Project structure

```
agripulse/
├── backend/
│   ├── app.py                    entry point (REST, Socket.IO handlers, admin seeding)
│   ├── config.py / .env          configuration
│   ├── db.py                     PyMongo + mongomock, collection indexes
│   ├── routes/
│   │   ├── auth_routes.py        register / login / profile / password change
│   │   ├── farm_routes.py        farm CRUD (multiple farms per farmer)
│   │   ├── soil_routes.py        manual soil data entry, validation, insights, geolocation profiling
│   │   ├── crop_routes.py        ML crop recommendation, suitability, fertilizer plan, sowing/harvest
│   │   ├── irrigation_routes.py  ML irrigation prediction, schedule generator, water logs & saving analysis
│   │   ├── crop_health_routes.py leaf image analysis, severity, prevention, pest reference, health score
│   │   ├── growth_routes.py      sowing, growth stages, crop cycles, yield prediction
│   │   ├── activity_routes.py    farm activity log (irrigation / fertilizer / pesticide / sowing / harvest)
│   │   ├── report_routes.py      personalized recommendations, full farm report, PDF export
│   │   ├── alert_routes.py       NPK / weather / soil alerts
│   │   ├── ai_routes.py          Gemini agronomist (report + chat, 8 languages)
│   │   ├── admin_routes.py       cooperative stats, farmer registry, data reports (CSV/PDF)
│   │   ├── weather_routes.py     current weather, forecast, agricultural advisories
│   │   └── ml_routes.py          legacy-compatible ML endpoints + model metrics
│   ├── services/
│   │   ├── soil_analysis.py      manual-entry pipeline: store -> alerts -> WebSocket
│   │   ├── advisory.py           fertilizer, irrigation schedule, water analysis, sowing/harvest, health score
│   │   ├── crop_health.py        leaf-image computer-vision pipeline (Pillow + rule classification)
│   │   ├── knowledge_base.py     12 crops, 12 diseases, 6 pests (agronomic reference data)
│   │   ├── weather_service.py    OpenWeatherMap + deterministic offline weather engine
│   │   ├── soil_service.py       Nominatim + ISRIC SoilGrids geolocation soil profiling
│   │   └── gemini_service.py     Gemini prompts + offline rule-based agronomist
│   ├── ml/
│   │   ├── train_models.py       trains crop classifier, irrigation regressor, yield regressor
│   │   ├── train_crop_disease_variant.py  rebuilds ml/models/crop_disease_cnn.joblib
│   │   └── predictor.py          model loading + inference
│   └── tests/test_api.py         38-test API suite (runs on mongomock, no MongoDB needed)
└── frontend/
    └── src/ pages/ (Dashboard, Soil, Weather, Crops, Irrigation, CropHealth, Growth,
        Activities, Reports, Agronomist, Alerts, admin/) components/ context/ i18n.js
```

## Requirements

- Python 3.10–3.12, Node.js 18+
- MongoDB 6+ on `localhost:27017`, **or** nothing at all: set `MONGO_URI=mongomock://` (in-memory)
- Optional: Gemini API key (https://aistudio.google.com/app/apikey) and OpenWeatherMap API key

## Run the backend

```bash
cd backend
python -m venv venv
# Windows: venv\Scripts\activate      macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
# edit .env: JWT secrets, optional GEMINI_API_KEY / OPENWEATHER_API_KEY
python app.py
```

First start trains the three ML models (~10 s) and seeds the admin account.
Health check: http://localhost:5000/api/health
Optional demo data (3 farmers with soil history, water logs, activities): `python seed_demo.py`

## Run the frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The dev server proxies `/api` and `/socket.io` to the backend.

**Logins**: Admin `admin@agripulse.local` / `Admin@123` (change in `.env`). Farmers register from the UI.
Demo staff accounts are seeded on first start (all with `Staff@123`):

| Role | Email | Lands on |
|------|-------|----------|
| Agronomist | `agronomist@agripulse.local` | `/consultations` – farmer question queue |
| Buyer | `buyer@agripulse.local` | `/market` – browse produce, place orders |
| Government officer | `government@agripulse.local` | `/oversight` – district dashboard, advisories, audit |

Admins create/replace staff from **Control center → Staff accounts** (`POST /api/admin/users`);
registration in the UI stays farmer-only.

## Feature map (spec -> implementation)

| # | Feature | Where |
|---|---------|-------|
| 1 | Soil parameter management (manual N,P,K,pH,moisture,temp) | Soil page + `/api/soil/data` |
| 2-4 | Weather monitoring, live API, forecast analysis | Weather page + `/api/weather` |
| 5-6 | Crop recommendation (multi-crop, suitability values) | Crops page + `/api/crops/recommend` |
| 7 | Crop suitability analysis for a chosen crop | `/api/crops/suitability` |
| 8 | Irrigation requirement prediction (ML+rules) | `/api/irrigation/predict` |
| 9-10 | Water requirement estimation + smart schedules | `/api/irrigation/requirement`, `/schedule` |
| 11-12 | Water usage tracking + water-saving analysis | `/api/irrigation/water-logs`, `/water-analysis` |
| 13-14 | Nutrient deficiency detection + alerts | soil pipeline + `/api/alerts` |
| 15-16 | Fertilizer recommendation + split schedule | `/api/crops/fertilizer` |
| 17-19 | Disease detection from leaf image, severity, prevention | Crop health page + `/api/crop-health/analyze` |
| 20 | Pest/symptom identification reference | `/api/crop-health/pests` |
| 21 | Crop health score (0-100) | `/api/crop-health/score` |
| 22 | Yield prediction (Random Forest) | `/api/growth/yield` |
| 23-24 | Harvest time + sowing recommendation | `/api/crops/harvest`, `/api/crops/sowing` |
| 25 | Crop growth tracking (stages, progress) | Growth page + `/api/growth` |
| 26 | Farm activity management | Activities page + `/api/activities` |
| 27 | AI agricultural assistant (chat + voice) | Agronomist page + `/api/ai/agronomist` |
| 28 | Personalized farm recommendations | `/api/reports/personal` |
| 29 | Farm analytics dashboard | Dashboard page |
| 30 | AI-based downloadable farm reports (PDF) | Reports page + `/api/reports/farm` |
| 31 | Plot / field records | Farm ops page + `/api/plots` |
| 32 | Task calendar with due dates | Farm ops page + `/api/tasks` |
| 33 | Expense ledger, input inventory, harvest, sales & margin | Farm ops page + `/api/expenses`, `/api/inventory`, `/api/harvest`, `/api/sales`, `/api/ops/summary` |
| 34 | Expert consultation queue (farmer → agronomist) | Consultations page + `/api/consultations` |
| 35 | Produce listings & buyer orders (fulfilment books a sale) | Marketplace page + `/api/market/listings`, `/api/market/orders` |
| 36 | District advisories broadcast | Oversight page + `/api/advisories` |
| 37 | Government oversight: crop mix, production, margins, regions, audit trail | Oversight page + `/api/gov/overview`, `/api/gov/regions`, `/api/gov/audit` |
| 38 | Staff roles & account lifecycle | Staff accounts page + `/api/admin/users` |
| 39 | Scheduled weather-alert worker + per-farm alert preferences/thresholds | `services/alert_engine.py`, `/api/alerts/<farm>/preferences`, `/api/alerts/<farm>/refresh`, Alerts page |
| 40 | Plot boundary sketch (click-to-draw corners, area share stored) | Farm ops → Plots + `boundary` on `/api/plots` |
| 41 | Irrigation running-cost estimator (electric / diesel / solar) | `/api/irrigation/cost` + Irrigation page |
| 42 | Harvest readiness checklist with go/no-go score | `/api/growth/harvest-checklist` + Growth page |
| 43 | Whole-page regional-language translation (8 languages) | language picker + `src/translate.js` (Google Translate widget) |

## PRD completeness status

Checked against the PRD's 20 functional + 35 new features: **34 complete, 9 partial, 12 missing (62%)**.
"Partial" means the endpoint and screen exist but a named requirement is absent; the detail is in the
honest limitations section.

**Functional requirements** — 16 complete, 3 partial, 1 missing:

- Partial: FR-01 registration (no mobile number / verification), FR-02 auth recovery (no password reset,
  refresh tokens or session list), FR-04 farmer profile (no units/notification preferences).
- Missing: FR-07 soil report upload (manual entry only; no OCR).

**New features** — 18 complete, 6 partial, 11 missing:

- Partial: NF-02 plot boundary (sketch grid, not a satellite basemap), NF-06 soil amendment (a lime/gypsum
  line, not a planner), NF-12 yield scenarios (one estimate, not three), NF-16 IPM guide (management text on
  a diagnosis, no guide screen), NF-17 weather risk calendar (forecast + advisories, no calendar view),
  NF-22 fertilizer log (logged as a generic activity).
- Missing: NF-03 soil OCR, NF-07 crop rotation, NF-08 intercropping, NF-09 variety comparison, NF-18
  weather-aware task rescheduling, NF-19 rainfall history, NF-25 supplier directory, NF-26 market price
  board, NF-27 price trend comparison, NF-30 loan/scheme library, NF-33 community Q&A.

Out of scope of the PRD but implemented here: the **buyer** and **government** roles (marketplace with
orders, advisories, district oversight, audit trail). The PRD's Content Manager and Support Agent roles
do not exist in this build.

### Role model

Five roles share one JWT: `farmer`, `agronomist`, `buyer`, `government`, `admin`. Guards live in
`utils.roles_required`; the UI redirects each role to its workspace and hides farm-only pages from
non-farm roles. Privileged mutations (staff changes, advisory publishing, order transitions,
consultation claims) write to `audit_logs`, visible to government and admin.

## Machine learning notes

Training data is generated from agronomic crop profiles (12 South-Indian crops), a water-balance model
and a yield-response model, because no field dataset is supplied. Typical metrics (`backend/ml/models/metrics.json`):
crop classifier accuracy ≈ 0.97, irrigation regressor R² ≈ 0.98, yield regressor R² ≈ 0.98.
To train on real data: place `backend/ml/data/crop_dataset.csv` (columns of `CROP_FEATURES` + `label`)
and run `python -m ml.train_models`.

## Crop-health image analysis: how it really works

This is **not** a CNN. There is no TensorFlow model bundled. `services/crop_health.py` runs a transparent
computer-vision pipeline with Pillow: leaf segmentation, then necrotic / chlorotic / powdery pixel-ratio
and spot-density extraction, matched against a rule table of 12 diseases + 6 pests, with severity estimated
from the affected-leaf-area percentage. It genuinely inspects pixels and works offline, but its accuracy
on real field photos is far below a trained deep model — see the honest limitations section below.

### Optional model variant (`crop_disease_cnn.joblib`)

Drop a joblib payload at `backend/ml/models/crop_disease_cnn.joblib` with keys `model`, `classes` and
`feature_names` (`necrotic_ratio, chlorotic_ratio, powdery_ratio, spot_density, leaf_area_ratio, green_ratio`)
and the pipeline will call it on the same feature vector. The model is **advisory only**: the rule
classifier still produces the public `category`, `confidence`, severity and advice, and the response only
adds a `model_variant` block when the model agrees with a non-healthy rule result. A missing or broken
model file simply leaves the software-only behaviour untouched.

The bundled variant is `RandomForestClassifier` trained by
`python -m ml.train_crop_disease_variant` on synthetic feature vectors labelled by the rule pipeline, so it
reproduces that decision boundary (≈0.99 agreement) as a consistency check. It is a placeholder for a real
CNN export, not a deep model.

## Testing

```bash
cd backend
python -m unittest tests.test_api tests.test_crop_health_model_variant tests.test_farm_ops tests.test_roles tests.test_harvest_alerts_cost -v
# 73 tests on mongomock: 38 API + 6 model variant + 11 farm ops + 10 role workflows + 8 alerts/plots/cost/checklist
```

Covers auth (+password change), farm CRUD & access control, soil entry validation & alert generation,
crop recommendation/suitability/fertilizer/sowing/harvest, irrigation prediction/schedule/water logs/analysis,
health score, real image uploads (healthy vs diseased vs non-leaf), growth staging, yield prediction,
activities CRUD, weather, AI report (offline engine), farm report JSON+PDF, admin role checks and
cascading delete. Frontend: `npm run build` must succeed; the app was additionally smoke-tested in Chrome
against the live API.

## Honest limitations (read this before your review)

1. **ML training data is synthetic.** Models learn from agronomic profiles and response functions, so the
   high R²/accuracy numbers reflect those assumptions, not measured field data.
2. **Disease detection is rule-based image processing, not a CNN.** It recognizes symptom *patterns*
   (brown spots, yellowing, white powder), not exact pathogens. Real-world accuracy is moderate at best;
   a PlantVillage-trained MobileNetV2 would be the real upgrade path.
3. **Weather without an API key is a deterministic model**, not a real forecast (it looks plausible;
   set `OPENWEATHER_API_KEY` for live data).
4. **Yield predictions are indicative estimates** (t/ha with assumptions for rainfall/fertilizer), not
   calibrated to your farm.
5. **SoilGrids/Nominatim profiling** gives regional texture/pH — no substitute for a lab soil test.
6. **Socket.IO uses the threading async mode** (Eventlet is deprecated on Python 3.12+); fine for demos.
7. **Alerts are generated in-process, not queued.** `services/alert_engine.py` runs a daemon thread inside the
   API process (no Celery/RQ), so alerts only fire while the backend is running, and only for farms with a
   saved location. There is still no email/SMS/push delivery: alerts appear in the app and over Socket.IO.
8. **The plot boundary is a normalised sketch, not a geo-referenced polygon.** Corners are stored on a
   0-100 grid along with the sketched area share; they are not map coordinates and are not used in any
   area or yield calculation.
9. **Translated pages are machine-translated in the browser.** Picking a language other than English loads
   Google Translate's website widget, which rewrites the rendered page (headings, alerts, advice, tables)
   into the chosen language. It needs an internet connection, sends page text to Google, and the wording is
   machine quality; English works offline. The ~25 navigation labels also have built-in dictionaries.
