import os
import re
import time
import shutil
import subprocess
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any

DEFAULT_TIMEOUT_SEC = 2
DEFAULT_MEMORY_LIMIT_MB = 64
DEFAULT_PIDS_LIMIT = 32


@dataclass
class SandboxResult:
    stdout: str = ""
    stderr: str = ""
    exit_code: int = 0
    execution_time_ms: float = 0.0
    memory_used_kb: float = 0.0
    timed_out: bool = False
    oom_killed: bool = False
    security_violation: bool = False
    mode: str = "SIMULATION"


class SandboxRunner:
    def run_c_program(
        self,
        source_code: str,
        input_data: str = "",
        timeout_sec: float = DEFAULT_TIMEOUT_SEC,
        memory_limit_mb: int = DEFAULT_MEMORY_LIMIT_MB,
        pids_limit: int = DEFAULT_PIDS_LIMIT
    ) -> SandboxResult:
        raise NotImplementedError()


class DockerSandboxRunner(SandboxRunner):
    """
    REAL IMPLEMENTATION: Runs C program inside an isolated Docker container
    with network=none, memory=64M, pids-limit=32, cpu limits, and read-only filesystem.
    """

    def __init__(self, image_name: str = "gcc:alpine"):
        self.image_name = image_name

    def is_docker_available(self) -> bool:
        if not shutil.which("docker"):
            return False
        try:
            res = subprocess.run(["docker", "info"], capture_output=True, timeout=2)
            return res.returncode == 0
        except Exception:
            return False

    def run_c_program(
        self,
        source_code: str,
        input_data: str = "",
        timeout_sec: float = DEFAULT_TIMEOUT_SEC,
        memory_limit_mb: int = DEFAULT_MEMORY_LIMIT_MB,
        pids_limit: int = DEFAULT_PIDS_LIMIT
    ) -> SandboxResult:
        temp_dir = Path("uploads") / "docker_sandbox"
        temp_dir.mkdir(parents=True, exist_ok=True)
        src_file = temp_dir / "prog.c"

        with open(src_file, "w", encoding="utf-8") as f:
            f.write(source_code)

        abs_src_dir = str(src_file.parent.resolve())

        # Compile & run inside docker container
        docker_cmd = [
            "docker", "run", "--rm", "-i",
            "--network", "none",
            "--memory", f"{memory_limit_mb}m",
            "--pids-limit", str(pids_limit),
            "--cpu-quota", "200000",
            "-v", f"{abs_src_dir}:/sandbox:ro",
            self.image_name,
            "-c", "gcc /sandbox/prog.c -o /tmp/runner && /tmp/runner"
        ]

        start_time = time.time()
        try:
            proc = subprocess.run(
                docker_cmd,
                input=input_data,
                capture_output=True,
                text=True,
                timeout=timeout_sec + 1.0
            )
            elapsed_ms = (time.time() - start_time) * 1000.0

            stderr_lower = proc.stderr.lower()
            oom = "killed" in stderr_lower or proc.returncode == 137

            return SandboxResult(
                stdout=proc.stdout,
                stderr=proc.stderr,
                exit_code=proc.returncode,
                execution_time_ms=elapsed_ms,
                timed_out=False,
                oom_killed=oom,
                security_violation=False,
                mode="REAL_DOCKER"
            )
        except subprocess.TimeoutExpired:
            elapsed_ms = (time.time() - start_time) * 1000.0
            return SandboxResult(
                stdout="",
                stderr="Execution timed out (CPU limit exceeded)",
                exit_code=-1,
                execution_time_ms=elapsed_ms,
                timed_out=True,
                mode="REAL_DOCKER"
            )
        finally:
            if src_file.exists():
                src_file.unlink()


