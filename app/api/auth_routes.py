from fastapi import APIRouter, Request, Depends, Form, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.services.auth import authenticate_user, create_session_token
from app.api.dependencies import SESSION_COOKIE_NAME, get_current_user_optional
from app.models.domain import UserRole

from typing import Optional
from app.models.domain import User, Student, Teacher, Coordinator
from app.services.auth import hash_password

router = APIRouter(tags=["Authentication"])


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, current_user = Depends(get_current_user_optional)):
    if current_user:
        dest = f"/{current_user.role.value.lower()}/dashboard"
        return RedirectResponse(url=dest, status_code=status.HTTP_303_SEE_OTHER)

    # Use templates from request.app.state or Jinja2Templates
    templates = request.app.state.templates
    return templates.TemplateResponse(request=request, name="login.html", context={"error": None})


@router.post("/login")
async def login_post(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db)
):
    user = authenticate_user(db, email.strip(), password)
    if not user:
        templates = request.app.state.templates
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"error": "Invalid email address or password."},
            status_code=status.HTTP_401_UNAUTHORIZED
        )

    token = create_session_token(user.id, user.email, user.role.value)
    dest = f"/{user.role.value.lower()}/dashboard"
    response = RedirectResponse(url=dest, status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        max_age=86400,
        samesite="lax"
    )
    return response


@router.get("/register", response_class=HTMLResponse)
async def register_page(request: Request, current_user = Depends(get_current_user_optional)):
    if current_user:
        dest = f"/{current_user.role.value.lower()}/dashboard"
        return RedirectResponse(url=dest, status_code=status.HTTP_303_SEE_OTHER)

    templates = request.app.state.templates
    return templates.TemplateResponse(request=request, name="register.html", context={"error": None})


@router.post("/register")
async def register_post(
    request: Request,
    full_name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    role: str = Form("STUDENT"),
    roll_number: Optional[str] = Form(None),
    section: Optional[str] = Form("A"),
    department: Optional[str] = Form("Computer Science"),
    db: Session = Depends(get_db)
):
    templates = request.app.state.templates
    email_clean = email.strip().lower()

    existing = db.query(User).filter_by(email=email_clean).first()
    if existing:
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={"error": "An account with this email address already exists."},
            status_code=status.HTTP_400_BAD_REQUEST
        )

    try:
        role_enum = UserRole(role.upper())
    except ValueError:
        role_enum = UserRole.STUDENT

    user = User(
        email=email_clean,
        password_hash=hash_password(password),
        role=role_enum,
        full_name=full_name.strip(),
        is_active=True
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    if role_enum == UserRole.STUDENT:
        r_num = roll_number.strip() if roll_number else f"CS2026-{user.id[:4]}"
        student = Student(user_id=user.id, roll_number=r_num, section=section or "A", batch_year=2026)
        db.add(student)
    elif role_enum == UserRole.TEACHER:
        teacher = Teacher(user_id=user.id, department=department or "Computer Science", designation="Lecturer")
        db.add(teacher)
    elif role_enum == UserRole.COORDINATOR:
        coord = Coordinator(user_id=user.id, department=department or "Computer Science")
        db.add(coord)

    db.commit()

    token = create_session_token(user.id, user.email, user.role.value)
    dest = f"/{user.role.value.lower()}/dashboard"
    response = RedirectResponse(url=dest, status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        max_age=86400,
        samesite="lax"
    )
    return response


@router.get("/logout")
@router.post("/logout")
async def logout(request: Request):
    response = RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(SESSION_COOKIE_NAME)
    return response
