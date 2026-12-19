from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.user import User
from app.schemas.user import UserUpdateRequest


class EmailAlreadyExistsError(Exception):
    pass


def update_user(
    db: Session,
    user: User,
    payload: UserUpdateRequest,
) -> User:

    user.full_name = payload.full_name
    user.email = payload.email

    try:
        db.commit()
        db.refresh(user)

    except IntegrityError:
        db.rollback()

        raise EmailAlreadyExistsError(
            "Email already registered"
        )

    return user


from sqlalchemy.exc import IntegrityError

from app.models.user import User
from app.schemas.user import UserPatchRequest


class InvalidUserUpdateError(Exception):
    pass


def patch_user(
    db: Session,
    user: User,
    payload: UserPatchRequest,
) -> User:

    update_data = payload.model_dump(
        exclude_unset=True
    )

    # Reject empty request body
    if not update_data:
        raise InvalidUserUpdateError(
            "At least one field is required"
        )

    # Reject explicitly supplied null values
    if any(value is None for value in update_data.values()):
        raise InvalidUserUpdateError(
            "Fields cannot be null"
        )

    # Update only supplied fields
    for field, value in update_data.items():
        setattr(user, field, value)

    try:
        db.commit()
        db.refresh(user)

    except IntegrityError:
        db.rollback()

        raise EmailAlreadyExistsError(
            "Email already registered"
        )

    return user




from sqlalchemy.orm import Session

from app.models.user import User


def delete_user(
    db: Session,
    user: User,
) -> None:

    try:
        db.delete(user)
        db.commit()

    except Exception:
        db.rollback()
        raise
    