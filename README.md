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

## Demo accounts

Password for each account: **`Huskies2026!`**

| Role | Username |
| --- | --- |
| Student | `student` |
| Staff | `staff` |
| Admin | `admin` |

New accounts are students and must use an `@stcloudstate.edu` email address.

This is an unofficial student project for classroom demonstration. It does not process payments or verify student identity or enrollment.

## Main files

- `app.py` — Flask routes, sessions, and form checks
- `database.py` — SQLite tables and sample data
- `templates/` — HTML pages
- `static/css/style.css` — page styling
