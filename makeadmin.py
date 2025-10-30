# make_admin.py
import sys
from app import create_app
from app.extensions import db
from app.models import User, Role

def make_admin(email: str) -> int:
    app = create_app()
    with app.app_context():
        u = User.query.filter_by(email=email.lower()).first()
        if not u:
            print(f"[!] Пользователь не найден: {email}")
            return 1

        r = Role.query.filter_by(name="admin").first()
        if not r:
            r = Role(name="admin")
            db.session.add(r)
            db.session.commit()

        if r not in u.roles:
            u.roles.append(r)
            db.session.commit()
            print(f"[✓] Роль admin выдана: {email}")
        else:
            print(f"[i] {email} уже имеет роль admin")
        return 0

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Использование: python makeadmin.py user@example.com")
        sys.exit(1)
    sys.exit(make_admin(sys.argv[1]))
