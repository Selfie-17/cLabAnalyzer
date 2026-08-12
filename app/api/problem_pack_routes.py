import json
from typing import Optional
from fastapi import APIRouter, Request, Depends, Form, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.api.dependencies import require_roles
from app.models.domain import User, UserRole, ProblemPack, ProblemPackVersion, ProblemPackState
from app.services.problem_pack_service import (
    create_problem_pack, update_problem_pack, transition_problem_pack_state,
    duplicate_problem_pack, get_problem_pack_with_version
)

router = APIRouter(prefix="/teacher/problem-packs", tags=["Problem Packs"])


@router.get("", response_class=HTMLResponse)
async def list_problem_packs(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN]))
):
    packs = db.query(ProblemPack).order_by(ProblemPack.created_at.desc()).all()
    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="problem_packs/list.html",
        context={
            "user": user,
            "packs": packs,
            "active_page": "problem_packs"
        }
    )


@router.get("/create", response_class=HTMLResponse)
async def create_problem_pack_page(
    request: Request,
    user: User = Depends(require_roles([UserRole.TEACHER]))
):
    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="problem_packs/edit.html",
        context={
            "user": user,
            "pack": None,
            "current_version": None,
            "active_page": "problem_packs"
        }
    )


@router.post("")
async def create_problem_pack_post(
    request: Request,
    code: str = Form(...),
    title: str = Form(...),
    statement: Optional[str] = Form(None),
    input_format: Optional[str] = Form(None),
    output_format: Optional[str] = Form(None),
    constraints: Optional[str] = Form(None),
    sample_input: Optional[str] = Form(None),
    sample_output: Optional[str] = Form(None),
    canonical_solution: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN]))
):
    teacher_id = user.teacher_profile.id if user.teacher_profile else None
    test_vectors = []
    if sample_input is not None or sample_output is not None:
        test_vectors.append({
            "input": (sample_input or "").strip() + ("\n" if sample_input and not sample_input.endswith("\n") else ""),
            "expected_output": (sample_output or "").strip(),
            "weight": 1.0
        })

    pack = create_problem_pack(
        db=db,
        teacher_id=teacher_id,
        title=title.strip(),
        code=code.strip(),
        statement=(statement or "").strip(),
        input_format=(input_format or "").strip(),
        output_format=(output_format or "").strip(),
        constraints=(constraints or "").strip(),
        canonical_solution=(canonical_solution or "").strip(),
        test_vectors=test_vectors
    )
    return RedirectResponse(url=f"/teacher/problem-packs/{pack.id}", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{pack_id}/generate-spec")
async def generate_problem_pack_spec(
    pack_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN]))
):
    try:
        data = get_problem_pack_with_version(db, pack_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    pack = data["pack"]
    if pack.status == ProblemPackState.FROZEN:
        raise HTTPException(status_code=400, detail="Frozen problem packs cannot be re-generated.")

    cur_version = data["current_version"]
    payload = cur_version.payload_json if cur_version else {}
    statement = payload.get("statement") or payload.get("description") or pack.title

    from app.agents.context import AgentContext
    from app.agents.p0_problem_pack import P0ProblemPackAgent

    context = AgentContext(
        submission_id=f"p0-gen-{pack.id}",
        c_sources={1: f"Title: {pack.title}\nStatement: {statement}\nInput Format: {payload.get('input_format', '')}\nOutput Format: {payload.get('output_format', '')}"},
        db=db
    )

    agent = P0ProblemPackAgent()
    try:
        _, ai_data = agent.run(context)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gemini evaluation spec generation failed: {e}")

    # Merge AI generated fields cleanly into current payload while keeping teacher inputs
    progs = payload.get("programs", [{}])
    prog1 = progs[0] if progs else {}

    ai_canonical = ""
    if ai_data.get("canonical_solutions"):
        ai_canonical = ai_data["canonical_solutions"][0].get("code", "")

    ai_concepts = [c.get("concept", "") for c in ai_data.get("concept_map", []) if isinstance(c, dict)]
    ai_pitfalls = [p.get("description", p.get("short_name", "")) for p in ai_data.get("pitfall_taxonomy", []) if isinstance(p, dict)]
    ai_viva = [v.get("question", "") for v in ai_data.get("viva_bank", []) if isinstance(v, dict)]

    prog1["canonical_solution"] = prog1.get("canonical_solution") or ai_canonical
    prog1["concepts"] = ai_concepts or prog1.get("concepts", [])
    prog1["pitfalls"] = ai_pitfalls or prog1.get("pitfalls", [])
    prog1["fundamental_probes"] = ai_data.get("fundamental_probes") or prog1.get("fundamental_probes", [])
    prog1["viva_bank"] = ai_viva or prog1.get("viva_bank", [])
    prog1["ai_generated"] = True

    if ai_data.get("test_vectors") and not prog1.get("test_vectors"):
        prog1["test_vectors"] = [
            {"input": tv.get("input", ""), "expected_output": tv.get("expected_output", ""), "weight": tv.get("weight", 1.0)}
            for tv in ai_data["test_vectors"] if isinstance(tv, dict)
        ]

    payload["programs"] = [prog1]
    update_problem_pack(db, pack.id, pack.title, payload, commit_note="Generated evaluation specification with Gemini AI")

    return RedirectResponse(url=f"/teacher/problem-packs/{pack.id}", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/{pack_id}", response_class=HTMLResponse)
async def get_problem_pack_detail(
    pack_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN]))
):
    try:
        data = get_problem_pack_with_version(db, pack_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="problem_packs/detail.html",
        context={
            "user": user,
            "pack": data["pack"],
            "versions": data["versions"],
            "current_version": data["current_version"],
            "active_page": "problem_packs"
        }
    )


