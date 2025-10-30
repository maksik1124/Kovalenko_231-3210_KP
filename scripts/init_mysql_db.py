
import os, sys

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

CURDIR = os.path.abspath(os.path.dirname(__file__))
ROOT = os.path.abspath(os.path.join(CURDIR, os.pardir))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

try:
    from app import create_app
    from app.extensions import db
    app = create_app()
except Exception:
    from app import app
    from app.extensions import db

with app.app_context():
    db.create_all()
    print("MySQL schema created via db.create_all()")
