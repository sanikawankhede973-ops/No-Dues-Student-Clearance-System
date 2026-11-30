from flask import Flask, render_template, request, redirect

app = Flask(__name__)

users = {
    "student": {"password": "123", "role": "student"},
    "admin": {"password": "123", "role": "admin"},
    "library": {"password": "123", "role": "library"},
    "accounts": {"password": "123", "role": "accounts"},
    "lab": {"password": "123", "role": "lab"},
    "hod": {"password": "123", "role": "hod"}
}

applications = []


@app.route("/")
def home():
    return render_template("login.html")


@app.route("/login", methods=["POST"])
def login():

    username = request.form["username"]
    password = request.form["password"]
    role = request.form["role"]

    if username in users:
        if (users[username]["password"] == password
                and users[username]["role"] == role):

            if role == "admin":
                return redirect("/admin")

            elif role == "student":
                return render_template(
                    "dashboard.html",
                    username=username,
                    role=role
                )

            else:
                return render_template(
                    "department.html",
                    username=username,
                    role=role,
                    applications=applications,
                    pending=sum(1 for a in applications
                                if a["status"] == "Pending"),
                    approved=sum(1 for a in applications
                                 if a["status"] == "Approved")
                )

    return "<h2>Invalid Username or Password!</h2><a href='/'>Try Again</a>"


@app.route("/apply", methods=["GET", "POST"])
def apply():

    if request.method == "GET":
        return render_template("apply.html")

    application = {
        "name": request.form["student_name"],
        "enrollment": request.form["enrollment"],
        "department": request.form["department"],
        "year": request.form["year"],
        "reason": request.form["reason"],
        "status": "Pending"
    }

    applications.append(application)

    return """
    <h1>Application Submitted Successfully!</h1>
    <h2>ZEAL POLYTECHNIC, PUNE</h2>
    <p>Your Application Status: Pending</p>
    <a href="/">Back to Login</a>
    """


@app.route("/status")
def status():
    return render_template(
        "status.html",
        applications=applications
    )


@app.route("/admin")
def admin_dashboard():

    pending = sum(1 for a in applications
                  if a["status"] == "Pending")

    approved = sum(1 for a in applications
                   if a["status"] == "Approved")

    return render_template(
        "admin.html",
        applications=applications,
        pending=pending,
        approved=approved
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)