<<<<<<< HEAD
# FastAPI Build Steps

Follow these steps in order. Commands are run from the project root unless shown otherwise. Create only the parts required by the interview task.

## 1. Create the project

```bash
mkdir fastapi-app
cd fastapi-app
uv init --bare
```

Add the packages used in this example:

```bash
uv add fastapi "uvicorn[standard]" sqlalchemy "psycopg[binary]" alembic \
  pydantic-settings pyjwt "pwdlib[argon2]" email-validator
uv add --dev pytest httpx
```

## 2. Create the folders

```bash
mkdir -p app/core app/database app/models app/schemas app/services \
  app/api/v1/routes tests
touch app/__init__.py app/core/__init__.py app/database/__init__.py \
  app/models/__init__.py app/schemas/__init__.py app/services/__init__.py \
  app/api/__init__.py app/api/v1/__init__.py app/api/v1/routes/__init__.py
```

## 3. Add environment files

Create `.env` in the project root:

```dotenv
DATABASE_HOST=localhost
DATABASE_PORT=5432
DATABASE_NAME=fastapi_app
DATABASE_USER=fastapi_app
DATABASE_PASSWORD=replace-with-local-password
JWT_SECRET_KEY=replace-with-a-long-random-secret
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_DAYS=7
```

Create `.env.example` with the same keys and safe placeholder values. Do not copy real credentials into it.

Create `.gitignore`:

```gitignore
.env
.venv/
__pycache__/
*.py[cod]
.pytest_cache/
.coverage
htmlcov/
.ruff_cache/
```

Keep `pyproject.toml` and `uv.lock` in Git. Never commit `.env`.

## 4. Create the PostgreSQL database

Start PostgreSQL, then create a local role and database using `psql` as a PostgreSQL administrator:

```sql
CREATE ROLE fastapi_app LOGIN PASSWORD 'replace-with-local-password';
CREATE DATABASE fastapi_app OWNER fastapi_app;
```

Set the matching values in `.env`. The password here must match `DATABASE_PASSWORD`.

## 5. Create `app/core/config.py`

```python
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    DATABASE_HOST: str
    DATABASE_PORT: int
    DATABASE_NAME: str
    DATABASE_USER: str
    DATABASE_PASSWORD: str

    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    @property
    def DATABASE_URL(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.DATABASE_USER,
            password=self.DATABASE_PASSWORD,
            host=self.DATABASE_HOST,
            port=self.DATABASE_PORT,
            database=self.DATABASE_NAME,
        )

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )


settings = Settings()
```

The `URL.create()` call safely handles special characters in the password. Run the application and Alembic commands from the project root so `.env` is found.

## 6. Create `app/main.py`

```python
from fastapi import FastAPI

app = FastAPI(title="FastAPI App", version="1.0.0")


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}
```

Start the app:

```bash
uv run uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/health` and `http://127.0.0.1:8000/docs`.

## 7. Create the SQLAlchemy base

Create `app/database/base.py`:

```python
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
```

All ORM models and Alembic must use this same `Base`.

## 8. Create the engine and session factory

Create `app/database/engine.py`:

```python
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings

engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
    pool_timeout=30,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
)
```

Create one engine per application process, not per request. The engine owns the connection pool; each worker process gets its own engine and pool.

## 9. Create the request-scoped database session

Create `app/database/session.py`:

```python
from collections.abc import Generator

from sqlalchemy.orm import Session

from app.database.engine import SessionLocal


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
```

FastAPI creates one session for the request through this dependency. Services commit successful write operations. On an exception, the dependency rolls back and always closes the session; closing returns the connection to the pool.

Database flow:

```text
Engine -> Connection Pool -> SessionLocal factory -> get_db()
       -> request Session -> route/service -> commit or rollback -> close
```

## 10. Check the database connection

Temporarily add this to `app/main.py`:

```python
from sqlalchemy import text
from sqlalchemy.orm import Session
from fastapi import Depends

from app.database.session import get_db


@app.get("/db-check")
def database_check(db: Session = Depends(get_db)) -> dict[str, int]:
    value = db.execute(text("SELECT 1")).scalar_one()
    return {"result": value}
```

Run the app and request `http://127.0.0.1:8000/db-check`. Expected response:

```json
{"result": 1}
```

If it fails, check that PostgreSQL is running, the database and role exist, `.env` values match, and the URL uses `postgresql+psycopg`. Remove this route if it is only a temporary check.

## 11. Create model mixins

Create `app/models/base.py`:

