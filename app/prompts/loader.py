from pathlib import Path
from typing import Dict

PROMPTS_DIR = Path(__file__).resolve().parent

PROMPT_FILE_MAP = {
    "COMMON_PREAMBLE": "common_preamble.txt",
    "P0": "p0_problem_pack.txt",
    "A1": "a1_standards.txt",
    "A2": "a2_logic.txt",
    "A3": "a3_ocr.txt",
    "A4": "a4_honesty.txt",
    "A5": "a5_concept_prober.txt",
    "A6": "a6_novelty.txt",
    "A7": "a7_capability.txt",
    "A8": "a8_viva.txt",
    "A9": "a9_student_report.txt",
    "A10": "a10_classroom.txt",
    "A11": "a11_cross_class.txt",
}


def load_raw_prompt_file(filename: str) -> str:
    filepath = PROMPTS_DIR / filename
    if not filepath.exists():
        raise FileNotFoundError(f"Prompt file {filename} not found in {PROMPTS_DIR}")
    return filepath.read_text(encoding="utf-8").strip()


def get_common_preamble() -> str:
    return load_raw_prompt_file("common_preamble.txt")


def get_agent_system_prompt(agent_key: str) -> str:
    filename = PROMPT_FILE_MAP.get(agent_key.upper())
    if not filename:
        raise ValueError(f"Unknown agent key: {agent_key}")

    raw_text = load_raw_prompt_file(filename)

    if "[COMMON PREAMBLE]" in raw_text:
        preamble = get_common_preamble()
        raw_text = raw_text.replace("[COMMON PREAMBLE]", preamble)

    return raw_text
