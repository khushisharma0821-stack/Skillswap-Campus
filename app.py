"""SkillSwap Campus - Flask + SQLite"""
import os, secrets, sqlite3
from functools import wraps
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
# Set SECRET_KEY to stay logged in after a server restart
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(16)
DB = os.path.join(app.root_path, "skillswap.db")
ROLES = ("Mentor", "Learner", "Both")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
  email TEXT UNIQUE NOT NULL, password TEXT NOT NULL, course TEXT NOT NULL,
  year TEXT NOT NULL, bio TEXT DEFAULT '', role TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS skills(user_id INTEGER REFERENCES users(id),
  name TEXT COLLATE NOCASE, kind TEXT, UNIQUE(user_id, name, kind));
CREATE TABLE IF NOT EXISTS requests(id INTEGER PRIMARY KEY, sender_id INTEGER,
  mentor_id INTEGER, skill TEXT, message TEXT, status TEXT DEFAULT 'Pending');
"""

def db():
    """One database connection per page request."""
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(_):
    if "db" in g:
        g.db.close()

def save_skills(uid, kind, text):
    """Replace a user's skills using comma-separated text."""
    db().execute("DELETE FROM skills WHERE user_id=? AND kind=?", (uid, kind))
    for skill in text.split(","):
        if skill.strip():
            db().execute("INSERT OR IGNORE INTO skills VALUES(?,?,?)", (uid, skill.strip()[:30], kind))

def get_skills(uid, kind):
    return [r["name"] for r in db().execute("SELECT name FROM skills WHERE user_id=? AND kind=?", (uid, kind))]

def person(row):
    """A user plus only the skills their role allows."""
    p = dict(row)
    p["teach"] = get_skills(p["id"], "teach") if p["role"] != "Learner" else []
    p["learn"] = get_skills(p["id"], "learn") if p["role"] != "Mentor" else []
    return p

def init_db():
    db().executescript(SCHEMA)
    if db().execute("SELECT COUNT(*) FROM users").fetchone()[0]:
        return
    demo = [("Aisha Khan", "aisha", "BCA", "3rd", "Mentor", "Python, Flask, SQL", ""),
            ("Rohan Verma", "rohan", "B.Tech CSE", "2nd", "Learner", "", "Python, UI Design"),
            ("Meera Nair", "meera", "B.Des", "4th", "Both", "UI Design, Figma", "JavaScript"),
            ("Kabir Singh", "kabir", "BBA", "2nd", "Both", "Public Speaking, Excel", "Python"),
            ("Sara Thomas", "sara", "MCA", "1st", "Mentor", "JavaScript, HTML, CSS", "")]
    for name, user, course, year, role, teach, learn in demo:
        uid = db().execute("INSERT INTO users(name,email,password,course,year,bio,role) VALUES(?,?,?,?,?,?,?)",
            (name, f"{user}@demo.edu", generate_password_hash("demo1234"), course, year,
             "Happy to learn and grow with others on campus.", role)).lastrowid
        save_skills(uid, "teach", teach)
        save_skills(uid, "learn", learn)
    db().commit()

@app.before_request
def load_user():
    row = db().execute("SELECT * FROM users WHERE id=?", (session.get("uid"),)).fetchone()
    g.user = person(row) if row else None
    # CSRF protection: every POST must carry our secret token
    if request.method == "POST" and request.form.get("csrf") != session.get("csrf"):
        abort(400)
    session.setdefault("csrf", secrets.token_hex(16))

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not g.user:
            flash("Please log in first.")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped

def read_profile(f):
    """Read and validate the fields shared by register and profile."""
    data = {k: f.get(k, "").strip() for k in ("name", "course", "year", "bio", "role")}
    ok = (2 <= len(data["name"]) <= 50 and 2 <= len(data["course"]) <= 50
          and data["year"] in ("1st", "2nd", "3rd", "4th")
          and len(data["bio"]) <= 300 and data["role"] in ROLES)
    return data, ok

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        data, ok = read_profile(request.form)
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not ok or "@" not in email or len(password) < 8:
            flash("Check your details. Password needs at least 8 characters.")
        else:
            try:
                uid = db().execute("INSERT INTO users(name,course,year,bio,role,email,password) VALUES(?,?,?,?,?,?,?)",
                    (*data.values(), email, generate_password_hash(password))).lastrowid
                db().commit()
                session.clear()
                session["uid"] = uid
                flash("Account created. Now add your skills.")
                return redirect(url_for("profile"))
            except sqlite3.IntegrityError:
                flash("That email is already registered.")
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        row = db().execute("SELECT * FROM users WHERE email=?",
                           (request.form.get("email", "").strip().lower(),)).fetchone()
        if row and check_password_hash(row["password"], request.form.get("password", "")):
            session.clear()
            session["uid"] = row["id"]
            return redirect(url_for("dashboard"))
        flash("Wrong email or password.")
    return render_template("auth.html", mode="login")