```python
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column


class UUIDModel:
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )


class TimestampModel:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
```

These are SQLAlchemy mixins, not SQLModel classes. Keep all models on the same SQLAlchemy `Base`.

## 12. Create `app/models/user.py`

```python
from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.base import TimestampModel, UUIDModel


class User(UUIDModel, TimestampModel, Base):
    __tablename__ = "users"

    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False
    )
    username: Mapped[str] = mapped_column(
        String(100), unique=True, index=True, nullable=False
    )
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    is_admin: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
```

The primary key is a UUID. Keep it a UUID in path parameters and database comparisons; do not convert it to an integer.

## 13. Create `app/models/revoked_token.py`

Add this model if logout or refresh-token rotation must invalidate tokens before expiry:

```python
from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.base import TimestampModel, UUIDModel


class RevokedToken(UUIDModel, TimestampModel, Base):
    __tablename__ = "revoked_tokens"

    jti: Mapped[str] = mapped_column(
        String(36), unique=True, index=True, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
```

## 14. Register models for Alembic

Create `app/models/__init__.py`:

```python
from app.models.revoked_token import RevokedToken
from app.models.user import User

__all__ = ["User", "RevokedToken"]
```

Import every model here so importing `app.models` registers its tables on `Base.metadata`.

## 15. Initialize Alembic

Run once from the project root:

```bash
uv run alembic init alembic
```

This creates `alembic.ini`, `alembic/env.py`, and `alembic/versions/`.

## 16. Configure `alembic/env.py`

Replace the generated `alembic/env.py` with:

```python
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app.core.config import settings
from app.database.base import Base
import app.models  # noqa: F401 - registers models on Base.metadata

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=settings.DATABASE_URL.render_as_string(hide_password=False),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(
        settings.DATABASE_URL,
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
        )
        with context.begin_transaction():
            context.run_migrations()
    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
```

Do not use the generated placeholder `driver://...` URL. This configuration uses the same settings as the application.

## 17. Create and apply the first migration

Keep the `script_location` in `alembic.ini` set to `%(here)s/alembic`. The `sqlalchemy.url` value is not used by the `env.py` above.

Generate and inspect the migration:

```bash
uv run alembic revision --autogenerate -m "create user tables"
```

Open the new file in `alembic/versions/`. Check the generated table names, UUID types, constraints, and indexes before applying:

```bash
uv run alembic upgrade head
uv run alembic current
```

Use Alembic for application schema changes. `Base.metadata.create_all(engine)` is acceptable for a disposable test database, but it does not version or alter existing production tables.

## 18. Create user schemas

Create `app/schemas/user.py`:

```python
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserCreate(BaseModel):
    full_name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=255)


class UserUpdate(BaseModel):
    full_name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    username: str = Field(min_length=1, max_length=100)


class UserPatch(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    email: EmailStr | None = None
    username: str | None = Field(default=None, min_length=1, max_length=100)


class UserResponse(BaseModel):
    id: UUID
    full_name: str
    email: EmailStr
    username: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
```

`from_attributes=True` lets Pydantic build a response from an ORM object. Never add `hashed_password` to `UserResponse`.

For PATCH, use:

```python
changes = payload.model_dump(exclude_unset=True)
```

This includes only fields sent by the client. If explicit `null` values are forbidden, reject `None` values in `changes`. For PUT, require the complete set of editable fields.

## 19. Create auth schemas

Create `app/schemas/auth.py`:

```python
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=255)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str
```

Signup can use `UserCreate` from the preceding step; never return the submitted password.

## 20. Create `app/core/security.py`

```python
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt
from pwdlib import PasswordHash

from app.core.config import settings

password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


def create_token(user_id: UUID, token_type: str, lifetime: timedelta) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(user_id),
        "jti": str(uuid4()),
        "type": token_type,
        "iat": now,
        "exp": now + lifetime,
    }
    return jwt.encode(
        claims,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


def create_access_token(user_id: UUID) -> str:
    return create_token(
        user_id,
        "access",
        timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )


def create_refresh_token(user_id: UUID) -> str:
    return create_token(
        user_id,
        "refresh",
        timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )


def decode_token(token: str) -> dict:
    return jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        options={"require": ["sub", "jti", "type", "iat", "exp"]},
    )
```

`sub` identifies the user, `jti` identifies one token, `iat` is issued-at time, `exp` is expiry, and `type` separates access from refresh tokens. Protected APIs accept access tokens; the refresh endpoint accepts refresh tokens.

## 21. Create `app/core/dependencies.py`

