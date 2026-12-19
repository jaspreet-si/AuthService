from fastapi import APIRouter,Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.models.revoked_token import RevokedToken
from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import SignUpRequest, LoginRequest, TokenResponse, RefreshRequest,LogoutRequest
from app.schemas.user import UserResponse
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_token_pair,
    decode_token
)

import jwt
from datetime import datetime, timezone
from uuid import UUID


from app.models.revoked_token import RevokedToken
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.dependencies import get_current_user


bearer_scheme = HTTPBearer(auto_error=False)

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)   



@router.post(
    "/signup",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def signup(
    payload: SignUpRequest,
    db: Session = Depends(get_db),
):
    # 1. Check if email already exists
    existing_user = (
        db.query(User)
        .filter(User.email == payload.email)
        .first()
    )

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    # 2. Hash password
    hashed_password = hash_password(payload.password)

    # 3. Create user
    new_user = User(
        full_name=payload.full_name,
        email=payload.email,
        username=payload.username,
        hashed_password=hashed_password,
    )

    # 4. Save user
    try:
        db.add(new_user)
        db.commit()
        db.refresh(new_user)

    except Exception:
        db.rollback()
        raise

    # 5. Return user details
    return new_user


@router.post(
    "/login",
    response_model=TokenResponse,
)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
):
    # 1. Find user
    user = (
        db.query(User)
        .filter(User.username == payload.username)
        .first()
    )

    # 2. Verify credentials
    if not user or not verify_password(
        payload.password,
        user.hashed_password,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 3. Check account status
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive",
        )

    # 4. Generate JWT
    token_pair = create_token_pair(user_id=user.id)

    # 5. Return token
    return TokenResponse(
        access_token=token_pair["access_token"],
        refresh_token=token_pair["refresh_token"],
        token_type="bearer",
    )



@router.post(
    "/refresh",
    response_model=TokenResponse,
)
def refresh_access_token(
    payload: RefreshRequest,
    db: Session = Depends(get_db),
):
    # 1. Decode refresh token
    try:
        token_payload = decode_token(payload.refresh_token)

        if token_payload["type"] != "refresh":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token",
            )

        user_id = UUID(token_payload["sub"])
        jti = token_payload["jti"]

    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )

    # 2. Check whether refresh token is already revoked
    revoked = (
        db.query(RevokedToken)
        .filter(RevokedToken.jti == jti)
        .first()
    )

    if revoked:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has been revoked",
        )

    # 3. Find user
    user = db.query(User).filter(User.id == user_id).first()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User is not authorized",
        )

    # 4. Revoke old refresh token
    expires_at = datetime.fromtimestamp(
        token_payload["exp"],
        tz=timezone.utc,
    )

    try:
        db.add(
            RevokedToken(
                jti=jti,
                expires_at=expires_at,
            )
        )

        # 5. Generate new token pair
        new_tokens = create_token_pair(user.id)

        db.commit()

    except Exception:
        db.rollback()
        raise

    # 6. Return new token pair
    return new_tokens




@router.post("/logout")
def logout(
    payload: LogoutRequest,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # 1. Decode access token
    try:
        access_payload = decode_token(credentials.credentials)

        if access_payload["type"] != "access":
            raise HTTPException(
                status_code=401,
                detail="Access token required",
            )

        # 2. Decode refresh token
        refresh_payload = decode_token(payload.refresh_token)

        if refresh_payload["type"] != "refresh":
            raise HTTPException(
                status_code=401,
                detail="Refresh token required",
            )

        # 3. Ensure both tokens belong to the same user
        if (
            access_payload["sub"] != str(current_user.id)
            or refresh_payload["sub"] != str(current_user.id)
        ):
            raise HTTPException(
                status_code=401,
                detail="Tokens do not belong to the same user",
            )

    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token",
        )

    # 4. Check whether refresh token is already revoked
    existing_refresh = (
        db.query(RevokedToken)
        .filter(RevokedToken.jti == refresh_payload["jti"])
        .first()
    )

    if existing_refresh:
        raise HTTPException(
            status_code=401,
            detail="Refresh token has already been revoked",
        )

    # 5. Revoke both tokens
    try:
        access_expiry = datetime.fromtimestamp(
            access_payload["exp"],
            tz=timezone.utc,
        )

        refresh_expiry = datetime.fromtimestamp(
            refresh_payload["exp"],
            tz=timezone.utc,
        )

        db.add_all([
            RevokedToken(
                jti=access_payload["jti"],
                expires_at=access_expiry,
            ),
            RevokedToken(
                jti=refresh_payload["jti"],
                expires_at=refresh_expiry,
            ),
        ])

        db.commit()

    except Exception:
        db.rollback()
        raise

    return {
        "message": "Successfully logged out"
    }