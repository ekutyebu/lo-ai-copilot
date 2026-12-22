"""Seed fictional users (admin, editor, reviewer, reader) and sample templates."""
from app.db import SessionLocal
from app.models import Template, User
from app.security import hash_password

SEED_USERS = [
    ("admin@copilot.local", "AdminPass123!", "admin"),
    ("editor@copilot.local", "EditorPass123!", "editor"),
    ("reviewer@copilot.local", "ReviewerPass123!", "reviewer"),
    ("reader@copilot.local", "ReaderPass123!", "reader"),
]


def run_seed() -> None:
    db = SessionLocal()
    try:
        for email, password, role in SEED_USERS:
            existing = db.query(User).filter(User.email == email).first()
            if not existing:
                db.add(User(email=email, password_hash=hash_password(password), role=role))
        # Seed template metadata if sample files exist
        samples = [
            ("sample_letter", "Standard fictional business letter template", "samples/letter_template.odt", "odt"),
            ("sample_report", "Standard fictional project report", "samples/sample.odt", "odt"),
        ]
        for name, desc, path, doc_type in samples:
            if not db.query(Template).filter(Template.name == name).first():
                db.add(Template(name=name, description=desc, file_path=path, doc_type=doc_type))
        db.commit()
        print("Seed completed successfully.")
    finally:
        db.close()


if __name__ == "__main__":
    run_seed()