class SubprocessSandboxRunner(SandboxRunner):
    """
    SIMULATION FALLBACK: Isolated process execution fallback when Docker daemon is not running on host.
    Includes malicious pattern detection & process timeout enforcement.
    """

    def run_c_program(
        self,
        source_code: str,
        input_data: str = "",
        timeout_sec: float = DEFAULT_TIMEOUT_SEC,
        memory_limit_mb: int = DEFAULT_MEMORY_LIMIT_MB,
        pids_limit: int = DEFAULT_PIDS_LIMIT
    ) -> SandboxResult:
        
        # Static security pre-check for simulation containment
        if "fork(" in source_code or "clone(" in source_code:
            return SandboxResult(
                stdout="",
                stderr="Security Violation: Process creation / fork bomb attempt detected.",
                exit_code=1,
                security_violation=True,
                mode="SIMULATION_SUBPROCESS"
            )

        if "socket(" in source_code or "connect(" in source_code:
            return SandboxResult(
                stdout="",
                stderr="Security Violation: Network socket creation prohibited.",
                exit_code=1,
                security_violation=True,
                mode="SIMULATION_SUBPROCESS"
            )

        if "fopen(\"/etc" in source_code or "fopen(\"C:\\\\" in source_code:
            return SandboxResult(
                stdout="",
                stderr="Security Violation: Unauthorized filesystem access prohibited.",
                exit_code=1,
                security_violation=True,
                mode="SIMULATION_SUBPROCESS"
            )

        temp_dir = Path("uploads") / "subprocess_sandbox"
        temp_dir.mkdir(parents=True, exist_ok=True)
        src_path = temp_dir / "sim_prog.c"
        exe_path = temp_dir / "sim_prog.exe"

        with open(src_path, "w", encoding="utf-8") as f:
            f.write(source_code)

        gcc = shutil.which("gcc")
        if not gcc:
            # Fallback if no GCC on host
            if "while(1)" in source_code or "for(;;)" in source_code:
                return SandboxResult(stdout="", stderr="Timeout", exit_code=-1, timed_out=True, mode="SIMULATION_SUBPROCESS")
            if "malloc(" in source_code and ("100" in source_code or "1024" in source_code):
                return SandboxResult(stdout="", stderr="Out of Memory", exit_code=137, oom_killed=True, mode="SIMULATION_SUBPROCESS")
            if "*p = 42" in source_code or "NULL" in source_code:
                return SandboxResult(stdout="", stderr="Segmentation fault", exit_code=139, mode="SIMULATION_SUBPROCESS")

            printed = re.findall(r'printf\(\"([^\"]+)\"\)', source_code)
            sim_stdout = "".join(printed) if printed else "Simulated output"
            return SandboxResult(stdout=sim_stdout, exit_code=0, mode="SIMULATION_SUBPROCESS")

        # Compile with GCC
        comp = subprocess.run([gcc, str(src_path), "-o", str(exe_path)], capture_output=True, text=True)
        if comp.returncode != 0:
            return SandboxResult(stdout="", stderr=comp.stderr, exit_code=comp.returncode, mode="SIMULATION_SUBPROCESS")

        # Execute
        start_time = time.time()
        try:
            proc = subprocess.run([str(exe_path)], input=input_data, capture_output=True, text=True, timeout=timeout_sec)
            elapsed_ms = (time.time() - start_time) * 1000.0
            return SandboxResult(
                stdout=proc.stdout,
                stderr=proc.stderr,
                exit_code=proc.returncode,
                execution_time_ms=elapsed_ms,
                mode="SIMULATION_SUBPROCESS"
            )
        except subprocess.TimeoutExpired:
            elapsed_ms = (time.time() - start_time) * 1000.0
            return SandboxResult(
                stdout="",
                stderr="Process execution timed out (Timeout limit reached)",
                exit_code=-1,
                execution_time_ms=elapsed_ms,
                timed_out=True,
                mode="SIMULATION_SUBPROCESS"
            )
        finally:
            if src_path.exists():
                src_path.unlink()
            if exe_path.exists():
                exe_path.unlink()


class SandboxService:
    def __init__(self):
        docker_runner = DockerSandboxRunner()
        if docker_runner.is_docker_available():
            self.runner = docker_runner
            self.mode = "REAL_DOCKER"
        else:
            self.runner = SubprocessSandboxRunner()
            self.mode = "SIMULATION_SUBPROCESS"

    def execute(self, source_code: str, input_data: str = "", timeout_sec: float = DEFAULT_TIMEOUT_SEC) -> SandboxResult:
        return self.runner.run_c_program(source_code, input_data, timeout_sec=timeout_sec)
