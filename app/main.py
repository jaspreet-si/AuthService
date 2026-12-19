#main.py

from fastapi import FastAPI, Depends
from contextlib import asynccontextmanager
from sqlalchemy.orm import Session
from sqlalchemy import text


from app.database.engine import db
from app.database.session import get_db
from app.api import v1 as api_v1


app = FastAPI(
    title = "AuthPractice API",
    description = "This is a simple API for authentication practice.",
    version = "1.0.0",
)



@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Starting up...")

    with db.engine.connect() as connection:
        connection.execute(text("SELECT 1"))

    print("Database connection established.")

    yield

    print("Shutting down...")

    db.close_session()

    print("Database connection closed.")
    
@app.get("/health")
async def health_check():
    return {"status": "ok"}



@app.get("/db-check")
def database_check(db: Session = Depends(get_db)):

    result = db.execute(text("SELECT 1"))

    return {
        "message": "Database connected successfully",
        "result": result.scalar()
    }


app.include_router(
    api_v1.api_router,
    prefix="/api/v1"
)