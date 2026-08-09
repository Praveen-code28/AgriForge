from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from backend.app.api.deps import get_current_user, get_user_repo
from backend.app.core.config import get_settings
from backend.app.core.rate_limit import rate_limit
from backend.app.core.security import create_access_token
from backend.app.db.session import get_db
from backend.app.models import User
from backend.app.repositories.user_repository import UserRepository
from backend.app.schemas import Token, UserCreate, UserRead

router = APIRouter()

_login_limiter = Depends(
    rate_limit(
        get_settings().AUTH_RATE_LIMIT_ATTEMPTS,
        get_settings().AUTH_RATE_LIMIT_WINDOW_SECONDS,
    )
)


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(
    payload: UserCreate,
    db: Annotated[Session, Depends(get_db)],
    user_repo: Annotated[UserRepository, Depends(get_user_repo)],
    _: None = _login_limiter,
):
    if user_repo.get_by_email(db, payload.email):
        raise HTTPException(status_code=400, detail="Email already registered")
    return user_repo.create(db, payload.email, payload.password, payload.full_name)


@router.post("/login", response_model=Token)
def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[Session, Depends(get_db)],
    user_repo: Annotated[UserRepository, Depends(get_user_repo)],
    _: None = _login_limiter,
):
    user = user_repo.authenticate(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    token = create_access_token(user.id)
    return Token(access_token=token)
