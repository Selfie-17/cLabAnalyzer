from typing import Optional, List, Dict, Any
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.models.domain import ProblemPack, ProblemPackVersion, ProblemPackState, Teacher


def create_empty_problem_pack_payload(
    title: str,
    statement: str = "",
    input_format: str = "",
    output_format: str = "",
    constraints: str = "",
    canonical_solution: str = "",
    test_vectors: Optional[List[Dict[str, Any]]] = None
) -> Dict[str, Any]:
    clean_statement = statement.strip() if statement else f"Problem statement for {title}"
    return {
        "title": title,
        "description": clean_statement,
        "statement": clean_statement,
        "input_format": input_format.strip() if input_format else "",
        "output_format": output_format.strip() if output_format else "",
        "constraints": constraints.strip() if constraints else "",
        "programs": [
            {
                "program_number": 1,
                "title": title,
                "statement": clean_statement,
                "input_format": input_format.strip() if input_format else "",
                "output_format": output_format.strip() if output_format else "",
                "constraints": constraints.strip() if constraints else "",
                "canonical_solution": canonical_solution.strip() if canonical_solution else "",
                "concepts": [],
                "pitfalls": [],
                "fundamental_probes": [],
                "viva_bank": [],
                "novelty_baseline": {"expected_shape": clean_statement},
                "test_vectors": test_vectors or []
            }
        ]
    }


def create_problem_pack(
    db: Session,
    teacher_id: Optional[str],
    title: str,
    code: str,
    payload: Optional[Dict[str, Any]] = None,
    statement: str = "",
    input_format: str = "",
    output_format: str = "",
    constraints: str = "",
    canonical_solution: str = "",
    test_vectors: Optional[List[Dict[str, Any]]] = None
) -> ProblemPack:
    if payload is None:
        payload = create_empty_problem_pack_payload(
            title=title,
            statement=statement,
            input_format=input_format,
            output_format=output_format,
            constraints=constraints,
            canonical_solution=canonical_solution,
            test_vectors=test_vectors
        )

    pack = ProblemPack(
        title=title,
        code=code.upper().strip(),
        created_by_id=teacher_id,
        status=ProblemPackState.DRAFT
    )
    db.add(pack)
    db.commit()
    db.refresh(pack)

    # Initial Version 1
    version = ProblemPackVersion(
        problem_pack_id=pack.id,
        version_number=1,
        payload_json=payload
    )
    db.add(version)
    db.commit()
    db.refresh(version)

    pack.current_version_id = version.id
    db.commit()
    db.refresh(pack)
    return pack


def update_problem_pack(
    db: Session,
    pack_id: str,
    title: str,
    payload: Dict[str, Any],
    commit_note: str = "Updated problem pack"
) -> ProblemPack:
    pack = db.get(ProblemPack, pack_id)
    if not pack:
        raise ValueError("Problem Pack not found")

    if pack.status == ProblemPackState.FROZEN:
        raise ValueError("Cannot edit a FROZEN Problem Pack during an active grading round.")

    # Determine next version number
    current_versions = db.query(ProblemPackVersion).filter_by(problem_pack_id=pack.id).all()
    next_ver_num = max([v.version_number for v in current_versions], default=0) + 1

    new_version = ProblemPackVersion(
        problem_pack_id=pack.id,
        version_number=next_ver_num,
        payload_json=payload
    )
    db.add(new_version)
    db.commit()
    db.refresh(new_version)

    pack.title = title
    pack.current_version_id = new_version.id
    db.commit()
    db.refresh(pack)
    return pack


def transition_problem_pack_state(db: Session, pack_id: str, target_state: ProblemPackState) -> ProblemPack:
    pack = db.get(ProblemPack, pack_id)
    if not pack:
        raise ValueError("Problem Pack not found")

    pack.status = target_state
    db.commit()
    db.refresh(pack)
    return pack


def duplicate_problem_pack(db: Session, pack_id: str, teacher_id: Optional[str]) -> ProblemPack:
    source_pack = db.get(ProblemPack, pack_id)
    if not source_pack:
        raise ValueError("Source Problem Pack not found")

    # Get active payload
    latest_version = db.get(ProblemPackVersion, source_pack.current_version_id) if source_pack.current_version_id else None
    payload = latest_version.payload_json if latest_version else get_default_problem_pack_payload(source_pack.title)

    new_code = f"{source_pack.code}-COPY-{int(datetime.now(timezone.utc).timestamp())}"
    new_title = f"{source_pack.title} (Copy)"

    return create_problem_pack(db, teacher_id, new_title, new_code, payload)


def get_problem_pack_with_version(db: Session, pack_id: str) -> Dict[str, Any]:
    pack = db.get(ProblemPack, pack_id)
    if not pack:
        raise ValueError("Problem Pack not found")

    versions = db.query(ProblemPackVersion).filter_by(problem_pack_id=pack.id).order_by(ProblemPackVersion.version_number.desc()).all()
    current_version = db.get(ProblemPackVersion, pack.current_version_id) if pack.current_version_id else (versions[0] if versions else None)

    return {
        "pack": pack,
        "versions": versions,
        "current_version": current_version
    }
