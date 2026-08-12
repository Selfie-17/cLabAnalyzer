from typing import Optional, List, Callable, Union
from fastapi import Request, Depends, HTTPException, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.domain import User, UserRole
from app.services.auth import verify_session_token

SESSION_COOKIE_NAME = "c_lab_session"


def get_current_user_optional(
    request: Request,
    db: Session = Depends(get_db)
) -> Optional[User]:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    data = verify_session_token(token)
    if not data or "user_id" not in data:
        return None
    user = db.get(User, data["user_id"])
    if not user or not user.is_active:
        return None
    return user


def get_current_user(
    request: Request,
    user: Optional[User] = Depends(get_current_user_optional)
) -> User:
    if not user:
        if "text/html" in request.headers.get("accept", ""):
            raise HTTPException(
                status_code=status.HTTP_307_TEMPORARY_REDIRECT,
                headers={"Location": "/login"}
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided or session expired"
        )
    return user


def require_roles(allowed_roles: List[UserRole]) -> Callable:
    def role_checker(
        request: Request,
        user: User = Depends(get_current_user)
    ) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access forbidden: User role '{user.role.value}' is not authorized to access this resource."
            )
        return user
    return role_checker


def require_role(role: Union[UserRole, str]) -> Callable:
    if isinstance(role, str):
        role_obj = UserRole(role.upper())
    else:
        role_obj = role
    return require_roles([role_obj])


def require_any_role(*roles: Union[UserRole, str]) -> Callable:
    role_objs = []
    for r in roles:
        if isinstance(r, str):
            role_objs.append(UserRole(r.upper()))
        else:
            role_objs.append(r)
    return require_roles(role_objs)
