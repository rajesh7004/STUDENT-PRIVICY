# STUDENT-PRIVICY: Privacy Preserving University Analysis

A full-stack university analytics demo built with FastAPI, SQLAlchemy, SQLite, and React. Seed records are generated with Faker; no real student data is included. See the synopsis pipeline section below for the ML engine.

## Run locally

Use Python 3.11+ and Node.js. In the first terminal, run these commands from the repository root:

```powershell
cd backend
pip install -r requirements.txt
python -m scripts.seed
uvicorn app.main:app --reload
```

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 for the app and http://localhost:8000/docs for the API.

## Import a university dataset

From `backend`, place `students.csv`, `marks.csv`, `attendance.csv`, `lms_activity.csv`, and `placements.csv` in `data/university_500/`. Create student logins with one supplied initial password:

```powershell
python -m scripts.import_dataset --folder data/university_500 --password "Welcome@123"
```

Or provide `credentials.csv` with `usn,password` columns (the credentials file can be in the dataset folder):

```powershell
python -m scripts.import_dataset --folder data/university_500 --credentials credentials.csv
```

The importer uses each student's USN as the username and never generates or prints passwords. It stops before writing if a password is missing, a CSV is invalid, or account details conflict. Passwords for accounts that already exist are preserved. Re-importing replaces the academic rows for the imported USNs; unrelated students and accounts are left intact.

Admins can register staff at `/admin/register-staff` and students at `/admin/register-student`; newly created credentials appear on screen for 10 seconds.

Admin account and student directories support search, filters, and pagination through `GET /api/admin/users` and `GET /api/admin/students`. Permanent deletion is available through `DELETE /api/admin/users/{id}/permanent` and `DELETE /api/admin/students/{id}`; the existing `DELETE /api/admin/users/{id}` continues to deactivate an account.

## Demo accounts

| Role | Username | Password |
| --- | --- | --- |
| Admin | `admin` | `Admin@123` |
| Staff | `staff_mca` | `Staff@123` |
| Student | `student1` | `Student@123` |

The seed command can be run again safely. It keeps existing accounts and data without resetting passwords.

## Configuration

SQLite at `backend/university.db` is used by default. The backend reads `DATABASE_URL`, `SECRET_KEY`, `ACCESS_TOKEN_MINUTES`, and `FRONTEND_ORIGIN` from its environment or a `.env` file. Copy `backend/.env.example` to `backend/.env` to set persistent local values. For PostgreSQL, set a SQLAlchemy URL such as `postgresql+psycopg://user:password@localhost/database`.

## Privacy methods

- **Masking:** Staff output drops names, USNs, email addresses, phones, and internal record IDs. A salted SHA-256 helper is available when stable pseudonyms are needed.
- **Generalization and k-anonymity:** Age, postal code, and CGPA are converted to bands. The privacy engine coarsens quasi-identifiers and suppresses any remaining groups smaller than k.
- **Differential privacy:** Count, mean, and histogram queries add Laplace noise calibrated to sensitivity and epsilon. Results are clamped to useful ranges. Each user's epsilon spend is tracked per day and checked against the administrator's budget.
- **Privacy and utility:** The admin report compares true and noisy CGPA estimates at epsilon 0.1, 0.5, 1, 2, 5, and 10. The dashboard plots percentage error against epsilon.

## Objective to implementation map

| Objective | Backend modules and routes | Frontend page |
| --- | --- | --- |
| University analysis: department outcomes, passes, attendance, placements | `app/services/analytics_service.py`, `app/routers/admin.py`, `app/routers/staff.py` | `src/pages/AdminPage.jsx`, `src/pages/StaffPage.jsx` |
| Privacy: masking, generalization, k-anonymity, DP, access control, audit | `app/privacy/`, `app/dependencies.py`, `app/routers/` | `src/components/ProtectedRoute.jsx`, role dashboards |
| Utility versus privacy across epsilon | `app/privacy/utility.py`, `/admin/privacy-utility-report`, `/staff/comparison` | Privacy charts in admin and staff pages |

Staff-only exact department summary is available at `GET /api/staff/summary`. A student passes when every recorded subject score is at least 40% of its maximum; students with no marks are excluded from the passing percentage and counted as `no_marks_yet`. Staff can view and manage subject records through `GET /api/staff/students/{student_id}/subjects`, `PUT /api/staff/students/{student_id}/subjects/{subject}`, `POST /api/staff/students/{student_id}/subjects`, and `DELETE /api/staff/students/{student_id}/subjects/{subject}`. These routes enforce the staff member's department.

## Analytics / ML engine (synopsis pipeline)

The synopsis pipeline is implemented end to end:

```
Student + attendance + LMS records
  -> preprocess (dedupe, clip, fill gaps, risk label)          app/ml/engine.py: preprocess
  -> anonymize + k-anonymity (generalize, coarsen, suppress)   app/privacy/k_anonymity.py, engine.build_released_table
  -> differential privacy (DP logistic regression + Laplace)   app/ml/dp_logreg.py, app/privacy/differential_privacy.py
  -> analytics: performance trends, dropout risk, resource plan app/ml/engine.py
  -> role-based dashboards (admin, staff, student)             frontend/src/pages/AdminPage.jsx, StaffPage.jsx
```

- **Dropout-risk model:** logistic regression trained by *objective perturbation* (Chaudhuri et al., 2011), so the published weights are epsilon-DP. It only ever sees the released table: generalized age band, department, semester and numeric academic/LMS features scaled with public bounds. No names, USNs, emails, phones, pincodes or gender.
- **Risk label:** the seed data has no real dropout outcome, so `risk_label` marks a student at risk when at least two of four warning conditions hold (average marks < 50, attendance < 65, study hours < 8, LMS logins < 3). Replace it with the institution's real flag when you have one.
- **Privacy-utility evaluation:** `GET /api/admin/ml/privacy-utility` sweeps k and epsilon and reports accuracy on true held-out rows against a non-private baseline, then recommends the strongest setting within 5 accuracy points of that baseline.
- **Staff view:** `GET /api/staff/ml/insights?epsilon=` scores only the caller's department with the admin-published model and returns noisy per-semester means, noisy high-risk counts and a resource plan (remedial sections, counselling hours). It charges the daily privacy budget.

| Endpoint | Role | Purpose |
| --- | --- | --- |
| `POST /api/admin/ml/train` | admin | Train and publish the DP risk model (`k`, `epsilon`) |
| `GET /api/admin/ml/model` | admin | Latest published model summary |
| `GET /api/admin/ml/privacy-utility` | admin | Accuracy across k and epsilon, with recommendation |
| `GET /api/admin/ml/insights` | admin | Institution-wide noisy trends and resource plan |
| `GET /api/admin/ml/preprocessing` | admin | Cleaning and normalization report |
| `GET /api/staff/ml/insights` | staff | Department-only noisy insights, budget-charged |

Run `python -m scripts.seed` again after upgrading: it adds LMS activity rows for existing students without touching accounts or other data. Then sign in as `admin`, open the Analytics / ML engine panel, train a model, and staff accounts can run their insights.

`diffprivlib` (named in the synopsis) is not required: the DP logistic regression is implemented directly in `app/ml/dp_logreg.py` and can be swapped for `diffprivlib.models.LogisticRegression` if your guide wants that library.

## Screenshots

Screenshot area for the login and role dashboards.

## Verification

From `backend`, run `python -m pytest -q`. From `frontend`, run `npm run build`.

