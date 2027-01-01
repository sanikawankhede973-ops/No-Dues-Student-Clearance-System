import os
from datetime import datetime
from functools import wraps

from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash
)
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import inspect, text
from werkzeug.security import generate_password_hash, check_password_hash


app = Flask(__name__)

app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY", "change-this-secret-key-before-deployment"
)

database_url = os.environ.get("DATABASE_URL", "sqlite:///no_dues.db")

if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)

app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)


DEPARTMENTS = [
    "Computer Engineering",
    "Information Technology",
    "Electronics and Telecommunication",
    "Mechanical Engineering",
    "Civil Engineering",
    "Robotics Engineering"
]

DIVISIONS = ["A", "B", "C", "D", "E", "F", "G"]

DEPARTMENT_ROLES = ["accounts", "laboratory", "hod"]
STAFF_ROLES = ["teacher", "accounts", "laboratory", "hod"]

STATUSES = ["Pending", "Approved", "Rejected"]


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(30), nullable=False)

    department = db.Column(db.String(120))
    enrollment = db.Column(db.String(80), unique=True)
    year = db.Column(db.String(40))
    semester = db.Column(db.Integer)
    division = db.Column(db.String(5))

    active = db.Column(db.Boolean, default=True)
    archived = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Subject(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    code = db.Column(db.String(40), nullable=False)
    department = db.Column(db.String(120), nullable=False)
    semester = db.Column(db.Integer, nullable=False)
    division = db.Column(db.String(5), nullable=False)
    active = db.Column(db.Boolean, default=True)


class TeacherAssignment(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    teacher_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), nullable=False
    )
    subject_id = db.Column(
        db.Integer, db.ForeignKey("subject.id"), nullable=False
    )

    department = db.Column(db.String(120), nullable=False)
    semester = db.Column(db.Integer, nullable=False)
    division = db.Column(db.String(5), nullable=False)

    teacher = db.relationship("User")
    subject = db.relationship("Subject")

    __table_args__ = (
        db.UniqueConstraint(
            "teacher_id", "subject_id", "department",
            "semester", "division",
            name="unique_teacher_assignment"
        ),
    )


class Application(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), nullable=False
    )
    status = db.Column(db.String(30), default="Pending")
    applied_at = db.Column(db.DateTime, default=datetime.utcnow)

    student = db.relationship("User")


