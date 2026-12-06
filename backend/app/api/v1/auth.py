from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.engine import auth

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterIn(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)
    name: str = Field(default="", max_length=100)
    business: str = Field(default="", max_length=120)


class LoginIn(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


@router.post("/register", status_code=201)
def register(body: RegisterIn):
    try:
        user = auth.register(body.email, body.password, body.name, body.business)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"token": auth.make_token(user), "user": auth.public_user(user)}


@router.post("/login")
def login(body: LoginIn):
    user = auth.login(body.email, body.password)
    if not user:
        raise HTTPException(status_code=401, detail="incorrect email or password")
    return {"token": auth.make_token(user), "user": auth.public_user(user)}


@router.get("/me")
def me(user=auth.CurrentUser):
    return auth.public_user(user)
