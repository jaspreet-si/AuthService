from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.dependencies import security, get_current_user
from app.models.user import User
from app.schemas.user import UserResponse

from app.core.dependencies import get_current_user



router = APIRouter(prefix="/users", tags=["users"])

@router.get("/me", response_model=UserResponse)
def get_my_profile(
    current_user: User = Depends(get_current_user),
):
    return current_user



from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db

@router.get(
    "/{user_id}",
    response_model=UserResponse,
)
def get_user_profile(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    user = db.scalar(
        select(User).where(User.id == user_id)
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    return user




from typing import List

from fastapi import Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.user import User
from app.schemas.user import UserResponse


@router.get(
    "/",
    response_model=List[UserResponse],
)
def get_all_users(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_user),
):
    users = db.scalars(
        select(User)
        .order_by(User.id)
        .offset(skip)
        .limit(limit)
    ).all()

    return users


from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.user import UserResponse, UserUpdateRequest

from app.services.user_service import (
    update_user,
    EmailAlreadyExistsError,
)


@router.put(
    "/me",
    response_model=UserResponse,
)
def update_my_profile(
    payload: UserUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    try:
        updated_user = update_user(
            db=db,
            user=current_user,
            payload=payload,
        )

        return updated_user

    except EmailAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    
from app.schemas.user import UserPatchRequest

from app.services.user_service import (
    patch_user,
    InvalidUserUpdateError,
)
@router.patch(
    "/me",
    response_model=UserResponse,
)
def patch_my_profile(
    payload: UserPatchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    try:
        updated_user = patch_user(
            db=db,
            user=current_user,
            payload=payload,
        )

        return updated_user

    except InvalidUserUpdateError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )

    except EmailAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )




from fastapi import Response

from app.services.user_service import delete_user

@router.delete(
    "/me",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_my_account(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    delete_user(
        db=db,
        user=current_user,
    )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )