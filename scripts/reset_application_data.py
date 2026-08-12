import sys
import os
import argparse
from pathlib import Path

# Add project root to sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app.database.session import SessionLocal, engine
from app.models.domain import (
    User, Student, Teacher, Coordinator,
    ClassGroup, LabRound, ProblemPack, ProblemPackVersion,
    Submission, ProgramSubmission, ReportPage, StaticAnalysis,
    AgentRun, AgentOutput, StudentAggregate, ClassAnalytics,
    CohortAnalytics, VivaSession, ExaminerRecord, TeacherOverride,
    AuditRecord, CalibrationRun, Appeal, InjectionAttempt, TestRun
)


def get_counts(db):
    return {
        "users": db.query(User).count(),
        "students": db.query(Student).count(),
        "teachers": db.query(Teacher).count(),
        "coordinators": db.query(Coordinator).count(),
        "submissions": db.query(Submission).count(),
        "programs": db.query(ProgramSubmission).count(),
        "report_pages": db.query(ReportPage).count(),
        "static_analyses": db.query(StaticAnalysis).count(),
        "agent_runs": db.query(AgentRun).count(),
        "agent_outputs": db.query(AgentOutput).count(),
        "viva_sessions": db.query(VivaSession).count(),
        "examiner_records": db.query(ExaminerRecord).count(),
        "teacher_overrides": db.query(TeacherOverride).count(),
        "appeals": db.query(Appeal).count(),
        "injection_attempts": db.query(InjectionAttempt).count(),
        "student_aggregates": db.query(StudentAggregate).count(),
        "class_analytics": db.query(ClassAnalytics).count(),
        "cohort_analytics": db.query(CohortAnalytics).count(),
        "problem_packs": db.query(ProblemPack).count(),
        "problem_pack_versions": db.query(ProblemPackVersion).count(),
        "lab_rounds": db.query(LabRound).count(),
        "classes": db.query(ClassGroup).count(),
        "audit_records": db.query(AuditRecord).count(),
        "test_runs": db.query(TestRun).count(),
    }


def clean_upload_files():
    uploads_dir = BASE_DIR / "uploads"
    deleted_files_count = 0
    if uploads_dir.exists():
        for item in uploads_dir.rglob("*"):
            if item.is_file() and not item.name.startswith("."):
                try:
                    item.unlink()
                    deleted_files_count += 1
                except Exception as e:
                    print(f"Warning: Failed to delete {item}: {e}")
    return deleted_files_count


def reset_application_data(auto_confirm: bool = False):
    db = SessionLocal()
    try:
        initial_counts = get_counts(db)

        print("\n========================================")
        print("APPLICATION DATA RESET — PRE-CHECK")
        print("========================================")
        print(f"Users Preserved:          {initial_counts['users']} (Students: {initial_counts['students']}, Teachers: {initial_counts['teachers']}, Coordinators: {initial_counts['coordinators']})")
        print(f"Submissions To Delete:     {initial_counts['submissions']}")
        print(f"Programs To Delete:        {initial_counts['programs']}")
        print(f"Report Pages To Delete:    {initial_counts['report_pages']}")
        print(f"Agent Runs To Delete:      {initial_counts['agent_runs']}")
        print(f"Agent Outputs To Delete:   {initial_counts['agent_outputs']}")
        print(f"Viva Sessions To Delete:   {initial_counts['viva_sessions']}")
        print(f"Teacher Overrides Delete:  {initial_counts['teacher_overrides']}")
        print(f"Problem Packs To Delete:   {initial_counts['problem_packs']}")
        print(f"Lab Rounds To Delete:      {initial_counts['lab_rounds']}")
        print(f"Classes To Delete:         {initial_counts['classes']}")
        print("========================================\n")

        if not auto_confirm:
            user_input = input("Type RESET to confirm deletion of all non-user application data: ").strip()
            if user_input != "RESET":
                print("Aborted. No data was deleted.")
                return False

        # Ordered Deletion respecting Foreign Keys
        db.query(AgentOutput).delete(synchronize_session=False)
        db.query(AgentRun).delete(synchronize_session=False)
        db.query(StaticAnalysis).delete(synchronize_session=False)
        db.query(ProgramSubmission).delete(synchronize_session=False)
        db.query(ReportPage).delete(synchronize_session=False)
        db.query(ExaminerRecord).delete(synchronize_session=False)
        db.query(VivaSession).delete(synchronize_session=False)
        db.query(TeacherOverride).delete(synchronize_session=False)
        db.query(Appeal).delete(synchronize_session=False)
        db.query(InjectionAttempt).delete(synchronize_session=False)
        db.query(StudentAggregate).delete(synchronize_session=False)
        db.query(Submission).delete(synchronize_session=False)
        db.query(LabRound).delete(synchronize_session=False)
        db.query(ProblemPackVersion).delete(synchronize_session=False)
        db.query(ProblemPack).delete(synchronize_session=False)
        db.query(ClassAnalytics).delete(synchronize_session=False)
        db.query(CohortAnalytics).delete(synchronize_session=False)
        db.query(ClassGroup).delete(synchronize_session=False)
        db.query(AuditRecord).delete(synchronize_session=False)
        db.query(CalibrationRun).delete(synchronize_session=False)
        db.query(TestRun).delete(synchronize_session=False)
        db.commit()

        deleted_files = clean_upload_files()

        final_counts = get_counts(db)

        print("\n========================================")
        print("APPLICATION DATA RESET — FINAL REPORT")
        print("========================================")
        print(f"Users Preserved:          {final_counts['users']}")
        print(f"Submissions Deleted:      {initial_counts['submissions']}")
        print(f"Programs Deleted:         {initial_counts['programs']}")
        print(f"Evaluations Deleted:      {initial_counts['agent_runs']}")
        print(f"Agent Outputs Deleted:    {initial_counts['agent_outputs']}")
        print(f"OCR Pages Deleted:        {initial_counts['report_pages']}")
        print(f"Viva Sessions Deleted:    {initial_counts['viva_sessions']}")
        print(f"Teacher Reviews Deleted:  {initial_counts['examiner_records']}")
        print(f"Problem Packs Deleted:    {initial_counts['problem_packs']}")
        print(f"Class Analytics Deleted:  {initial_counts['class_analytics'] + initial_counts['cohort_analytics']}")
        print(f"Uploaded Files Deleted:   {deleted_files}")
        print("----------------------------------------")
        print(f"Users Remaining:          {final_counts['users']}")
        print(f"Submissions Remaining:    {final_counts['submissions']}")
        print(f"Problem Packs Remaining:  {final_counts['problem_packs']}")
        print("Application data reset:   SUCCESS")
        print("========================================\n")
        return True
    except Exception as e:
        db.rollback()
        print(f"Error during application data reset: {e}")
        raise e
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Reset application data while preserving users.")
    parser.add_argument("--yes", "-y", action="store_true", help="Auto-confirm data reset without interactive prompt")
    args = parser.parse_args()
    reset_application_data(auto_confirm=args.yes)