class DepartmentApproval(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    application_id = db.Column(
        db.Integer, db.ForeignKey("application.id"), nullable=False
    )

    department_role = db.Column(db.String(30), nullable=False)
    status = db.Column(db.String(30), default="Pending")
    remarks = db.Column(db.String(300))
    updated_at = db.Column(db.DateTime, default=datetime.utcnow)

    application = db.relationship(
        "Application",
        backref=db.backref("department_approvals", lazy=True)
    )

    __table_args__ = (
        db.UniqueConstraint(
            "application_id", "department_role",
            name="unique_department_approval"
        ),
    )


class SubjectClearance(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    application_id = db.Column(
        db.Integer, db.ForeignKey("application.id"), nullable=False
    )
    subject_id = db.Column(
        db.Integer, db.ForeignKey("subject.id"), nullable=False
    )

    assignment_status = db.Column(db.String(30), default="Pending")
    journal_status = db.Column(db.String(30), default="Pending")
    practical_status = db.Column(db.String(30), default="Pending")
    teacher_status = db.Column(db.String(30), default="Pending")

    updated_at = db.Column(db.DateTime, default=datetime.utcnow)

    application = db.relationship(
        "Application",
        backref=db.backref("subject_clearances", lazy=True)
    )
    subject = db.relationship("Subject")

    __table_args__ = (
        db.UniqueConstraint(
            "application_id", "subject_id",
            name="unique_subject_clearance"
        ),
    )



def initialize_database():
    db.create_all()

    inspector = inspect(db.engine)

    if "user" in inspector.get_table_names():
        columns = [
            column["name"]
            for column in inspector.get_columns("user")
        ]

        if "archived" not in columns:
            table_name = db.engine.dialect.identifier_preparer.quote(
                User.__tablename__
            )

            db.session.execute(text(
                f"ALTER TABLE {table_name} "
                "ADD COLUMN archived BOOLEAN NOT NULL DEFAULT FALSE"
            ))
            db.session.commit()

    # Create default admin if it does not exist
    admin_password = os.environ.get("ADMIN_PASSWORD")

    if admin_password:
        admin = User.query.filter_by(
            username="admin",
            role="admin"
        ).first()

        if not admin:
            admin = User(
                name="System Administrator",
                username="admin",
                role="admin",
                active=True,
                archived=False
            )

            admin.set_password(admin_password)
            db.session.add(admin)
            db.session.commit()

    # Reset existing admin password when environment variable is set
    reset_password = os.environ.get("ADMIN_RESET_PASSWORD")

    if reset_password:
        admin = User.query.filter_by(
            username="admin",
            role="admin"
        ).first()

        if admin:
            admin.set_password(reset_password)
            db.session.commit()
            print("Admin password reset successfully.")
        else:
            print("Admin account not found. Set ADMIN_PASSWORD first.")
def current_user():
    user_id = session.get("user_id")

    if not user_id:
        return None

    user = db.session.get(User, user_id)

    if not user or not user.active or user.archived:
        session.clear()
        return None

    return user


def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if not current_user():
            flash("Please login first.", "error")
            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return wrapper


def role_required(*roles):
    def decorator(function):
        @wraps(function)
        def wrapper(*args, **kwargs):
            user = current_user()

            if not user:
                flash("Please login first.", "error")
                return redirect(url_for("login"))

            if user.role not in roles:
                flash("You are not authorized to access this page.", "error")
                return redirect(url_for("dashboard"))

            return function(*args, **kwargs)

        return wrapper

    return decorator



def get_required_subjects(student):
    assignments = TeacherAssignment.query.filter_by(
        department=student.department,
        semester=student.semester,
        division=student.division
    ).all()

    assigned_subject_ids = [a.subject_id for a in assignments]

    if not assigned_subject_ids:
        return []

    return Subject.query.filter(
        Subject.id.in_(assigned_subject_ids),
        Subject.department == student.department,
        Subject.semester == student.semester,
        Subject.division == student.division,
        Subject.active.is_(True)
    ).order_by(Subject.name).all()


def get_department_approval(application, role):
    approval = DepartmentApproval.query.filter_by(
        application_id=application.id,
        department_role=role
    ).first()

    if not approval:
        approval = DepartmentApproval(
            application_id=application.id,
            department_role=role,
            status="Pending"
        )
        db.session.add(approval)

    return approval


def create_application_records(application):
    student = application.student

    for role in ["accounts", "laboratory", "hod"]:
        get_department_approval(application, role)

    subjects = get_required_subjects(student)

    for subject in subjects:
        existing = SubjectClearance.query.filter_by(
            application_id=application.id,
            subject_id=subject.id
        ).first()

        if not existing:
            db.session.add(
                SubjectClearance(
                    application_id=application.id,
                    subject_id=subject.id
                )
            )

    db.session.commit()


def refresh_application_status(application):
    clearances = SubjectClearance.query.filter_by(
        application_id=application.id
    ).all()

    approvals = DepartmentApproval.query.filter_by(
        application_id=application.id
    ).all()

    approval_map = {
        a.department_role: a.status for a in approvals
    }

    subjects_complete = (
        len(clearances) > 0
        and all(
            c.assignment_status == "Approved"
            and c.journal_status == "Approved"
            and c.practical_status == "Approved"
            and c.teacher_status == "Approved"
            for c in clearances
        )
    )

    accounts_complete = approval_map.get("accounts") == "Approved"
    laboratory_complete = approval_map.get("laboratory") == "Approved"
    hod_complete = approval_map.get("hod") == "Approved"

    rejected = (
        any(
            c.assignment_status == "Rejected"
            or c.journal_status == "Rejected"
            or c.practical_status == "Rejected"
            for c in clearances
        )
        or any(a.status == "Rejected" for a in approvals)
    )

    if rejected:
        application.status = "Rejected"

    elif (
        subjects_complete
        and accounts_complete
        and laboratory_complete
        and hod_complete
    ):
        application.status = "Approved"

    else:
        application.status = "Pending"

    db.session.commit()



@app.route("/")
def index():
    if current_user():
        return redirect(url_for("dashboard"))

    return redirect(url_for("login"))
@app.route("/dashboard")
@login_required
def dashboard():

    user = current_user()

    if user.role == "admin":
        return redirect(url_for("admin_dashboard"))

    if user.role == "teacher":
        return redirect(url_for("teacher_dashboard"))

    if user.role in DEPARTMENT_ROLES:
        return redirect(url_for("department_dashboard"))

    latest_application = Application.query.filter_by(
        student_id=user.id
    ).order_by(Application.applied_at.desc()).first()

    subject_clearances = []
    department_approvals = []

    if latest_application:

        create_application_records(latest_application)

        refresh_application_status(latest_application)

        subject_clearances = SubjectClearance.query.filter_by(
            application_id=latest_application.id
        ).all()

        department_approvals = DepartmentApproval.query.filter_by(
            application_id=latest_application.id
        ).all()

    return render_template(
        "dashboard.html",
        user=user,
        latest_application=latest_application,
        subject_clearances=subject_clearances,
        department_approvals=department_approvals
    )

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        enrollment = request.form.get("enrollment", "").strip()
        department = request.form.get("department", "").strip()
        year = request.form.get("year", "").strip()
        division = request.form.get("division", "").strip().upper()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        try:
            semester = int(request.form.get("semester", "0"))
        except ValueError:
            semester = 0

        if not all([
            name, enrollment, department, year,
            division, username, password
        ]):
            flash("Please fill all required fields.", "error")
            return redirect(url_for("register"))

        if department not in DEPARTMENTS:
            flash("Invalid department.", "error")
            return redirect(url_for("register"))

        if semester not in range(1, 7) or division not in DIVISIONS:
            flash("Select a valid semester and division.", "error")
            return redirect(url_for("register"))

        if len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")
            return redirect(url_for("register"))

        if User.query.filter_by(username=username).first():
            flash("Username already exists.", "error")
            return redirect(url_for("register"))

        if User.query.filter_by(enrollment=enrollment).first():
            flash("Enrollment number already exists.", "error")
            return redirect(url_for("register"))

        student = User(
            name=name,
            username=username,
            enrollment=enrollment,
            department=department,
            year=year,
            semester=semester,
            division=division,
            role="student",
            active=True,
            archived=False
        )

        student.set_password(password)

        db.session.add(student)
        db.session.commit()

        flash("Registration successful. Please login.", "success")
        return redirect(url_for("login"))

    return render_template(
        "register.html",
        departments=DEPARTMENTS,
        divisions=DIVISIONS
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user = User.query.filter_by(username=username).first()

        if (
            user
            and user.active
            and not user.archived
            and user.check_password(password)
        ):
            session.clear()
            session["user_id"] = user.id
            session["role"] = user.role

            flash("Login successful.", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid username or password, or account inactive.", "error")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))



@app.route("/admin")
@login_required
@role_required("admin")
def admin_dashboard():

    user = current_user()

    total_students = User.query.filter_by(
        role="student", archived=False
    ).count()

    active_staff = User.query.filter(
        User.role.in_(["teacher", "accounts", "laboratory", "hod"]),
        User.active == True,
        User.archived == False
    ).count()

    total_subjects = Subject.query.filter_by(active=True).count()

    total_applications = Application.query.count()

    approved_applications = Application.query.filter_by(
        status="Approved"
    ).count()

    pending_applications = Application.query.filter_by(
        status="Pending"
    ).count()

    rejected_applications = Application.query.filter_by(
        status="Rejected"
    ).count()

    return render_template(
        "admin.html",
        user=user,
        total_students=total_students,
        active_staff=active_staff,
        total_subjects=total_subjects,
        total_applications=total_applications,
        approved_applications=approved_applications,
        pending_applications=pending_applications,
        rejected_applications=rejected_applications
    )


@app.route("/apply", methods=["GET", "POST"])
@login_required
@role_required("student")
def apply():
    user = current_user()

    if request.method == "POST":
        if request.form.get("confirm") != "yes":
            flash("Please confirm before applying.", "error")
            return redirect(url_for("apply"))

        subjects = get_required_subjects(user)

        if not subjects:
            flash(
                "No subjects are assigned to your class yet. Contact Admin.",
                "error"
            )
            return redirect(url_for("apply"))

        existing = Application.query.filter_by(
            student_id=user.id
        ).filter(
            Application.status != "Approved"
        ).first()

        if existing:
            create_application_records(existing)
            flash("You already have a pending application.", "error")
            return redirect(url_for("status"))

        application = Application(
            student_id=user.id,
            status="Pending"
        )

        db.session.add(application)
        db.session.commit()

        create_application_records(application)

        flash("No-Dues application submitted successfully.", "success")
        return redirect(url_for("status"))

    return render_template("apply.html", user=user)


@app.route("/status")
@login_required
@role_required("student")
def status():
    user = current_user()

    latest_application = Application.query.filter_by(
        student_id=user.id
    ).order_by(Application.applied_at.desc()).first()

    subject_clearances = []
    department_approvals = []

    if latest_application:
        create_application_records(latest_application)

        subject_clearances = SubjectClearance.query.filter_by(
            application_id=latest_application.id
        ).all()

        department_approvals = DepartmentApproval.query.filter_by(
            application_id=latest_application.id
        ).all()

    return render_template(
        "status.html",
        user=user,
        latest_application=latest_application,
        subject_clearances=subject_clearances,
        department_approvals=department_approvals
    )



@app.route("/teacher")
@login_required
@role_required("teacher")
def teacher_dashboard():
    user = current_user()



    print("TEACHER LOGIN ID:", user.id, "| USERNAME:", user.username)

    assignments = TeacherAssignment.query.filter_by(
        teacher_id=user.id
    ).all()

    assignments = [
        a for a in assignments
        if a.subject and a.subject.active
    ]

    subject_ids = [a.subject_id for a in assignments]

    clearances = []

    if subject_ids:
        clearances = SubjectClearance.query.join(
            Application,
            SubjectClearance.application_id == Application.id
        ).filter(
            SubjectClearance.subject_id.in_(subject_ids),
            Application.status != "Approved"
        ).order_by(Application.applied_at.desc()).all()

    return render_template(
        "teacher.html",
        user=user,
        assignments=assignments,
        clearances=clearances
    )
@app.route(
    "/teacher/update-clearance/<int:clearance_id>",
    methods=["POST"]
)
@login_required
@role_required("teacher")
def update_clearance(clearance_id):
    user = current_user()

    clearance = db.session.get(SubjectClearance, clearance_id)

    if not clearance:
        flash("Clearance record not found.", "error")
        return redirect(url_for("teacher_dashboard"))

    subject = clearance.subject
    application = clearance.application

    assignment = TeacherAssignment.query.filter_by(
        teacher_id=user.id,
        subject_id=subject.id,
        department=subject.department,
        semester=subject.semester,
        division=subject.division
    ).first()

    if not assignment or user.department != subject.department:
        flash("You are not assigned to this subject.", "error")
        return redirect(url_for("teacher_dashboard"))

    if application.status == "Approved":
        flash("This application is already completed.", "error")
        return redirect(url_for("teacher_dashboard"))

    assignment_status = request.form.get("assignment_status")
    journal_status = request.form.get("journal_status")
    practical_status = request.form.get("practical_status")

    if any(
        value not in STATUSES
        for value in [
            assignment_status, journal_status, practical_status
        ]
    ):
        flash("Invalid clearance status.", "error")
        return redirect(url_for("teacher_dashboard"))

    clearance.assignment_status = assignment_status
    clearance.journal_status = journal_status
    clearance.practical_status = practical_status

    if all(
        value == "Approved"
        for value in [
            assignment_status, journal_status, practical_status
        ]
    ):
        clearance.teacher_status = "Approved"
    elif "Rejected" in [
        assignment_status, journal_status, practical_status
    ]:
        clearance.teacher_status = "Rejected"
    else:
        clearance.teacher_status = "Pending"

    clearance.updated_at = datetime.utcnow()

    db.session.commit()
    refresh_application_status(application)

    flash("Subject clearance updated successfully.", "success")
    return redirect(url_for("teacher_dashboard"))


@app.route("/department")
@login_required
@role_required("accounts", "laboratory", "hod")
def department_dashboard():
    user = current_user()

    approvals = DepartmentApproval.query.join(
        Application,
        DepartmentApproval.application_id == Application.id
    ).join(
        User,
        Application.student_id == User.id
    ).filter(
        DepartmentApproval.department_role == user.role,
        User.department == user.department,
        Application.status != "Approved"
    ).order_by(Application.applied_at.desc()).all()

    return render_template(
        "department.html",
        user=user,
        approvals=approvals
    )


@app.route(
    "/department/update/<int:approval_id>",
    methods=["POST"]
)
@login_required
@role_required("accounts", "laboratory", "hod")
def update_department_approval(approval_id):
    user = current_user()

    approval = db.session.get(DepartmentApproval, approval_id)

    if not approval:
        flash("Approval record not found.", "error")
        return redirect(url_for("department_dashboard"))

    if approval.department_role != user.role:
        flash("You cannot update this department approval.", "error")
        return redirect(url_for("department_dashboard"))

    application = approval.application
    student = application.student

    if student.department != user.department:
        flash("You cannot update another department's application.", "error")
        return redirect(url_for("department_dashboard"))

    if application.status == "Approved":
        flash("This application is already completed.", "error")
        return redirect(url_for("department_dashboard"))

    new_status = request.form.get("status")
    remarks = request.form.get("remarks", "").strip()

    if new_status not in STATUSES:
        flash("Invalid approval status.", "error")
        return redirect(url_for("department_dashboard"))

    # HOD can approve only after Accounts, Laboratory,
    # and every subject clearance are approved.
    if user.role == "hod" and new_status == "Approved":
        create_application_records(application)

        other_approvals = DepartmentApproval.query.filter_by(
            application_id=application.id
        ).filter(
            DepartmentApproval.department_role.in_(
                ["accounts", "laboratory"]
            )
        ).all()

        clearances = SubjectClearance.query.filter_by(
            application_id=application.id
        ).all()

        subjects_complete = (
            len(clearances) > 0
            and all(
                c.assignment_status == "Approved"
                and c.journal_status == "Approved"
                and c.practical_status == "Approved"
                and c.teacher_status == "Approved"
                for c in clearances
            )
        )

        if (
            len(other_approvals) != 2
            or not all(a.status == "Approved" for a in other_approvals)
            or not subjects_complete
        ):
            flash(
                "HOD approval requires Accounts, Laboratory and all "
                "subject clearances to be approved.",
                "error"
            )
            return redirect(url_for("department_dashboard"))

    approval.status = new_status
    approval.remarks = remarks
    approval.updated_at = datetime.utcnow()

    db.session.commit()
    refresh_application_status(application)

    flash("Department approval updated.", "success")
    return redirect(url_for("department_dashboard"))



@app.route("/admin/students")
@login_required
@role_required("admin")
def admin_students():
    students = User.query.filter_by(
        role="student",
        archived=False
    ).order_by(User.name).all()

    return render_template(
        "admin_students.html",
        students=students
    )
@app.route("/admin/applications")
@login_required
@role_required("admin")
def admin_applications():

    search = request.args.get("search", "").strip()
    department = request.args.get("department", "").strip()
    semester = request.args.get("semester", "").strip()
    status = request.args.get("status", "").strip()

    query = Application.query.join(User)

    if search:
        query = query.filter(
            (User.name.ilike(f"%{search}%")) |
            (User.enrollment.ilike(f"%{search}%"))
        )

    if department:
        query = query.filter(User.department == department)

    if semester:
        try:
            semester_number = int(semester)
            if semester_number not in range(1, 7):
                semester_number = 0
        except (ValueError, TypeError):
            semester_number = 0

        query = query.filter(User.semester == semester_number)

    if status:
        query = query.filter(Application.status == status)

    applications = query.order_by(
        Application.applied_at.desc()
    ).all()

    return render_template(
        "admin_applications.html",
        applications=applications,
        departments=DEPARTMENTS,
        search=search,
        selected_department=department,
        selected_semester=semester,
        selected_status=status
    )
@app.route("/admin/application/delete/<int:application_id>", methods=["POST"])
@login_required
@role_required("admin")
def delete_application(application_id):

    application = db.session.get(Application, application_id)

    if not application:
        flash("Application not found.", "error")
        return redirect(url_for("admin_applications"))

    # Delete related subject clearances
    SubjectClearance.query.filter_by(
        application_id=application.id
    ).delete(synchronize_session=False)

    # Delete related department approvals
    DepartmentApproval.query.filter_by(
        application_id=application.id
    ).delete(synchronize_session=False)

    # Delete application
    db.session.delete(application)
    db.session.commit()

    flash("Application deleted successfully.", "success")

    return redirect(url_for("admin_applications"))
    
@app.route("/admin/teachers")
@login_required
@role_required("admin")
def admin_teachers():
    staff = User.query.filter(
        User.role.in_(STAFF_ROLES),
        User.archived.is_(False)
    ).order_by(User.name).all()

    return render_template(
    "admin_teachers.html",
    staff=staff,
    departments=DEPARTMENTS

    )

@app.route("/admin/staff/delete/<int:user_id>", methods=["POST"])
@login_required
@role_required("admin")
def delete_staff(user_id):

    member = User.query.filter(
        User.id == user_id,
        User.role.notin_(["student", "admin"])
    ).first_or_404()

    assignment = TeacherAssignment.query.filter_by(
        teacher_id=member.id
    ).first()

    if assignment:
        member.active = False
        db.session.commit()
        flash("Staff has been deactivated because teacher assignments exist.", "warning")
    else:
        db.session.delete(member)
        db.session.commit()
        flash("Staff deleted successfully.", "success")

    return redirect(url_for("admin_teachers"))


@app.route("/admin/staff/bulk-delete", methods=["POST"])
@login_required
@role_required("admin")
def bulk_delete_staff():

    selected_ids = request.form.getlist("staff_ids")

    if not selected_ids:
        flash("Please select staff members.", "warning")
        return redirect(url_for("admin_teachers"))

    deleted = 0
    deactivated = 0

    for staff_id in selected_ids:

        try:
            staff_id = int(staff_id)
        except ValueError:
            continue

        member = User.query.filter(
            User.id == staff_id,
            User.role.notin_(["student", "admin"])
        ).first()

        if not member:
            continue

        assignment = TeacherAssignment.query.filter_by(
            teacher_id=member.id
        ).first()

        if assignment:
            member.active = False
            deactivated += 1
        else:
            db.session.delete(member)
            deleted += 1

    db.session.commit()

    flash(
        f"{deleted} staff deleted and {deactivated} staff deactivated.",
        "success"
    )

    return redirect(url_for("admin_teachers"))

@app.route("/admin/users/add", methods=["GET", "POST"])
@login_required
@role_required("admin")
def add_user():

    if request.method == "GET":
        return redirect(url_for("admin_teachers"))

    name = request.form.get("name", "").strip()
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    role = request.form.get("role", "").strip()
    department = request.form.get("department", "").strip()

    if not all([name, username, password, role, department]):
        flash("Please fill all staff details.", "error")
        return redirect(url_for("admin_teachers"))

    if role not in STAFF_ROLES:
        flash("Invalid staff role.", "error")
        return redirect(url_for("admin_teachers"))

    if department not in DEPARTMENTS or len(password) < 8:
        flash(
            "Select a valid department and use an 8-character password.",
            "error"
        )
        return redirect(url_for("admin_teachers"))

    if User.query.filter_by(username=username).first():
        flash("Username already exists.", "error")
        return redirect(url_for("admin_teachers"))

    member = User(
        name=name,
        username=username,
        role=role,
        department=department,
        active=True,
        archived=False
    )

    member.set_password(password)
    db.session.add(member)
    db.session.commit()

    flash("Staff account created successfully.", "success")
    return redirect(url_for("admin_teachers"))

@app.route(
    "/admin/user/edit/<int:user_id>",
    methods=["GET", "POST"]
)
@login_required
@role_required("admin")
def edit_user(user_id):
    member = db.session.get(User, user_id)

    if not member or member.role == "admin" or member.archived:
        flash("User not found or cannot be edited.", "error")
        return redirect(url_for("admin_students"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        username = request.form.get("username", "").strip()
        department = request.form.get("department", "").strip()
        role = request.form.get("role", "").strip()
        enrollment = request.form.get("enrollment", "").strip()
        year = request.form.get("year", "").strip()
        division = request.form.get("division", "").strip().upper()
        password = request.form.get("password", "")

        semester_value = request.form.get("semester", "").strip()

        if not name or not username:
            flash("Name and username are required.", "error")
            return redirect(url_for("edit_user", user_id=user_id))

        duplicate_username = User.query.filter(
            User.username == username,
            User.id != member.id
        ).first()

        if duplicate_username:
            flash("Username already exists.", "error")
            return redirect(url_for("edit_user", user_id=user_id))

        if role not in ["student"] + STAFF_ROLES:
            flash("Invalid role selected.", "error")
            return redirect(url_for("edit_user", user_id=user_id))

        if department not in DEPARTMENTS:
            flash("Select a valid department.", "error")
            return redirect(url_for("edit_user", user_id=user_id))

        member.name = name
        member.username = username
        member.department = department
        member.role = role

        if role == "student":
            if not enrollment or division not in DIVISIONS:
                flash("Enter valid student details.", "error")
                return redirect(url_for("edit_user", user_id=user_id))

            try:
                semester = int(semester_value)
            except ValueError:
                semester = 0

            if semester not in range(1, 7):
                flash("Select a valid semester.", "error")
                return redirect(url_for("edit_user", user_id=user_id))

            duplicate_enrollment = User.query.filter(
                User.enrollment == enrollment,
                User.id != member.id
            ).first()

            if duplicate_enrollment:
                flash("Enrollment number already exists.", "error")
                return redirect(url_for("edit_user", user_id=user_id))

            member.enrollment = enrollment
            member.year = year
            member.semester = semester
            member.division = division

        else:
            member.enrollment = None
            member.year = None
            member.semester = None
            member.division = None

        if password:
            if len(password) < 8:
                flash("New password must contain at least 8 characters.", "error")
                return redirect(url_for("edit_user", user_id=user_id))

            member.set_password(password)

        db.session.commit()

        flash("User details updated successfully.", "success")

        if member.role == "student":
            return redirect(url_for("admin_students"))

        return redirect(url_for("admin_teachers"))

    return render_template(
        "edit_user.html",
        member=member,
        departments=DEPARTMENTS,
        divisions=DIVISIONS
    )



@app.route(
    "/admin/user/toggle/<int:user_id>",
    methods=["POST"]
)
@login_required
@role_required("admin")
def toggle_user(user_id):
    member = db.session.get(User, user_id)

    if not member or member.role == "admin" or member.archived:
        flash("User cannot be changed.", "error")
        return redirect(url_for("admin_students"))

    member.active = not member.active
    db.session.commit()

    flash("User account status updated.", "success")

    if member.role == "student":
        return redirect(url_for("admin_students"))

    return redirect(url_for("admin_teachers"))



@app.route(
    "/admin/student/archive/<int:user_id>",
    methods=["POST"]
)
@login_required
@role_required("admin")
def archive_student(user_id):
    student = db.session.get(User, user_id)

    if not student or student.role != "student":
        flash("Student record not found.", "error")
        return redirect(url_for("admin_students"))

    student.archived = True
    student.active = False

    db.session.commit()

    flash("Student archived successfully.", "success")
    return redirect(url_for("admin_students"))

@app.route("/admin/students/delete/<int:user_id>", methods=["POST"])
@login_required
@role_required("admin")
def delete_student(user_id):
    student = User.query.filter_by(
        id=user_id,
        role="student"
    ).first_or_404()

    if Application.query.filter_by(student_id=student.id).first():
        flash("This student has application history. Archive instead of deleting.", "warning")
        return redirect(url_for("admin_students"))

    db.session.delete(student)
    db.session.commit()

    flash("Student deleted successfully.", "success")
    return redirect(url_for("admin_students"))

@app.route("/admin/students/bulk-delete", methods=["POST"])
@login_required
@role_required("admin")
def bulk_delete_students():
    selected_ids = request.form.getlist("student_ids")

    if not selected_ids:
        flash("Please select at least one student.", "warning")
        return redirect(url_for("admin_students"))

    deleted = 0
    archived = 0

    for student_id in selected_ids:
        try:
            student_id = int(student_id)
        except (ValueError, TypeError):
            continue

        student = User.query.filter_by(
            id=student_id,
            role="student"
        ).first()

        if not student:
            continue

        has_history = Application.query.filter_by(
            student_id=student.id
        ).first()

        if has_history:
            student.archived = True
            student.active = False
            archived += 1
        else:
            db.session.delete(student)
            deleted += 1

    db.session.commit()

    flash(
        f"{deleted} students deleted and {archived} students archived.",
        "success"
    )

    return redirect(url_for("admin_students"))

@app.route("/admin/archived")
@login_required
@role_required("admin")
def archived_students():
    students = User.query.filter_by(
        role="student",
        archived=True
    ).order_by(User.name).all()

    return render_template(
        "archived_students.html",
        students=students
    )


@app.route(
    "/admin/student/restore/<int:student_id>",
    methods=["POST"]
)
@login_required
@role_required("admin")
def restore_student(student_id):
    student = db.session.get(User, student_id)

    if not student or student.role != "student":
        flash("Student record not found.", "error")
        return redirect(url_for("archived_students"))

    student.archived = False
    student.active = True

    db.session.commit()

    flash("Student restored successfully.", "success")
    return redirect(url_for("archived_students"))

@app.route(
    "/admin/student/permanent-delete/<int:student_id>",
    methods=["POST"]
)
@login_required
@role_required("admin")
def permanent_delete_student(student_id):

    student = db.session.get(User, student_id)

    if not student or student.role != "student" or not student.archived:
        flash("Archived student not found.", "error")
        return redirect(url_for("archived_students"))

    applications = Application.query.filter_by(
        student_id=student.id
    ).all()

    for application in applications:

        SubjectClearance.query.filter_by(
            application_id=application.id
        ).delete(synchronize_session=False)

        DepartmentApproval.query.filter_by(
            application_id=application.id
        ).delete(synchronize_session=False)

        db.session.delete(application)

    db.session.delete(student)
    db.session.commit()

    flash("Archived student permanently deleted.", "success")
    return redirect(url_for("archived_students"))



@app.route("/admin/subjects", methods=["GET", "POST"])
@login_required
@role_required("admin")
def admin_subjects():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        code = request.form.get("code", "").strip()
        department = request.form.get("department", "").strip()
        division = request.form.get("division", "").strip().upper()

        try:
            semester = int(request.form.get("semester", "0"))
        except ValueError:
            semester = 0

        if (
            not name
            or not code
            or department not in DEPARTMENTS
            or semester not in range(1, 7)
            or division not in DIVISIONS
        ):
            flash("Please enter valid subject details.", "error")
            return redirect(url_for("admin_subjects"))

        existing = Subject.query.filter_by(
            code=code,
            department=department,
            semester=semester,
            division=division
        ).first()

        if existing:
            flash("This subject already exists for the selected class.", "error")
            return redirect(url_for("admin_subjects"))

        subject = Subject(
            name=name,
            code=code,
            department=department,
            semester=semester,
            division=division,
            active=True
        )

        db.session.add(subject)
        db.session.commit()

        flash("Subject added successfully.", "success")
        return redirect(url_for("admin_subjects"))

    subjects = Subject.query.order_by(
        Subject.department,
        Subject.semester,
        Subject.division,
        Subject.name
    ).all()

    return render_template(
        "admin_subjects.html",
        subjects=subjects,
        departments=DEPARTMENTS,
        divisions=DIVISIONS
    )

@app.route("/admin/subject/delete/<int:subject_id>", methods=["POST"])
@login_required
@role_required("admin")
def delete_subject(subject_id):

    subject = db.session.get(Subject, subject_id)

    if not subject:
        flash("Subject not found.", "error")
        return redirect(url_for("admin_subjects"))

    # Check whether this subject has application history
    clearance_exists = SubjectClearance.query.filter_by(
        subject_id=subject.id
    ).first()

    if clearance_exists:
        # Preserve old application records
        subject.active = False

        # Remove current teacher assignments
        TeacherAssignment.query.filter_by(
            subject_id=subject.id
        ).delete(synchronize_session=False)

        db.session.commit()

        flash(
            "Subject deactivated because clearance history exists.",
            "success"
        )
    else:
        # No history, so permanently delete
        TeacherAssignment.query.filter_by(
            subject_id=subject.id
        ).delete(synchronize_session=False)

        db.session.delete(subject)
        db.session.commit()

        flash("Subject deleted successfully.", "success")

    return redirect(url_for("admin_subjects"))

@app.route("/admin/assign-teacher", methods=["GET", "POST"])
@login_required
@role_required("admin")
def admin_assign_teacher():
    if request.method == "POST":
        try:
            teacher_id = int(request.form.get("teacher_id", "0"))
            subject_id = int(request.form.get("subject_id", "0"))
        except ValueError:
            flash("Invalid teacher or subject.", "error")
            return redirect(url_for("admin_assign_teacher"))

        teacher = db.session.get(User, teacher_id)
        subject = db.session.get(Subject, subject_id)

        if (
            not teacher
            or teacher.role != "teacher"
            or not teacher.active
            or teacher.archived
        ):
            flash("Select an active teacher.", "error")
            return redirect(url_for("admin_assign_teacher"))

        if not subject or not subject.active:
            flash("Select an active subject.", "error")
            return redirect(url_for("admin_assign_teacher"))

        if teacher.department != subject.department:
            flash(
                "Teacher and subject must belong to the same department.",
                "error"
            )
            return redirect(url_for("admin_assign_teacher"))

        existing = TeacherAssignment.query.filter_by(
            teacher_id=teacher.id,
            subject_id=subject.id,
            department=subject.department,
            semester=subject.semester,
            division=subject.division
        ).first()

        if existing:
            flash("This teacher is already assigned to this subject.", "error")
            return redirect(url_for("admin_assign_teacher"))

        assignment = TeacherAssignment(
            teacher_id=teacher.id,
            subject_id=subject.id,
            department=subject.department,
            semester=subject.semester,
            division=subject.division
        )

        db.session.add(assignment)
        db.session.commit()

        flash("Teacher assigned successfully.", "success")
        return redirect(url_for("admin_assign_teacher"))

    teachers = User.query.filter_by(
        role="teacher",
        active=True,
        archived=False
    ).order_by(User.name).all()

    subjects = Subject.query.filter_by(
        active=True
    ).order_by(
        Subject.department,
        Subject.semester,
        Subject.division,
        Subject.name
    ).all()

    assignments = TeacherAssignment.query.order_by(
        TeacherAssignment.department,
        TeacherAssignment.semester,
        TeacherAssignment.division
    ).all()

    return render_template(
        "admin_assign_teacher.html",
        teachers=teachers,
        subjects=subjects,
        assignments=assignments
    )

@app.route(
    "/admin/assignment/delete/<int:assignment_id>",
    methods=["POST"]
)
@login_required
@role_required("admin")
def delete_teacher_assignment(assignment_id):

    assignment = db.session.get(TeacherAssignment, assignment_id)

    if not assignment:
        flash("Teacher assignment not found.", "error")
        return redirect(url_for("admin_assign_teacher"))

    db.session.delete(assignment)
    db.session.commit()

    flash("Teacher assignment removed successfully.", "success")
    return redirect(url_for("admin_assign_teacher"))

@app.errorhandler(404)
def page_not_found(error):
    return render_template("error.html"), 404



with app.app_context():
    initialize_database()

@app.route("/student/profile", methods=["GET", "POST"])
@login_required
@role_required("student")
def student_profile():
    student = current_user()

    if request.method == "POST":
        new_name = request.form.get("name", "").strip()
        new_username = request.form.get("username", "").strip()
        new_password = request.form.get("password", "").strip()

        if not new_name or not new_username:
            flash("Name and username are required.", "danger")
            return redirect(url_for("student_profile"))

        existing = User.query.filter(
            User.username == new_username,
            User.id != student.id
        ).first()

        if existing:
            flash("Username already exists. Please choose another.", "danger")
            return redirect(url_for("student_profile"))

        if new_password and len(new_password) < 8:
            flash("Password must contain at least 8 characters.", "danger")
            return redirect(url_for("student_profile"))

        student.name = new_name
        student.username = new_username

        if new_password:
            student.set_password(new_password)

        db.session.commit()

        flash("Profile updated successfully.", "success")
        return redirect(url_for("student_profile"))

    return render_template("student_profile.html", student=student)
@app.route("/admin/profile", methods=["GET", "POST"])
@login_required
@role_required("admin")
def admin_profile():
    admin = current_user()

    if request.method == "POST":
        new_name = request.form.get("name", "").strip()
        new_username = request.form.get("username", "").strip()
        new_password = request.form.get("password", "").strip()

        if not new_name or not new_username:
            flash("Name and username are required.", "danger")
            return redirect(url_for("admin_profile"))

        existing = User.query.filter(
            User.username == new_username,
            User.id != admin.id
        ).first()

        if existing:
            flash("Username already exists.", "danger")
            return redirect(url_for("admin_profile"))

        if new_password and len(new_password) < 8:
            flash("Password must contain at least 8 characters.", "danger")
            return redirect(url_for("admin_profile"))

        admin.name = new_name
        admin.username = new_username

        if new_password:
            admin.set_password(new_password)

        db.session.commit()
        flash("Admin profile updated successfully.", "success")
        return redirect(url_for("admin_profile"))

    return render_template("admin_profile.html", admin=admin)
if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=False
    )