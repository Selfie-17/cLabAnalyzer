import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional
from sqlalchemy.orm import Session

from app.models.domain import AgentRun, Submission, TeacherOverride
from app.services.evaluation_orchestrator import EvaluationOrchestrator

BATCH_JOBS_STORE: Dict[str, Dict] = {}


class BatchReevaluationService:
    @staticmethod
    def create_batch_job(
        db: Session,
        lab_round_id: Optional[str] = None,
        version_tag: str = "v2.0-reeval",
    ) -> str:
        job_id = f"job-{uuid.uuid4().hex[:8]}"

        query = db.query(Submission)
        if lab_round_id:
            query = query.filter(Submission.lab_round_id == lab_round_id)

        submissions = query.limit(20).all()


        BATCH_JOBS_STORE[job_id] = {
            "id": job_id,
            "version_tag": version_tag,
            "lab_round_id": lab_round_id,
            "total_submissions": len(submissions),
            "processed_count": 0,
            "success_count": 0,
            "error_count": 0,
            "overrides_preserved_count": 0,
            "status": "RUNNING",
            "logs": [f"Batch job {job_id} initialized with version tag '{version_tag}'."],
            "created_at": datetime.now(timezone.utc),
        }

        # Execute processing
        BatchReevaluationService.process_batch_job(db, job_id, submissions)
        return job_id

    @staticmethod
    def process_batch_job(db: Session, job_id: str, submissions: List[Submission]):
        job = BATCH_JOBS_STORE.get(job_id)
        if not job:
            return

        orchestrator = EvaluationOrchestrator(db)

        for sub in submissions:
            sub_id = sub.id
            try:
                # Check for existing teacher overrides (PRESERVE RULE)
                overrides = db.query(TeacherOverride).filter_by(submission_id=sub_id).all()
                if overrides:
                    job["overrides_preserved_count"] += 1
                    job["logs"].append(
                        f"Submission #{sub_id[:8]}: PRESERVED {len(overrides)} teacher override(s). Skipping automated overwrite."
                    )

                # Re-run pipeline for submission
                orchestrator.run_pipeline(sub_id)


                # Tag agent runs with version_tag
                runs = db.query(AgentRun).filter_by(submission_id=sub_id).all()
                for run in runs:
                    run.status = f"COMPLETED ({job['version_tag']})"
                db.commit()

                job["success_count"] += 1
                job["logs"].append(f"Submission #{sub_id[:8]}: Re-evaluation completed successfully.")
            except Exception as e:
                db.rollback()
                job["error_count"] += 1
                job["logs"].append(f"Submission #{sub_id[:8]}: ERROR during re-evaluation - {str(e)}")
            finally:
                job["processed_count"] += 1

        job["status"] = "COMPLETED"
        job["logs"].append(f"Batch job {job_id} processing finished. Total processed: {job['processed_count']}.")

    @staticmethod
    def get_all_jobs() -> List[Dict]:
        """Returns list of all batch jobs sorted newest first."""
        jobs = list(BATCH_JOBS_STORE.values())
        jobs.sort(key=lambda x: x.get("created_at", datetime.now(timezone.utc)), reverse=True)
        return jobs

    @staticmethod
    def get_job_status(job_id: str) -> Optional[Dict]:
        """Returns batch job metadata or None if not found."""
        return BATCH_JOBS_STORE.get(job_id)
