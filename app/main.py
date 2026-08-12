import logging
from pathlib import Path
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config.settings import settings
from app.api.routes import api_router
from app.api.auth_routes import router as auth_router
from app.api.dashboard_routes import router as dashboard_router
from app.api.design_routes import router as design_router
from app.api.problem_pack_routes import router as problem_pack_router
from app.api.student_submission_routes import router as student_submission_router
from app.api.teacher_submission_routes import router as teacher_submission_router
from app.api.s0_routes import router as s0_router
from app.api.viva_routes import router as viva_router
from app.api.orchestration_routes import router as orchestration_router
from app.api.teacher_review_routes import router as teacher_review_router
from app.api.student_report_routes import router as student_report_router
from app.api.class_diagnostics_routes import router as class_diagnostics_router
from app.api.cohort_diagnostics_routes import router as cohort_diagnostics_router
from app.api.audit_log_routes import router as audit_log_router
from app.api.appeal_routes import router as appeal_router
from app.api.prompt_registry_routes import router as prompt_registry_router
from app.api.batch_reevaluation_routes import router as batch_reevaluation_router
from app.api.profile_routes import router as profile_router
from app.api.teacher_reports_routes import router as teacher_reports_router
from app.api.coordinator_extra_routes import router as coordinator_extra_router
from app.api.admin_management_routes import router as admin_management_router
from app.api.pipeline_console_routes import router as test_console_router









from app.database.session import SessionLocal, Base, engine

from app.models import User, Student, Teacher, Coordinator, UserRole, ProblemPack, ClassGroup, LabRound
from app.services.auth import hash_password
from app.services.problem_pack_service import create_problem_pack

# Configure logging
logging.basicConfig(
    level=settings.LOG_LEVEL,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger("c_lab_system")

BASE_DIR = Path(__file__).resolve().parent.parent


def seed_demo_users(seed_academic: bool = True):
    """Ensure database schema exists and required system user accounts are provisioned.

    When seed_academic is True (default for automated unit tests), also seeds initial test ClassGroup,
    LabRound, and ProblemPack. Production application startup calls this with seed_academic=False.
    """
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        demo_accounts = [
            ("student@univ.edu", UserRole.STUDENT, "Alice Student"),
            ("teacher@univ.edu", UserRole.TEACHER, "Dr. Smith"),
            ("coordinator@univ.edu", UserRole.COORDINATOR, "Prof. Davis"),
            ("admin@univ.edu", UserRole.ADMIN, "System Administrator"),
        ]

        teacher_obj = None
        for email, role, name in demo_accounts:
            user = db.query(User).filter_by(email=email).first()
            if not user:
                user = User(
                    email=email,
                    password_hash=hash_password("password123"),
                    role=role,
                    full_name=name,
                    is_active=True
                )
                db.add(user)
                db.commit()
                db.refresh(user)

                if role == UserRole.STUDENT:
                    student = Student(user_id=user.id, roll_number="CS2026-001", section="A", batch_year=2026)
                    db.add(student)
                elif role == UserRole.TEACHER:
                    teacher_obj = Teacher(user_id=user.id, department="Computer Science", designation="Associate Professor")
                    db.add(teacher_obj)
                elif role == UserRole.COORDINATOR:
                    coord = Coordinator(user_id=user.id, department="Computer Science")
                    db.add(coord)
                db.commit()
            elif role == UserRole.TEACHER and seed_academic:
                teacher_obj = user.teacher_profile

        if seed_academic:
            # Seed initial P0 Problem Pack if none exists (for test fixtures)
            pack = db.query(ProblemPack).filter_by(code="PP-LAB-01").first()
            if not pack:
                t_id = teacher_obj.id if teacher_obj else None
                pack = create_problem_pack(
                    db,
                    teacher_id=t_id,
                    title="P0 Standard Problem Pack (Programs 1-11)",
                    code="PP-LAB-01"
                )

            # Seed initial ClassGroup & LabRound (for test fixtures)
            cls = db.query(ClassGroup).filter_by(code="CS101").first()
            if not cls:
                t_id = teacher_obj.id if teacher_obj else None
                cls = ClassGroup(name="C Programming Lab 101", code="CS101", teacher_id=t_id, academic_term="Fall 2026")
                db.add(cls)
                db.commit()
                db.refresh(cls)

            lab_round = db.query(LabRound).filter_by(title="Lab 1: Pointers & Search").first()
            if not lab_round:
                now = datetime.now(timezone.utc)
                lab_round = LabRound(
                    class_id=cls.id,
                    title="Lab 1: Pointers & Search",
                    problem_pack_id=pack.id,
                    start_time=now,
                    end_time=now,
                    status="ACTIVE"
                )
                db.add(lab_round)
                db.commit()

    finally:
        db.close()


ensure_required_users = seed_demo_users


@asynccontextmanager
async def lifespan(app: FastAPI):
    seed_demo_users(seed_academic=False)
    yield



app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    debug=settings.DEBUG,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# Static files mounting
static_dir = BASE_DIR / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

uploads_dir = BASE_DIR / "uploads"
uploads_dir.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(uploads_dir)), name="uploads")