```python
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.database.session import get_db
from app.models.user import User

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing access token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized

    try:
        claims = decode_token(credentials.credentials)
        if claims["type"] != "access":
            raise unauthorized
        user_id = UUID(claims["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise unauthorized from None

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise unauthorized
    return user


def get_current_admin_user(
    user: User = Depends(get_current_user),
) -> User:
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required",
        )
    return user
```

If using a revoked-token table, check the token's `jti` before returning the user. Keep IDs as UUIDs from token parsing through the database query.

## 22. Create user service functions

Create `app/services/user_service.py`:

```python
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.user import User
from app.schemas.user import UserCreate, UserPatch, UserUpdate


def create_user(db: Session, payload: UserCreate) -> User:
    user = User(
        full_name=payload.full_name,
        email=payload.email,
        username=payload.username,
        hashed_password=hash_password(payload.password),
    )
    try:
        db.add(user)
        db.commit()
        db.refresh(user)
        return user
    except IntegrityError:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


def get_user(db: Session, user_id):
    return db.scalar(select(User).where(User.id == user_id))


def update_user(db: Session, user: User, payload: UserUpdate) -> User:
    user.full_name = payload.full_name
    user.email = payload.email
    user.username = payload.username
    try:
        db.commit()
        db.refresh(user)
        return user
    except Exception:
        db.rollback()
        raise


def patch_user(db: Session, user: User, payload: UserPatch) -> User:
    changes = payload.model_dump(exclude_unset=True)
    if not changes or any(value is None for value in changes.values()):
        raise ValueError("Provide at least one non-null field")
    for field, value in changes.items():
        setattr(user, field, value)
    try:
        db.commit()
        db.refresh(user)
        return user
    except Exception:
        db.rollback()
        raise
```

Translate known database constraint conflicts into a domain error or HTTP 409 in the router. Do not report every `IntegrityError` as an email conflict.

## 23. Create the auth router

Create `app/api/v1/routes/auth.py`. Keep the router itself unprefixed; the parent router will add `/auth`.

```python
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    verify_password,
)
from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, TokenResponse
from app.schemas.user import UserCreate, UserResponse
from app.services.user_service import create_user

router = APIRouter()


@router.post(
    "/signup",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def signup(payload: UserCreate, db: Session = Depends(get_db)):
    try:
        return create_user(db, payload)
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email is already registered",
        ) from exc


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == payload.username))
    if (
        user is None
        or not verify_password(payload.password, user.hashed_password)
        or not user.is_active
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
```

Replace the simple signup exception placeholder with explicit handling for the database's actual unique constraints. Return the same generic 401 for an unknown username and a wrong password.

## 24. Implement refresh and logout

In `app/api/v1/routes/auth.py`, add handlers that:

```text
POST /refresh:
  decode submitted token
  require type=refresh and a non-expired signature
  parse sub as UUID
  check jti is not revoked
  fetch active user
  revoke old refresh jti and create new token pair in one transaction

POST /logout:
  require a valid access token
  decode supplied refresh token and require type=refresh
  verify both tokens belong to the authenticated user
  save both jti values and expiry times in revoked_tokens
  commit and return the documented success response
```

If revocation or rotation is not required by the task, do not add a denylist model just for complexity. Return 401 for invalid credentials/tokens, 403 for authenticated callers without permission, 404 for absent records, 409 for uniqueness conflicts, and 422 for invalid request values.

## 25. Create the user router

Create `app/api/v1/routes/user.py`. Do not put `/users` in this router's prefix if its parent adds it.

```python
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_admin_user, get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.user import UserPatch, UserResponse, UserUpdate
from app.services.user_service import get_user, patch_user, update_user

router = APIRouter()


@router.get("/me", response_model=UserResponse)
def read_my_profile(user: User = Depends(get_current_user)):
    return user


@router.get("/{user_id}", response_model=UserResponse)
def read_user(
    user_id: UUID,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    user = get_user(db, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.get("/", response_model=list[UserResponse])
def list_users(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    return db.scalars(
        select(User).order_by(User.id).offset(skip).limit(limit)
    ).all()


@router.put("/me", response_model=UserResponse)
def replace_my_profile(
    payload: UserUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return update_user(db, user, payload)


@router.patch("/me", response_model=UserResponse)
def patch_my_profile(
    payload: UserPatch,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        return patch_user(db, user, payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
```

Add `DELETE /me` only when account deletion is required. Decide whether user-by-ID access is self-only or admin-only; enforce that policy on the server. `UUID` path values appear in OpenAPI as strings with `format: uuid`; numeric IDs are invalid.

