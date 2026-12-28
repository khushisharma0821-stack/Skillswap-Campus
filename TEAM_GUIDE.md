# SkillSwap Campus: Team Guide

## Run (Windows)
Double click run.bat, then open http://127.0.0.1:5000
Demo password for all: demo1234

## Demo (5 minutes)
1. Home page: explain the idea. Swapping skills is optional.
2. Log in as rohan@demo.edu (Learner).
3. Dashboard: stats and recommended mentors.
4. Explore: search and filter, then send a request to Aisha.
5. Log out, log in as aisha@demo.edu, accept it.
6. Log in as Rohan again: status is Accepted and the email is visible.

If a request for that skill already exists, choose another skill or mentor.

## Who explains what (3 members)
1. Frontend: templates/ and static/style.css
2. Backend: routes in app.py (register, login, sessions, requests)
3. Database: SQLite tables users, skills, requests

## Common questions
- Passwords are hashed, not stored as plain text.
- Recommendation is simple skill matching, not machine learning.
- Future scope: chat, ratings, group learning.
