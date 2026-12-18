from fastapi import APIRouter, Request, Response, Depends, HTTPException
from app.schema import AuthRequest, ErrorResponse
from app.core.db import get_db
from typing import Annotated
from sqlalchemy.orm import Session
from app.core.monitoring import get_logger
from app.core.dependencies import auth_manager
from app.core.monitoring import get_logger
from app.core.limiter import limiter
from app.core.config import get_settings


router = APIRouter(tags=['auth'])

logger = get_logger()

@router.post("/login", response_model = None | ErrorResponse)
@limiter.limit(get_settings().rate_limit)
def login(request: Request, response: Response, body: AuthRequest, db: Annotated[Session, Depends(get_db)]):
    try:
        login = auth_manager.login(username=body.username, password=body.password, db=db)

        if not login:
            return ErrorResponse(
                error_response="Invalid Username or Password.",
                extra_data=dict()
            )
        
    except Exception as e:
        logger.exception(e)
        raise e

@router.post("/signup", response_model = None | ErrorResponse)
@limiter.limit(get_settings().rate_limit)
def signup(request: Request, response: Response, body: AuthRequest, db: Annotated[Session, Depends(get_db)]):
    try:
        signup = auth_manager.signup(username=body.username, password=body.password, db=db)

        if not signup:
            return ErrorResponse(
                error_response="Account with Username already exists",
                extra_data=dict()
            )
    except Exception as e:
        logger.warning(e)
        raise e