@router.get("/{pack_id}/edit", response_class=HTMLResponse)
async def edit_problem_pack_get(
    pack_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN]))
):
    try:
        data = get_problem_pack_with_version(db, pack_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    if data["pack"].status == ProblemPackState.FROZEN:
        raise HTTPException(status_code=400, detail="Frozen problem packs cannot be edited.")

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="problem_packs/edit.html",
        context={
            "user": user,
            "pack": data["pack"],
            "current_version": data["current_version"],
            "active_page": "problem_packs"
        }
    )


@router.post("/{pack_id}/edit")
async def edit_problem_pack_post(
    pack_id: str,
    request: Request,
    title: str = Form(...),
    payload_json_str: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN]))
):
    try:
        payload = json.loads(payload_json_str)
    except Exception as e:
        templates = request.app.state.templates
        data = get_problem_pack_with_version(db, pack_id)
        return templates.TemplateResponse(
            request=request,
            name="problem_packs/edit.html",
            context={
                "user": user,
                "pack": data["pack"],
                "current_version": data["current_version"],
                "error": f"Invalid JSON payload: {e}",
                "active_page": "problem_packs"
            },
            status_code=status.HTTP_400_BAD_REQUEST
        )

    try:
        update_problem_pack(db, pack_id, title.strip(), payload)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return RedirectResponse(url=f"/teacher/problem-packs/{pack_id}", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{pack_id}/state")
async def change_state(
    pack_id: str,
    target_state: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN]))
):
    try:
        state_enum = ProblemPackState(target_state)
        if state_enum == ProblemPackState.FROZEN:
            data = get_problem_pack_with_version(db, pack_id)
            cur_ver = data.get("current_version")
            if not cur_ver or not cur_ver.payload_json:
                raise HTTPException(status_code=400, detail="Cannot freeze problem pack: payload is missing.")
            payload = cur_ver.payload_json
            statement = payload.get("statement") or payload.get("description") or ""
            if not statement.strip():
                raise HTTPException(status_code=400, detail="Cannot freeze problem pack: problem statement is missing.")
            programs = payload.get("programs", [])
            if not programs:
                raise HTTPException(status_code=400, detail="Cannot freeze problem pack: at least one program definition is required.")

        transition_problem_pack_state(db, pack_id, state_enum)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return RedirectResponse(url=f"/teacher/problem-packs/{pack_id}", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{pack_id}/duplicate")
async def duplicate_pack(
    pack_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN]))
):
    teacher_id = user.teacher_profile.id if user.teacher_profile else None
    new_pack = duplicate_problem_pack(db, pack_id, teacher_id)
    return RedirectResponse(url=f"/teacher/problem-packs/{new_pack.id}", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/{pack_id}/compare", response_class=HTMLResponse)
async def compare_version(
    pack_id: str,
    request: Request,
    v: int = 1,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles([UserRole.TEACHER, UserRole.ADMIN]))
):
    pack = db.get(ProblemPack, pack_id)
    if not pack:
        raise HTTPException(status_code=404, detail="Problem Pack not found")

    selected = db.query(ProblemPackVersion).filter_by(problem_pack_id=pack.id, version_number=v).first()
    if not selected:
        raise HTTPException(status_code=404, detail="Version not found")

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name="problem_packs/compare.html",
        context={
            "user": user,
            "pack": pack,
            "selected_version": selected,
            "active_page": "problem_packs"
        }
    )
