from sqlalchemy.orm import Session
from collections.abc import Generator
from app.database.engine import db

def get_db() -> Generator[Session, None, None]:
    db_session = db.get_session()
    try:
        yield db_session
    finally:
        db.close_session(db_session)