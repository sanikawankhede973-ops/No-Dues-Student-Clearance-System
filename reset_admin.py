from app import app, db, User
from werkzeug.security import generate_password_hash

with app.app_context():
    admin = User.query.filter_by(username="admin").first()

    if admin:
        admin.password_hash = generate_password_hash("Admin@12345")
        admin.role = "admin"
        admin.active = True
    else:
        admin = User(
            name="System Admin",
            username="admin",
            password_hash=generate_password_hash("Admin@12345"),
            role="admin",
            department="Administration",
            active=True
        )
        db.session.add(admin)

    db.session.commit()
    print("Admin account ready successfully!")