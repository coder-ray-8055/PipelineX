"""Account routes; session identifiers are never exposed in response bodies."""
from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from backend.schemas.auth import Register, Login, ChangePassword
from backend.services import auth_service as auth
from .datasets import execute

router=APIRouter(prefix="/api/auth",tags=["authentication"])


def ip(request):
    return request.client.host if request.client else "local"


@router.post("/register",status_code=201)
def register(body:Register,request:Request):
    return execute(auth.register,body,ip(request))


@router.post("/login")
def login(body:Login,request:Request):
    user,token=execute(auth.login,body,ip(request),request.cookies.get(auth.COOKIE))
    response=JSONResponse({"user":user,"csrf":auth.csrf(token)},headers={"Cache-Control":"no-store"})
    response.set_cookie(auth.COOKIE,token,httponly=True,secure=auth.cookie_secure(),samesite="strict",path="/",max_age=86400)
    return response


@router.get("/me")
def me(request:Request):
    return {"user":request.state.user,"csrf":auth.csrf(request.cookies[auth.COOKIE])}


@router.get("/csrf")
def csrf(request:Request):
    return {"csrf":auth.csrf(request.cookies[auth.COOKIE])}


@router.post("/logout",status_code=204)
def logout(request:Request):
    execute(auth.logout,request.cookies.get(auth.COOKIE))
    response=Response(status_code=204)
    response.delete_cookie(auth.COOKIE,path="/",secure=auth.cookie_secure(),httponly=True,samesite="strict")
    return response


@router.post("/change-password",status_code=204)
def change_password(body:ChangePassword,request:Request):
    execute(auth.change_password,request.state.user["id"],body)
    response=Response(status_code=204)
    response.delete_cookie(auth.COOKIE,path="/",secure=auth.cookie_secure(),httponly=True,samesite="strict")
    return response
