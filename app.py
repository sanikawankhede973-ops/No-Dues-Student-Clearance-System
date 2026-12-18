from flask import Flask, render_template, request, redirect, url_for, session, flash
import mysql.connector
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

app = Flask(__name__)
app.secret_key = "change-this-secret-key-before-deployment"


def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="Yash@123",
        database="no_dues_db"
    )


ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "123"

DEPARTMENT_NAMES = {
    "library": "Library",
    "accounts": "Accounts",
    "lab": "Laboratory",
    "hod": "HOD"
}


def login_required(route_function):
    @wraps(route_function)
    def wrapper(*args, **kwargs):
        if "username" not in session:
            return redirect(url_for("home"))
        return route_function(*args, **kwargs)
    return wrapper


@app.route("/")
def home():
    if "username" in session:
        role = session.get("role")

        if role == "student":
            return redirect(url_for("dashboard"))
        elif role == "admin":
            return redirect(url_for("admin"))
        elif role == "teacher":
            return redirect(url_for("teacher_dashboard"))
        else:
            return redirect(url_for("department"))

    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        enrollment = request.form.get("enrollment", "").strip()
        department = request.form.get("department", "").strip()
        year = request.form.get("year", "").strip()
        semester = request.form.get("semester", "").strip()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not all([name, enrollment, department, year,
                    semester, username, password]):
            flash("Please fill all fields.")
            return redirect(url_for("register"))

        try:
            semester = int(semester)
            if semester not in [1, 2, 3, 4, 5, 6]:
                raise ValueError
        except ValueError:
            flash("Please select a valid semester.")
            return redirect(url_for("register"))

        conn = get_db_connection()
        cursor = conn.cursor()

        try:
            hashed_password = generate_password_hash(password)

            cursor.execute("""
                INSERT INTO students
                (name, enrollment, department, year,
                 semester, username, password)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (
                name, enrollment, department, year,
                semester, username, hashed_password
            ))

            conn.commit()
            flash("Registration successful. Please login.")
            return redirect(url_for("home"))

        except mysql.connector.IntegrityError:
            flash("Username or enrollment number already exists.")

        finally:
            cursor.close()
            conn.close()

    return render_template("register.html")


@app.route("/login", methods=["POST"])
def login():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    role = request.form.get("role", "").lower()

    if role == "admin":
        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session.clear()
            session["username"] = username
            session["role"] = "admin"
            return redirect(url_for("admin"))

        flash("Invalid admin username or password.")
        return redirect(url_for("home"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        user = None

        if role == "student":
            cursor.execute(
                "SELECT * FROM students WHERE username = %s",
                (username,)
            )
            user = cursor.fetchone()

        elif role == "teacher":
            cursor.execute(
                "SELECT * FROM teachers WHERE username = %s",
                (username,)
            )
            user = cursor.fetchone()

        elif role in DEPARTMENT_NAMES:
            cursor.execute(
                "SELECT * FROM departments WHERE username = %s",
                (username,)
            )
            user = cursor.fetchone()

            if user:
                actual = user["department_name"].strip().lower()
                expected = DEPARTMENT_NAMES[role].lower()

                if actual != expected:
                    user = None

        if user:
            stored_password = user["password"]

            try:
                password_ok = check_password_hash(
                    stored_password, password
                )
            except (ValueError, TypeError):
                password_ok = False

            if not password_ok:
                password_ok = (stored_password == password)

            if password_ok:
                session.clear()
                session["username"] = username
                session["role"] = role

                if role == "student":
                    session["student_id"] = user["id"]
                    return redirect(url_for("dashboard"))

                elif role == "teacher":
                    session["teacher_id"] = user["id"]
                    return redirect(url_for("teacher_dashboard"))

                return redirect(url_for("department"))

        flash("Invalid username or password.")
        return redirect(url_for("home"))

    finally:
        cursor.close()
        conn.close()


@app.route("/dashboard")
@login_required
def dashboard():
    if session.get("role") != "student":
        return redirect(url_for("home"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        student_id = session["student_id"]

        cursor.execute(
            "SELECT * FROM students WHERE id = %s",
            (student_id,)
        )
        student = cursor.fetchone()

        if not student:
            session.clear()
            return redirect(url_for("home"))

        # Student applications
        cursor.execute("""
            SELECT * FROM applications
            WHERE student_id = %s
            ORDER BY application_date DESC, id DESC
        """, (student_id,))

        applications = cursor.fetchall()

        latest_application = applications[0] if applications else None

        # Subject-wise clearance
        cursor.execute("""
            SELECT
                subjects.id AS subject_id,
                subjects.subject_name,
                subjects.subject_code,
                COALESCE(
                    subject_clearance.assignment_status, 'Pending'
                ) AS assignment_status,
                COALESCE(
                    subject_clearance.journal_status, 'Pending'
                ) AS journal_status,
                COALESCE(
                    subject_clearance.practical_status, 'Pending'
                ) AS practical_status,
                COALESCE(
                    subject_clearance.teacher_status, 'Pending'
                ) AS teacher_status,
                subject_clearance.remarks
            FROM subjects
            LEFT JOIN subject_clearance
                ON subjects.id = subject_clearance.subject_id
                AND subject_clearance.student_id = %s
            WHERE subjects.department = %s
              AND subjects.semester = %s
            ORDER BY subjects.subject_name
        """, (
            student_id,
            student["department"],
            student["semester"]
        ))

        subject_clearances = cursor.fetchall()

        # Department approvals of latest application
        department_approvals = []

        if latest_application:
            cursor.execute("""
                SELECT *
                FROM approvals
                WHERE application_id = %s
                ORDER BY FIELD(
                    department_name,
                    'Library',
                    'Accounts',
                    'Laboratory',
                    'HOD'
                )
            """, (latest_application["id"],))

            department_approvals = cursor.fetchall()

        # Check all subject statuses
        all_subjects_approved = (
            len(subject_clearances) > 0
            and all(
                item["teacher_status"] == "Approved"
                and item["assignment_status"] == "Approved"
                and item["journal_status"] == "Approved"
                and item["practical_status"] == "Approved"
                for item in subject_clearances
            )
        )

        # Check all department statuses
        all_departments_approved = (
            len(department_approvals) == 4
            and all(
                item["approval_status"] == "Approved"
                for item in department_approvals
            )
        )

        # Final combined clearance
        if not latest_application:
            final_clearance_status = "Not Applied"

        elif (
            any(
                item["approval_status"] == "Rejected"
                for item in department_approvals
            )
        ):
            final_clearance_status = "Rejected"

        elif (
            latest_application["status"] == "Approved"
            and all_subjects_approved
            and all_departments_approved
        ):
            final_clearance_status = "ALL CLEARANCES APPROVED"

        else:
            final_clearance_status = "Pending"

        return render_template(
            "dashboard.html",
            student=student,
            applications=applications,
            subject_clearances=subject_clearances,
            department_approvals=department_approvals,
            final_clearance_status=final_clearance_status,
            latest_application=latest_application
        )

    finally:
        cursor.close()
        conn.close()


@app.route("/apply", methods=["GET", "POST"])
@login_required
def apply():
    if session.get("role") != "student":
        return redirect(url_for("home"))

    if request.method == "POST":
        reason = request.form.get("reason", "").strip()

        if not reason:
            flash("Please enter the reason.")
            return redirect(url_for("apply"))

        conn = get_db_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("""
                INSERT INTO applications (student_id, reason, status)
                VALUES (%s, %s, 'Pending')
            """, (session["student_id"], reason))

            application_id = cursor.lastrowid

            departments = [
                "Library", "Accounts", "Laboratory", "HOD"
            ]

            for department_name in departments:
                cursor.execute("""
                    INSERT INTO approvals
                    (application_id, department_name, approval_status)
                    VALUES (%s, %s, 'Pending')
                """, (application_id, department_name))

            conn.commit()
            flash("Application submitted successfully.")
            return redirect(url_for("status"))

        finally:
            cursor.close()
            conn.close()

    return render_template("apply.html")


@app.route("/status")
@login_required
def status():
    if session.get("role") != "student":
        return redirect(url_for("home"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT * FROM applications
            WHERE student_id = %s
            ORDER BY application_date DESC
        """, (session["student_id"],))

        applications = cursor.fetchall()

        cursor.execute("""
            SELECT approvals.*
            FROM approvals
            JOIN applications
                ON approvals.application_id = applications.id
            WHERE applications.student_id = %s
            ORDER BY approvals.id DESC
        """, (session["student_id"],))

        approvals = cursor.fetchall()

        return render_template(
            "status.html",
            applications=applications,
            approvals=approvals
        )

    finally:
        cursor.close()
        conn.close()


