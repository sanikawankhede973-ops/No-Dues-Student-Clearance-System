from flask import Flask, render_template, request, redirect, session
import mysql.connector

app = Flask(__name__)
app.secret_key = "no_dues_project_secret_key"

# MySQL Database Connection
def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="Yash@123",
        database="no_dues_db"
    )


@app.route("/")
def home():
    return render_template("login.html")


@app.route("/login", methods=["POST"])
def login():
    username = request.form["username"]
    password = request.form["password"]
    role = request.form["role"]

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        if role == "student":
            cursor.execute(
                "SELECT * FROM students WHERE username=%s AND password=%s",
                (username, password)
            )
            user = cursor.fetchone()

        else:
            cursor.execute(
                "SELECT * FROM departments WHERE username=%s AND password=%s",
                (username, password)
            )
            user = cursor.fetchone()

        cursor.close()
        db.close()

        if user:
            session["username"] = username
            session["role"] = role

            if role == "student":
                return render_template("dashboard.html", username=username)

            elif role == "admin":
                return redirect("/admin")

            else:
                return redirect("/department")

        return "Invalid Username or Password! <a href='/'>Try Again</a>"

    except Exception as e:
        return f"Database Error: {e}"


@app.route("/apply", methods=["GET", "POST"])
def apply():
    if request.method == "GET":
        return render_template("apply.html")

    if "username" not in session or session["role"] != "student":
        return redirect("/")

    name = request.form["student_name"]
    enrollment = request.form["enrollment"]
    department = request.form["department"]
    year = request.form["year"]
    reason = request.form["reason"]

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute(
            "SELECT id FROM students WHERE username=%s",
            (session["username"],)
        )
        student = cursor.fetchone()

        if not student:
            return "Student record not found!"

        cursor.execute(
            "INSERT INTO applications (student_id, reason) VALUES (%s, %s)",
            (student[0], reason)
        )

        db.commit()
        cursor.close()
        db.close()

        return """
        <h1>Application Submitted Successfully!</h1>
        <h2>ZEAL POLYTECHNIC, PUNE</h2>
        <p>Your Application Status: Pending</p>
        <a href='/status'>Check Status</a>
        """

    except Exception as e:
        return f"Application Error: {e}"


@app.route("/status")
def status():
    if "username" not in session:
        return redirect("/")

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT a.id, a.reason, a.status, a.application_date
            FROM applications a
            JOIN students s ON a.student_id = s.id
            WHERE s.username = %s
        """, (session["username"],))

        applications = cursor.fetchall()

        cursor.close()
        db.close()

        return render_template("status.html", applications=applications)

    except Exception as e:
        return f"Status Error: {e}"


@app.route("/department")
def department():
    if "username" not in session or session["role"] not in [
        "library", "accounts", "lab", "hod"
    ]:
        return redirect("/")

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT a.id, a.reason, a.status, s.name, s.enrollment
            FROM applications a
            JOIN students s ON a.student_id = s.id
            ORDER BY a.id DESC
        """)

        applications = cursor.fetchall()

        cursor.close()
        db.close()

        return render_template(
            "department.html",
            applications=applications,
            username=session["username"],
            role=session["role"]
        )

    except Exception as e:
        return f"Department Error: {e}"


@app.route("/approve/<int:application_id>", methods=["POST"])
def approve(application_id):
    if "username" not in session or session["role"] not in [
        "library", "accounts", "lab", "hod"
    ]:
        return redirect("/")

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute(
            "UPDATE applications SET status='Approved' WHERE id=%s",
            (application_id,)
        )

        db.commit()
        cursor.close()
        db.close()

        return redirect("/department")

    except Exception as e:
        return f"Approval Error: {e}"


@app.route("/admin")
def admin():
    if "username" not in session or session["role"] != "admin":
        return redirect("/")

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT a.id, a.reason, a.status, s.name, s.enrollment
            FROM applications a
            JOIN students s ON a.student_id = s.id
            ORDER BY a.id DESC
        """)

        applications = cursor.fetchall()

        cursor.close()
        db.close()

        return render_template(
            "admin.html",
            applications=applications
        )

    except Exception as e:
        return f"Admin Error: {e}"


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


if __name__ == "__main__":
    @app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    name = request.form["name"]
    enrollment = request.form["enrollment"]
    department = request.form["department"]
    year = request.form["year"]
    username = request.form["username"]
    password = request.form["password"]

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("""
            INSERT INTO students
            (name, enrollment, department, year, username, password)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (name, enrollment, department, year, username, password))

        db.commit()
        cursor.close()
        db.close()

        return """
        <h2>Registration Successful!</h2>
        <a href="/">Login Here</a>
        """

    except Exception as e:
      @app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    name = request.form["name"]
    enrollment = request.form["enrollment"]
    department = request.form["department"]
    year = request.form["year"]
    username = request.form["username"]
    password = request.form["password"]

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("""
            INSERT INTO students
            (name, enrollment, department, year, username, password)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (name, enrollment, department, year, username, password))

        db.commit()
        cursor.close()
        db.close()

        return """
        <h2>Registration Successful!</h2>
        <a href="/">Login Here</a>
        """

    except Exception as e:
        return f"Registration Error: {e}"
    app.run(debug=True)