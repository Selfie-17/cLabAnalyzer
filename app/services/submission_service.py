import os
import shutil
from pathlib import Path
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional, Tuple
from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.models.domain import Submission, ProgramSubmission, ReportPage, SubmissionStatus, Student, LabRound

UPLOAD_BASE_DIR = Path("uploads") / "submissions"
UPLOAD_BASE_DIR.mkdir(parents=True, exist_ok=True)


def validate_and_process_submission(
    db: Session,
    student_id: str,
    lab_round_id: str,
    c_files: List[Tuple[int, UploadFile]],  # (program_number, upload_file)
    report_files: List[Tuple[int, UploadFile, Optional[int]]] # (page_number, upload_file, mapped_program)
) -> Tuple[Submission, Dict[str, Any]]:
    
    anomalies = []
    processed_programs = []
    processed_pages = []

    # Check for missing/duplicate/wrong programs
    submitted_prog_nums = [prog_num for prog_num, _ in c_files]
    
    # 1. Duplicate Program Check
    seen_progs = set()
    for prog_num in submitted_prog_nums:
        if prog_num in seen_progs:
            anomalies.append({"type": "duplicate_program", "program_number": prog_num, "message": f"Duplicate upload detected for Program {prog_num}"})
        seen_progs.add(prog_num)

    # 2. Wrong Program Number Check (Outside 1-11 range)
    for prog_num in submitted_prog_nums:
        if prog_num < 1 or prog_num > 11:
            anomalies.append({"type": "wrong_program", "program_number": prog_num, "message": f"Program number {prog_num} is outside valid 1-11 range"})

    # 3. Missing Program Check (Expecting 1 to max submitted or standard 1..11)
    expected_count = 11
    for expected in range(1, expected_count + 1):
        if expected not in seen_progs:
            anomalies.append({"type": "missing_program", "program_number": expected, "message": f"Expected Program {expected} was not submitted"})

    # Create DB Submission
    submission = Submission(
        student_id=student_id,
        lab_round_id=lab_round_id,
        submitted_at=datetime.now(timezone.utc),
        status=SubmissionStatus.QUEUED
    )
    db.add(submission)
    db.commit()
    db.refresh(submission)

    # Create submission upload directory
    sub_dir = UPLOAD_BASE_DIR / submission.id
    sub_dir.mkdir(parents=True, exist_ok=True)

    # Process C Source Files
    for prog_num, upload_file in c_files:
        filename = upload_file.filename or f"program_{prog_num}.c"
        if not filename.endswith(".c"):
            anomalies.append({"type": "wrong_file", "filename": filename, "message": f"File '{filename}' does not have .c extension"})

        # Read source content
        content_bytes = upload_file.file.read()
        try:
            source_code = content_bytes.decode("utf-8")
        except UnicodeDecodeError:
            source_code = content_bytes.decode("latin-1", errors="replace")
            anomalies.append({"type": "wrong_file", "filename": filename, "message": f"File '{filename}' contains non-UTF8 binary characters"})

        # Save to disk
        file_path = sub_dir / f"p{prog_num}_{filename}"
        with open(file_path, "wb") as f:
            f.write(content_bytes)

        prog_sub = ProgramSubmission(
            submission_id=submission.id,
            program_number=prog_num,
            source_code=source_code,
            filename=filename
        )
        db.add(prog_sub)
        processed_programs.append(prog_sub)

    # Process Report Images
    for page_num, upload_file, mapped_prog in report_files:
        filename = upload_file.filename or f"page_{page_num}.jpg"
        ext = os.path.splitext(filename)[1].lower()
        if ext not in [".png", ".jpg", ".jpeg", ".pdf"]:
            anomalies.append({"type": "wrong_file", "filename": filename, "message": f"Report file '{filename}' has unsupported format"})

        if mapped_prog is None:
            anomalies.append({"type": "unmapped_page", "page_number": page_num, "message": f"Report page {page_num} is unmapped to any program"})

        img_path = sub_dir / f"page_{page_num}{ext}"
        content_bytes = upload_file.file.read()
        with open(img_path, "wb") as f:
            f.write(content_bytes)

        rep_page = ReportPage(
            submission_id=submission.id,
            page_number=page_num,
            image_path=str(img_path).replace("\\", "/"),
            mapped_program_number=mapped_prog
        )
        db.add(rep_page)
        processed_pages.append(rep_page)

    db.commit()
    db.refresh(submission)

    summary = {
        "submission_id": submission.id,
        "program_count": len(processed_programs),
        "page_count": len(processed_pages),
        "anomalies": anomalies
    }

    return submission, summary