@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        data, ok = read_profile(request.form)
        if ok:
            uid = g.user["id"]
            db().execute("UPDATE users SET name=?,course=?,year=?,bio=?,role=? WHERE id=?", (*data.values(), uid))
            save_skills(uid, "teach", request.form.get("teach", ""))
            save_skills(uid, "learn", request.form.get("learn", ""))
            db().commit()
            flash("Profile saved.")
            return redirect(url_for("dashboard"))
        flash("Please fill all required fields correctly.")
    return render_template("profile.html", teach=", ".join(get_skills(g.user["id"], "teach")),
                           learn=", ".join(get_skills(g.user["id"], "learn")))

def everyone_else():
    return [person(r) for r in db().execute("SELECT * FROM users WHERE id!=? ORDER BY name", (g.user["id"],))]

def recommend(people):
    """Simple rule, no ML: rank mentors by how many of my interests they teach."""
    wanted = {s.lower() for s in g.user["learn"]}
    for p in people:
        p["matches"] = [s for s in p["teach"] if s.lower() in wanted]
    return sorted((p for p in people if p["matches"]), key=lambda p: -len(p["matches"]))

@app.route("/explore")
@login_required
def explore():
    q = request.args.get("q", "").strip().lower()
    skill = request.args.get("skill", "").lower()
    people = everyone_else()
    all_skills = sorted({s for p in people for s in p["teach"] + p["learn"]}, key=str.lower)
    recommend(people)  # adds p["matches"]
    if q:
        people = [p for p in people if q in " ".join([p["name"], p["course"], *p["teach"], *p["learn"]]).lower()]
    if skill:
        people = [p for p in people if skill in [s.lower() for s in p["teach"] + p["learn"]]]
    return render_template("explore.html", people=people, all_skills=all_skills, q=q, skill=skill)

@app.post("/request/<int:mentor_id>")
@login_required
def send_request(mentor_id):
    row = db().execute("SELECT * FROM users WHERE id=?", (mentor_id,)).fetchone()
    skill = request.form.get("skill", "")
    message = request.form.get("message", "").strip()[:200]
    if (g.user["role"] == "Mentor" or not row or mentor_id == g.user["id"]
            or skill not in person(row)["teach"]):
        flash("Request not allowed. Your role must be Learner or Both.")
    elif db().execute("SELECT 1 FROM requests WHERE sender_id=? AND mentor_id=? AND skill=? AND status!='Rejected'",
                      (g.user["id"], mentor_id, skill)).fetchone():
        flash("You already have a request for this skill.")
    else:
        db().execute("INSERT INTO requests(sender_id,mentor_id,skill,message) VALUES(?,?,?,?)",
                     (g.user["id"], mentor_id, skill, message))
        db().commit()
        flash("Request sent.")
    return redirect(url_for("dashboard"))

@app.post("/respond/<int:req_id>/<any(Accepted,Rejected):status>")
@login_required
def respond(req_id, status):
    # Only the mentor who received it can answer a pending request
    db().execute("UPDATE requests SET status=? WHERE id=? AND mentor_id=? AND status='Pending'",
                 (status, req_id, g.user["id"]))
    db().commit()
    flash(f"Request {status.lower()}.")
    return redirect(url_for("dashboard"))

@app.route("/dashboard")
@login_required
def dashboard():
    def fetch(mine, other):
        return db().execute(f"""SELECT r.*, u.name, u.email FROM requests r
            JOIN users u ON u.id=r.{other} WHERE r.{mine}=? ORDER BY r.id DESC""", (g.user["id"],)).fetchall()
    return render_template("dashboard.html", incoming=fetch("mentor_id", "sender_id"),
                           sent=fetch("sender_id", "mentor_id"), matches=recommend(everyone_else())[:3])

with app.app_context():
    init_db()

if __name__ == "__main__":
    app.run(debug=True)  # debug is for your own computer only
