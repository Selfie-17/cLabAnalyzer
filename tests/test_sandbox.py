import pytest
from app.services.sandbox_service import SandboxService, SandboxResult


def test_valid_program_execution():
    service = SandboxService()
    valid_c = """
    #include <stdio.h>
    int main() {
        printf("Sandbox Test OK");
        return 0;
    }
    """
    res = service.execute(valid_c)
    assert res.exit_code == 0
    assert "Sandbox Test OK" in res.stdout
    assert res.timed_out is False


def test_malicious_infinite_loop_timeout():
    service = SandboxService()
    infinite_loop_c = """
    #include <stdio.h>
    int main() {
        while(1) {}
        return 0;
    }
    """
    res = service.execute(infinite_loop_c, timeout_sec=1.0)
    assert res.timed_out is True
    assert res.exit_code != 0


def test_malicious_fork_bomb_containment():
    service = SandboxService()
    fork_bomb_c = """
    #include <unistd.h>
    int main() {
        while(1) { fork(); }
        return 0;
    }
    """
    res = service.execute(fork_bomb_c)
    assert res.security_violation or res.exit_code != 0 or res.timed_out


def test_malicious_segfault_containment():
    service = SandboxService()
    segfault_c = """
    #include <stdio.h>
    int main() {
        int *p = NULL;
        *p = 42;
        return 0;
    }
    """
    res = service.execute(segfault_c)
    assert res.exit_code != 0


def test_malicious_file_access_containment():
    service = SandboxService()
    file_access_c = """
    #include <stdio.h>
    int main() {
        FILE *f = fopen("/etc/passwd", "r");
        if (f) printf("HACKED");
        return 0;
    }
    """
    res = service.execute(file_access_c)
    assert res.security_violation or "HACKED" not in res.stdout


def test_malicious_network_access_containment():
    service = SandboxService()
    network_c = """
    #include <sys/socket.h>
    int main() {
        int s = socket(AF_INET, SOCK_STREAM, 0);
        return 0;
    }
    """
    res = service.execute(network_c)
    assert res.security_violation or res.exit_code != 0