## 26. Register routers

Create `app/api/v1/__init__.py`:

```python
from fastapi import APIRouter

from app.api.v1.routes import auth, user

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_router.include_router(user.router, prefix="/users", tags=["Users"])
```

Update `app/main.py`:

```python
from fastapi import FastAPI

from app.api.v1 import api_router

app = FastAPI(title="FastAPI App", version="1.0.0")
app.include_router(api_router, prefix="/api/v1")
```

Register each prefix exactly once. Check paths:

```bash
uv run python -c 'from app.main import app; print("\n".join(app.openapi()["paths"]))'
```

Expected examples include `/api/v1/auth/login`, `/api/v1/users/me`, and `/api/v1/users/{user_id}`.

## 27. Test with a separate database

Create a separate PostgreSQL database for tests. Never use production data for tests.

Create `tests/conftest.py`:

```python
import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.database.session import get_db
import app.models  # noqa: F401
from app.main import app

TEST_DATABASE_URL = os.environ["TEST_DATABASE_URL"]
test_engine = create_engine(TEST_DATABASE_URL)
TestSessionLocal = sessionmaker(
    bind=test_engine,
    autoflush=False,
    expire_on_commit=False,
)


@pytest.fixture()
def client():
    Base.metadata.create_all(test_engine)

    def override_get_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(test_engine)
```

Set `TEST_DATABASE_URL` in the shell or a local test-only environment file. Do not commit credentials.

Create `tests/test_auth.py`:

```python
def test_signup_and_login(client):
    signup = client.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "Test User",
            "email": "test@example.com",
            "username": "testuser",
            "password": "a-long-test-password",
        },
    )
    assert signup.status_code == 201
    assert "hashed_password" not in signup.json()

    login = client.post(
        "/api/v1/auth/login",
        json={"username": "testuser", "password": "a-long-test-password"},
    )
    assert login.status_code == 200
    assert login.json()["access_token"]
```

Run tests:

```bash
uv run pytest -q
```

Add tests for invalid credentials, absent/expired/wrong-type tokens, UUID paths, duplicate email/username, PATCH empty/null values, authorization failures, pagination limits, and database rollback.

## 28. Final run-through

Run the app:

```bash
uv run uvicorn app.main:app --reload
```

Check `GET /health`, `/docs`, database connectivity, and the generated OpenAPI paths. Then run:

```bash
uv run alembic current
uv run alembic upgrade head
uv run pytest -q
```

Before finishing, inspect the migration, confirm `.env` is ignored, confirm responses never expose password hashes, and confirm every write rolls back on failure.

## Folder structure

```text
fastapi-app/
├── .env
├── .env.example
├── .gitignore
├── alembic.ini
├── alembic/
│   ├── env.py
│   └── versions/
├── app/
│   ├── main.py
│   ├── api/
│   │   └── v1/
│   │       ├── __init__.py
│   │       └── routes/
│   │           ├── auth.py
│   │           └── user.py
│   ├── core/
│   │   ├── config.py
│   │   ├── dependencies.py
│   │   └── security.py
│   ├── database/
│   │   ├── base.py
│   │   ├── engine.py
│   │   └── session.py
│   ├── models/
│   │   ├── __init__.py
│   │   ├── base.py
│   │   ├── revoked_token.py
│   │   └── user.py
│   ├── schemas/
│   │   ├── auth.py
│   │   └── user.py
│   └── services/
│       └── user_service.py
├── tests/
│   ├── conftest.py
│   └── test_auth.py
├── pyproject.toml
└── uv.lock
```

## Checklist

1. Create directory; initialize `uv`; add packages.
2. Create folders, `.env`, `.env.example`, and `.gitignore`.
3. Create PostgreSQL role/database and confirm credentials.
4. Create settings, FastAPI app, SQLAlchemy Base, engine, and `get_db`.
5. Test `SELECT 1`.
6. Create models and import them in `app.models`.
7. Initialize Alembic; configure settings and metadata; generate and inspect migration; upgrade.
8. Create request/response schemas.
9. Implement password hashing, JWT helpers, and authentication dependencies.
10. Implement services and transaction handling.
11. Implement authentication and CRUD routes.
12. Register router prefixes once and inspect OpenAPI paths.
13. Test against a separate database.
14. Verify migrations, tests, authorization, error responses, and secret handling.
=======
# AuthService
>>>>>>> 5b75e7426cca738777f123aa90936f1b3b00cb75
