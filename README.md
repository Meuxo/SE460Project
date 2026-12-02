# SCSU Campus Gym

A small Flask and SQLite project for a university class demonstration. SCSU students have free access to reserve facilities, join fitness classes, and check in at the gym. Staff can record check-ins, and admins can update user roles and facility availability.

## Run the application

From PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). If Flask is not installed yet, run `python -m pip install -r requirements.txt`.

The SQLite database is `instance\campus_gym.sqlite`. Existing database records are kept when the application starts. Sample data is added only when it is missing.

## Live demo

Hosted on Render (free plan): https://scsu-campus-gym.onrender.com

The free plan sleeps after 15 minutes with no traffic, so the first load can take about a minute. Open it a few minutes before presenting. The database is SQLite on Render's disk, so it goes back to the sample data every time the site redeploys.

Render settings if it ever needs to be recreated:

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app`
- Environment variable: `SECRET_KEY` (any long random string)

Every push to `main` redeploys automatically.

## Demo accounts

Password for each account: **`Huskies2026!`**

| Role | Username |
| --- | --- |
| Student | `student` |
| Staff | `staff` |
| Admin | `admin` |

New accounts are students and must use an `@stcloudstate.edu` email address.

This is an unofficial student project for classroom demonstration. It does not process payments or verify student identity or enrollment.

## What's done

- Student registration with SCSU email and waiver checkbox, login by role
- Facility reservations by date and time slot
- Fitness class registration, plus a waitlist when a class is full (first in line gets the spot when someone cancels). Boxing Basics starts full so the waitlist can be shown.
- Staff check-in / check-out with live occupancy
- Admin roles, facility on/off, and a usage report (check-ins per day, busiest hours, class fill, facility bookings)

## Still to do

- **Anmol:** staff class schedule page (`/staff/classes`). Right now it only lists classes. It needs add, edit, and cancel. Route is `manage_classes` in `app.py` and the page is `templates/manage_classes.html`.

## Main files

- `app.py` — Flask routes, sessions, and form checks
- `database.py` — SQLite tables and sample data
- `templates/` — HTML pages
- `static/css/style.css` — page styling
