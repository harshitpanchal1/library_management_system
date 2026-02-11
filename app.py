from flask import Flask, render_template, request, redirect, session
import sqlite3
from datetime import datetime, timedelta

app = Flask(__name__)
app.secret_key = "library_secret"

# ---------------- DATABASE ---------------- #

def db():
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = db()

    conn.execute('''CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL)''')

    # MEMBERSHIP
    conn.execute('''CREATE TABLE IF NOT EXISTS members(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT NOT NULL,
        duration TEXT NOT NULL,
        start_date TEXT,
        end_date TEXT,
        status TEXT)''')

    conn.execute('''CREATE TABLE IF NOT EXISTS books(
        id INTEGER PRIMARY KEY,
        title TEXT,
        author TEXT,
        type TEXT)''')

    conn.execute('''CREATE TABLE IF NOT EXISTS issued(
        id INTEGER PRIMARY KEY,
        book_id INTEGER,
        issue_date TEXT,
        return_date TEXT,
        actual_return TEXT,
        fine INTEGER DEFAULT 0)''')

    conn.commit()
    conn.close()

init_db()

# ---------------- LOGIN ---------------- #

@app.route("/", methods=["GET","POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = db()
        user = conn.execute(
            "SELECT * FROM users WHERE username=? AND password=?",
            (username,password)).fetchone()
        conn.close()

        if user:
            session["role"] = user["role"]
            session["name"] = user["name"]
            return redirect("/dashboard")
        else:
            return "Invalid Credentials"

    return render_template("login.html")


# ---------------- add membership ---------------- #

@app.route("/add_membership", methods=["GET","POST"])
def add_membership():
    if session.get("role") != "admin":
        return "Access Denied"

    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        duration = request.form["duration"]

        if not name or not email or not duration:
            flash("All fields are mandatory")
            return redirect("/add_membership")

        start = datetime.today().date()

        if duration == "6":
            end = start + timedelta(days=180)
        elif duration == "12":
            end = start + timedelta(days=365)
        else:
            end = start + timedelta(days=730)

        conn = db()
        conn.execute(
            "INSERT INTO members(name,email,duration,start_date,end_date,status) VALUES(?,?,?,?,?,?)",
            (name,email,duration,start,end,"Active"))
        conn.commit()
        conn.close()

        flash("Membership Added Successfully")
        return redirect("/dashboard")

    return render_template("add_membership.html")


# ---------------- DASHBOARD ---------------- #

@app.route("/dashboard")
def dashboard():
    if "role" not in session:
        return redirect("/")
    return render_template("dashboard.html")

# ---------------- CHART PAGE ---------------- #

@app.route("/chart")
def chart():
    return render_template("chart.html")

# ---------------- MAINTENANCE ---------------- #

#add book
@app.route("/add_book", methods=["GET","POST"])
def add_book():
    if session.get("role") != "admin":
        return "Access Denied"

    if request.method == "POST":
        title = request.form["title"]
        author = request.form["author"]
        book_type = request.form["type"]

        if not title or not author:
            return "All fields mandatory"

        conn = db()
        conn.execute("INSERT INTO books(title,author,type) VALUES(?,?,?)",
                     (title,author,book_type))
        conn.commit()
        conn.close()
        return redirect("/dashboard")

    return render_template("add_book.html")

#issue book
@app.route("/update_book", methods=["GET","POST"])
def update_book():
    if session.get("role") != "admin":
        return "Access Denied"

    conn = db()
    books = conn.execute("SELECT * FROM books").fetchall()

    if request.method == "POST":
        book_id = request.form["book_id"]
        title = request.form["title"]
        author = request.form["author"]
        serial = request.form["serial"]

        if not book_id or not title or not author or not serial:
            flash("All fields mandatory")
            return redirect("/update_book")

        conn.execute(
            "UPDATE books SET title=?, author=?, serial_no=? WHERE id=?",
            (title,author,serial,book_id))
        conn.commit()
        flash("Book Updated")

    conn.close()
    return render_template("update_book.html", books=books)


# ---------------- TRANSACTIONS ---------------- #

@app.route("/issue_book", methods=["GET","POST"])
def issue_book():
    conn = db()
    books = conn.execute("SELECT * FROM books").fetchall()

    if request.method == "POST":
        book_id = request.form.get("book_id")

        if not book_id:
            return "Select a Book"

        issue_date = datetime.today().date()
        return_date = issue_date + timedelta(days=15)

        conn.execute(
            "INSERT INTO issued(book_id,issue_date,return_date) VALUES(?,?,?)",
            (book_id,issue_date,return_date))
        conn.commit()
        conn.close()
        return redirect("/dashboard")

    return render_template("issue_book.html", books=books)

@app.route("/return_book", methods=["GET","POST"])
def return_book():
    conn = db()
    records = conn.execute(
        "SELECT issued.id, books.title, books.author, issued.return_date "
        "FROM issued JOIN books ON books.id=issued.book_id "
        "WHERE actual_return IS NULL").fetchall()

    if request.method == "POST":
        issue_id = request.form["issue_id"]
        today = datetime.today().date()

        record = conn.execute(
            "SELECT return_date FROM issued WHERE id=?",
            (issue_id,)).fetchone()

        due = datetime.strptime(record["return_date"], "%Y-%m-%d").date()

        fine = 0
        if today > due:
            fine = (today - due).days * 10  # 10 per day

        conn.execute(
            "UPDATE issued SET actual_return=?, fine=? WHERE id=?",
            (today,fine,issue_id))
        conn.commit()
        conn.close()

        session["fine"] = fine
        session["issue_id"] = issue_id

        return redirect("/pay_fine")

    return render_template("return_book.html", records=records)

# ---------------- FINE ---------------- #

@app.route("/return_book", methods=["GET","POST"])
def return_book():
    conn = db()
    records = conn.execute(
        "SELECT issued_books.*, books.title FROM issued_books "
        "JOIN books ON books.id = issued_books.book_id "
        "WHERE return_date IS NULL").fetchall()

    if request.method == "POST":
        issue_id = request.form["issue_id"]
        today = datetime.today().date()

        record = conn.execute(
            "SELECT due_date FROM issued_books WHERE id=?",
            (issue_id,)).fetchone()

        due = datetime.strptime(record["due_date"], "%Y-%m-%d").date()
        fine = 0

        if today > due:
            fine = (today - due).days * 10

        conn.execute(
            "UPDATE issued_books SET return_date=?, fine=? WHERE id=?",
            (today,fine,issue_id))
        conn.commit()
        conn.close()

        session["fine"] = fine
        return redirect("/pay_fine")

    return render_template("return_book.html", records=records)


# ---------------- REPORTS ---------------- #

@app.route("/reports")
def reports():
    conn = db()
    total_books = conn.execute("SELECT COUNT(*) FROM books").fetchone()[0]
    total_members = conn.execute("SELECT COUNT(*) FROM members").fetchone()[0]
    total_issued = conn.execute("SELECT COUNT(*) FROM issued_books").fetchone()[0]
    conn.close()

    return render_template("reports.html",
                           books=total_books,
                           members=total_members,
                           issued=total_issued)

if __name__ == "__main__":
    app.run(debug=True)

# ---------------- User management ---------------- #

@app.route("/user_management", methods=["GET","POST"])
def user_management():
    if session.get("role") != "admin":
        return "Access Denied"

    if request.method == "POST":
        name = request.form["name"]
        username = request.form["username"]
        password = request.form["password"]
        role = request.form["role"]

        if not name or not username or not password:
            flash("Name, Username, Password mandatory")
            return redirect("/user_management")

        conn = db()
        conn.execute(
            "INSERT INTO users(name,username,password,role) VALUES(?,?,?,?)",
            (name,username,password,role))
        conn.commit()
        conn.close()

        flash("User Created Successfully")
        return redirect("/dashboard")

    return render_template("user_management.html")


