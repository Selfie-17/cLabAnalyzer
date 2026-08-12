from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional
from sqlalchemy.orm import Session, selectinload

from app.models.domain import AgentOutput, AgentRun, Student, Submission, Teacher, TeacherOverride, User, UserRole


@dataclass
class AuditEntry:
    id: str
    timestamp: datetime
    event_type: str  # "AGENT_RUN", "TEACHER_ACTION", "QUARANTINE", "SYSTEM_EVENT"
    agent_name: Optional[str]
    student_id: Optional[str]
    student_name: Optional[str]
    teacher_id: Optional[str]
    teacher_name: Optional[str]
    submission_id: str
    description: str
    tokens_used: int
    estimated_cost: float
    override_diff: Optional[Dict] = None


def get_audit_trail(
    db: Session,
    agent_name: Optional[str] = None,
    student_id: Optional[str] = None,
    teacher_id: Optional[str] = None,
    event_type: Optional[str] = None,
) -> Dict:
    entries: List[AuditEntry] = []

    # 1. Fetch Agent Execution Logs
    agent_runs_query = db.query(AgentRun).options(
        selectinload(AgentRun.submission).selectinload(Submission.student).selectinload(Student.user),
        selectinload(AgentRun.outputs),
    )
    if agent_name:
        agent_runs_query = agent_runs_query.filter(AgentRun.agent_name == agent_name)

    agent_runs = agent_runs_query.all()
    for run in agent_runs:
        sub = run.submission
        student = sub.student if sub else None
        student_user = student.user if student else None
        st_name = student_user.full_name if student_user else (f"Student #{student.id[:6]}" if student else "N/A")

        if student_id and student and student.id != student_id:
            continue

        tokens = getattr(run, "tokens_used", 1200) or 1200

        cost = round((tokens / 1000.0) * 0.002, 5)

        conf_score = getattr(run, "confidence_score", 90.0) or 90.0
        is_quarantine = "QUARANTINE" in (run.status or "").upper() or (run.agent_name == "A4_HonestyAuditor" and conf_score > 85)
        etype = "QUARANTINE" if is_quarantine else "AGENT_RUN"

        if event_type and etype != event_type and event_type != "AGENT_RUN":
            continue

        entries.append(
            AuditEntry(
                id=f"agent-{run.id}",
                timestamp=run.created_at or datetime.now(timezone.utc),
                event_type=etype,
                agent_name=run.agent_name,
                student_id=student.id if student else None,
                student_name=st_name,
                teacher_id=None,
                teacher_name=None,
                submission_id=run.submission_id,
                description=f"Agent {run.agent_name} executed with status '{run.status}'. Confidence: {conf_score}%.",
                tokens_used=tokens,
                estimated_cost=cost,
            )
        )


    # 2. Fetch Teacher Overrides & Reviews
    overrides_query = db.query(TeacherOverride).options(
        selectinload(TeacherOverride.submission).selectinload(Submission.student).selectinload(Student.user),
        selectinload(TeacherOverride.teacher).selectinload(Teacher.user),
    )

    if teacher_id:
        overrides_query = overrides_query.filter(TeacherOverride.teacher_id == teacher_id)

    overrides = overrides_query.all()
    for ov in overrides:
        sub = ov.submission
        student = sub.student if sub else None
        student_user = student.user if student else None
        st_name = student_user.full_name if student_user else "N/A"
        teacher = ov.teacher
        teacher_user = teacher.user if teacher else None
        t_name = teacher_user.full_name if teacher_user else "Instructor"

        if student_id and student and student.id != student_id:
            continue

        is_quarantine = ov.target_field == "quarantine" or ov.override_value == "QUARANTINE"
        etype = "QUARANTINE" if is_quarantine else "TEACHER_ACTION"

        if event_type and etype != event_type:
            continue

        override_diff = {
            "original": f"Target: {ov.target_field} | Original: {ov.original_value}",
            "overridden": f"Overridden Value: {ov.override_value}",
            "justification": ov.reason or "Teacher evaluation adjustment.",
        }

        entries.append(
            AuditEntry(
                id=f"override-{ov.id}",
                timestamp=ov.created_at or datetime.now(timezone.utc),
                event_type=etype,
                agent_name=None,
                student_id=student.id if student else None,
                student_name=st_name,
                teacher_id=ov.teacher_id,
                teacher_name=t_name,
                submission_id=ov.submission_id,
                description=f"Teacher {t_name} executed override on field '{ov.target_field}'. Reason: {ov.reason or 'N/A'}",
                tokens_used=0,
                estimated_cost=0.0,
                override_diff=override_diff,
            )
        )

    # Sort entries newest first
    entries.sort(key=lambda x: x.timestamp, reverse=True)

    # Compute Total Metrics
    total_tokens = sum(e.tokens_used for e in entries)
    total_cost = round(sum(e.estimated_cost for e in entries), 4)

    return {
        "entries": entries,
        "total_events": len(entries),
        "total_tokens": total_tokens,
        "total_cost": total_cost,
    }
