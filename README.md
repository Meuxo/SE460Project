# SCSU Campus Gym

Smart Gym Management System for SE460 (Team 1: Cemre Akgun, Anmol Silwal, Dominic Doytchev).

Students can sign up, book gym facilities, join fitness classes and get on a waitlist if a class is full. Staff check people in and out and manage the class schedule. The admin can change user roles, open or close facilities and see a usage report.

Live site: https://scsu-campus-gym.onrender.com
(it's on Render's free plan so the first load can take about a minute)

## Running it

```
pip install -r requirements.txt
python app.py
```

Then go to http://127.0.0.1:5000

## Logins

Usernames are `student`, `staff` and `admin`. The password for all three is `Huskies2026!`

New accounts need an @stcloudstate.edu email.

## Files

- app.py - routes and page logic
- database.py - database tables and sample data
- templates/ - the html pages
- static/css/style.css - styling
- docs/ - diagrams and screenshots for the report
