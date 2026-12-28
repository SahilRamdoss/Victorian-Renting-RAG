from fastapi import APIRouter, Request, Response, Depends, HTTPException, status
from app.schema import AuthRequest
from app.core.db import get_db
from typing import Annotated
from sqlalchemy.orm import Session
from app.core.monitoring import get_logger
from app.core.dependencies import auth_manager
from app.core.limiter import limiter
from app.core.config import get_settings
from app.core.sessions import COOKIE_NAME, session_manager, get_current_user
from app.models import User


router = APIRouter(tags=['auth'])

logger = get_logger()


def _start_session(response: Response, user: User) -> None:
    settings = get_settings()
    session_id = session_manager.create(user_id=user.id, username=user.username)
    response.set_cookie(
        key=COOKIE_NAME,
        value=session_id,
        httponly=True,                       
        secure=settings.cookie_secure,       
        samesite="lax",                      
        max_age=settings.session_ttl_seconds,
        path="/",
    )


@router.post("/login")
@limiter.limit(get_settings().rate_limit)
def login(request: Request, response: Response, body: AuthRequest, db: Annotated[Session, Depends(get_db)]):
    try:
        user = auth_manager.login(username=body.username, password=body.password, db=db)

        if user is None:
            raise HTTPException(status_code=401, detail="Invalid Username or Password.")

        _start_session(response, user)
        return {"username": user.username}
    except Exception as e:
        logger.exception(e)
        raise


@router.post("/signup", status_code=201)
@limiter.limit(get_settings().rate_limit)
def signup(request: Request, response: Response, body: AuthRequest, db: Annotated[Session, Depends(get_db)]):
    try:
        username = body.username
        password = body.password

        if not username or not password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Username and password are required"
            )

        if len(username) > 64:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Username must not exceed 64 characters"
            )

        user = auth_manager.signup(username=username, password=password, db=db)

        if user is None:
            raise HTTPException(status_code=409, detail="Account with Username already exists")

        _start_session(response, user)
        return {"username": user.username}

    except Exception as e:
        logger.warning(e)
        raise


@router.post("/logout")
def logout(request: Request, response: Response):
    try: 
        session_id = request.cookies.get(COOKIE_NAME)
        if session_id:
            session_manager.delete(session_id)
        response.delete_cookie(COOKIE_NAME, path="/")
        return {"ok": True}
    except Exception as e:
        logger.warning(e)
        raise


@router.get("/me")
def me(user: Annotated[dict, Depends(get_current_user)]):
    return user