@app.route("/department")
@login_required
def department():
    if session.get("role") not in DEPARTMENT_NAMES:
        return redirect(url_for("home"))

    department_name = DEPARTMENT_NAMES[session["role"]]

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT approvals.id AS approval_id,
                   approvals.application_id,
                   approvals.department_name,
                   approvals.approval_status,
                   approvals.remarks,
                   applications.reason,
                   applications.status,
                   applications.application_date,
                   students.name,
                   students.enrollment,
                   students.department,
                   students.year
            FROM approvals
            JOIN applications
                ON approvals.application_id = applications.id
            JOIN students
                ON applications.student_id = students.id
            WHERE approvals.department_name = %s
            ORDER BY applications.application_date DESC
        """, (department_name,))

        applications = cursor.fetchall()

        return render_template(
            "department.html",
            applications=applications,
            department_name=department_name
        )

    finally:
        cursor.close()
        conn.close()


@app.route("/approve/<int:approval_id>", methods=["POST"])
@login_required
def approve(approval_id):
    role = session.get("role")

    if role not in DEPARTMENT_NAMES:
        return redirect(url_for("home"))

    department_name = DEPARTMENT_NAMES[role]
    decision = request.form.get("decision", "").capitalize()
    remarks = request.form.get("remarks", "").strip()

    if decision not in ["Approved", "Rejected"]:
        flash("Invalid decision.")
        return redirect(url_for("department"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT * FROM approvals
            WHERE id = %s AND department_name = %s
        """, (approval_id, department_name))

        approval = cursor.fetchone()

        if not approval:
            flash("Application not found.")
            return redirect(url_for("department"))

        if role == "hod" and decision == "Approved":
            cursor.execute("""
                SELECT COUNT(*) AS pending_count
                FROM approvals
                WHERE application_id = %s
                  AND department_name != 'HOD'
                  AND approval_status != 'Approved'
            """, (approval["application_id"],))

            pending = cursor.fetchone()["pending_count"]

            if pending > 0:
                flash("Other departments must approve first.")
                return redirect(url_for("department"))

        cursor.execute("""
            UPDATE approvals
            SET approval_status = %s,
                remarks = %s,
                approved_at = CURRENT_TIMESTAMP
            WHERE id = %s
        """, (decision, remarks, approval_id))

        cursor.execute("""
            SELECT COUNT(*) AS rejected_count
            FROM approvals
            WHERE application_id = %s
              AND approval_status = 'Rejected'
        """, (approval["application_id"],))

        rejected = cursor.fetchone()["rejected_count"]

        cursor.execute("""
            SELECT COUNT(*) AS pending_count
            FROM approvals
            WHERE application_id = %s
              AND approval_status != 'Approved'
        """, (approval["application_id"],))

        pending = cursor.fetchone()["pending_count"]

        if rejected > 0:
            final_status = "Rejected"
        elif pending == 0:
            final_status = "Approved"
        else:
            final_status = "Pending"

        cursor.execute("""
            UPDATE applications
            SET status = %s
            WHERE id = %s
        """, (final_status, approval["application_id"]))

        conn.commit()
        flash("Application updated successfully.")

    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("department"))