# Jinja2 templates initialization
templates_dir = BASE_DIR / "app" / "templates"
templates = Jinja2Templates(directory=str(templates_dir))
import json
templates.env.filters["tojson"] = lambda obj, indent=None: json.dumps(obj, indent=indent, default=str)
app.state.templates = templates


# Include Routers
app.include_router(api_router)
app.include_router(auth_router)
app.include_router(dashboard_router)
app.include_router(design_router)
app.include_router(problem_pack_router)
app.include_router(student_submission_router)
app.include_router(teacher_submission_router)
app.include_router(s0_router)
app.include_router(viva_router)
app.include_router(orchestration_router)
app.include_router(teacher_review_router)
app.include_router(student_report_router)
app.include_router(class_diagnostics_router)
app.include_router(cohort_diagnostics_router)
app.include_router(audit_log_router)
app.include_router(appeal_router)
app.include_router(prompt_registry_router)
app.include_router(batch_reevaluation_router)
app.include_router(profile_router)
app.include_router(teacher_reports_router)
app.include_router(coordinator_extra_router)
app.include_router(admin_management_router)
app.include_router(test_console_router)











@app.get("/", response_class=HTMLResponse, tags=["Web"])
async def root(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "app_name": settings.APP_NAME,
            "app_version": settings.APP_VERSION,
            "environment": settings.ENVIRONMENT,
            "provider": settings.MODEL_PROVIDER
        }
    )


@app.get("/health", tags=["Health"])
async def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "provider": settings.MODEL_PROVIDER
    }


from starlette.exceptions import HTTPException as StarletteHTTPException
from app.api.dependencies import get_current_user_optional


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    if exc.status_code == status.HTTP_307_TEMPORARY_REDIRECT:
        headers = dict(exc.headers) if exc.headers else {}
        return RedirectResponse(url=headers.get("Location", "/login"), status_code=307)

    if request.url.path.startswith("/api/"):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail}
        )

    db = SessionLocal()
    try:
        current_user = get_current_user_optional(request, db)
    finally:
        db.close()

    if exc.status_code == 403:
        return templates.TemplateResponse(
            request=request,
            name="errors/403.html",
            context={"detail": exc.detail, "user": current_user, "app_name": settings.APP_NAME},
            status_code=403
        )

    if exc.status_code == 404:
        return templates.TemplateResponse(
            request=request,
            name="errors/404.html",
            context={"user": current_user, "app_name": settings.APP_NAME},
            status_code=404
        )

    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail}
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    if request.url.path.startswith("/api/"):
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error", "error": str(exc)}
        )
    return HTMLResponse(
        content=f"<h1>500 Internal Server Error</h1><p>{exc}</p>",
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