@app.route("/teacher")
@login_required
def teacher_dashboard():
    if session.get("role") != "teacher":
        return redirect(url_for("home"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT id, teacher_name, department
            FROM teachers
            WHERE id = %s
        """, (session["teacher_id"],))

        teacher = cursor.fetchone()

        if not teacher:
            session.clear()
            return redirect(url_for("home"))

        cursor.execute("""
            SELECT subjects.id AS subject_id,
                   subjects.subject_name,
                   subjects.subject_code,
                   subjects.department,
                   subjects.semester
            FROM teacher_subjects
            JOIN subjects
                ON teacher_subjects.subject_id = subjects.id
            WHERE teacher_subjects.teacher_id = %s
            ORDER BY subjects.semester, subjects.subject_name
        """, (session["teacher_id"],))

        subjects = cursor.fetchall()

        return render_template(
            "teacher.html",
            teacher=teacher,
            subjects=subjects
        )

    finally:
        cursor.close()
        conn.close()


@app.route("/teacher/subject/<int:subject_id>")
@login_required
def teacher_subject(subject_id):
    if session.get("role") != "teacher":
        return redirect(url_for("home"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT subjects.*
            FROM subjects
            JOIN teacher_subjects
                ON subjects.id = teacher_subjects.subject_id
            WHERE subjects.id = %s
              AND teacher_subjects.teacher_id = %s
        """, (subject_id, session["teacher_id"]))

        subject = cursor.fetchone()

        if not subject:
            flash("Subject not assigned to you.")
            return redirect(url_for("teacher_dashboard"))

        cursor.execute("""
            SELECT students.id AS student_id,
                   students.name,
                   students.enrollment,
                   students.year,
                   students.semester,
                   COALESCE(
                       subject_clearance.assignment_status, 'Pending'
                   ) AS assignment_status,
                   COALESCE(
                       subject_clearance.journal_status, 'Pending'
                   ) AS journal_status,
                   COALESCE(
                       subject_clearance.practical_status, 'Pending'
                   ) AS practical_status,
                   COALESCE(
                       subject_clearance.teacher_status, 'Pending'
                   ) AS teacher_status,
                   subject_clearance.remarks
            FROM students
            LEFT JOIN subject_clearance
                ON students.id = subject_clearance.student_id
                AND subject_clearance.subject_id = %s
            WHERE students.department = %s
              AND students.semester = %s
            ORDER BY students.name
        """, (
            subject_id,
            subject["department"],
            subject["semester"]
        ))

        students = cursor.fetchall()

        return render_template(
            "teacher_subject.html",
            subject=subject,
            students=students
        )

    finally:
        cursor.close()
        conn.close()


@app.route(
    "/teacher/update-clearance/<int:subject_id>/<int:student_id>",
    methods=["POST"]
)
@login_required
def teacher_update_clearance(subject_id, student_id):
    if session.get("role") != "teacher":
        return redirect(url_for("home"))

    assignment = request.form.get(
        "assignment_status", "Pending"
    )
    journal = request.form.get(
        "journal_status", "Pending"
    )
    practical = request.form.get(
        "practical_status", "Pending"
    )
    remarks = request.form.get("remarks", "").strip()

    allowed = ["Pending", "Approved"]

    if (assignment not in allowed or
            journal not in allowed or
            practical not in allowed):
        flash("Invalid status selected.")
        return redirect(url_for(
            "teacher_subject", subject_id=subject_id
        ))

    teacher_status = "Approved" if (
        assignment == "Approved"
        and journal == "Approved"
        and practical == "Approved"
    ) else "Pending"

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT subjects.id
            FROM teacher_subjects
            JOIN subjects
                ON teacher_subjects.subject_id = subjects.id
            WHERE teacher_subjects.teacher_id = %s
              AND subjects.id = %s
        """, (session["teacher_id"], subject_id))

        subject = cursor.fetchone()

        if not subject:
            flash("You are not assigned to this subject.")
            return redirect(url_for("teacher_dashboard"))

        cursor.execute("""
            SELECT id
            FROM students
            WHERE id = %s
              AND department = (
                  SELECT department FROM subjects WHERE id = %s
              )
              AND semester = (
                  SELECT semester FROM subjects WHERE id = %s
              )
        """, (student_id, subject_id, subject_id))

        student = cursor.fetchone()

        if not student:
            flash("Student does not belong to this subject.")
            return redirect(url_for(
                "teacher_subject", subject_id=subject_id
            ))

        cursor.execute("""
            INSERT INTO subject_clearance
            (student_id, subject_id, assignment_status,
             journal_status, practical_status, teacher_status, remarks)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                assignment_status = VALUES(assignment_status),
                journal_status = VALUES(journal_status),
                practical_status = VALUES(practical_status),
                teacher_status = VALUES(teacher_status),
                remarks = VALUES(remarks)
        """, (
            student_id,
            subject_id,
            assignment,
            journal,
            practical,
            teacher_status,
            remarks
        ))

        conn.commit()
        flash("Student clearance updated successfully!")

    finally:
        cursor.close()
        conn.close()

    return redirect(url_for(
        "teacher_subject", subject_id=subject_id
    ))


@app.route("/admin")
@login_required
def admin():
    if session.get("role") != "admin":
        return redirect(url_for("home"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT applications.*, students.name,
                   students.enrollment, students.department,
                   students.year, students.username
            FROM applications
            JOIN students
                ON applications.student_id = students.id
            ORDER BY applications.application_date DESC
        """)

        applications = cursor.fetchall()

        cursor.execute("SELECT COUNT(*) AS total FROM students")
        total_students = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM applications")
        total_applications = cursor.fetchone()["total"]

        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM applications WHERE status = 'Pending'
        """)
        pending_applications = cursor.fetchone()["total"]

        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM applications WHERE status = 'Approved'
        """)
        approved_applications = cursor.fetchone()["total"]

        return render_template(
            "admin.html",
            applications=applications,
            total_students=total_students,
            total_applications=total_applications,
            pending_applications=pending_applications,
            approved_applications=approved_applications
        )

    finally:
        cursor.close()
        conn.close()


@app.route("/admin/students")
@login_required
def admin_students():
    if session.get("role") != "admin":
        return redirect(url_for("home"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT id, name, enrollment, department,
                   year, semester, username
            FROM students
            ORDER BY name
        """)

        students = cursor.fetchall()

        return render_template(
            "admin_students.html",
            students=students
        )

    finally:
        cursor.close()
        conn.close()


@app.route("/admin/teachers")
@login_required
def admin_teachers():
    if session.get("role") != "admin":
        return redirect(url_for("home"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT id, teacher_name, department, username
            FROM teachers
            ORDER BY teacher_name
        """)

        teachers = cursor.fetchall()

        return render_template(
            "admin_teachers.html",
            teachers=teachers
        )

    finally:
        cursor.close()
        conn.close()


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


if __name__ == "__main__":
    app.run(debug=True)