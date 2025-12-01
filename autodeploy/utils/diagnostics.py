"""Deployment diagnostics for troubleshooting failed deployments."""

import subprocess
import os
from typing import Dict, Optional, List
from dataclasses import dataclass
from autodeploy.utils.logger import logger


@dataclass
class DiagnosticResult:
    """Result of a diagnostic check."""
    check_name: str
    passed: bool
    message: str
    details: Optional[str] = None


class RemoteDiagnostics:
    """Run diagnostic checks on deployed instances via SSH."""
    
    def __init__(self, host: str, user: str = "ubuntu", key_path: str = "~/.ssh/id_rsa"):
        self.host = host
        self.user = user
        self.key_path = os.path.expanduser(key_path)
    
    def _ssh_cmd(self, command: str, timeout: int = 30) -> tuple:
        """Run a command via SSH and return (success, output)."""
        try:
            result = subprocess.run(
                [
                    "ssh",
                    "-o", "StrictHostKeyChecking=no",
                    "-o", "ConnectTimeout=10",
                    "-o", "BatchMode=yes",
                    "-i", self.key_path,
                    f"{self.user}@{self.host}",
                    command
                ],
                capture_output=True,
                text=True,
                timeout=timeout
            )
            return result.returncode == 0, result.stdout + result.stderr
        except subprocess.TimeoutExpired:
            return False, "SSH command timed out"
        except Exception as e:
            return False, str(e)
    
    def check_ssh_connectivity(self) -> DiagnosticResult:
        """Check if SSH connection works."""
        success, output = self._ssh_cmd("echo 'SSH OK'")
        return DiagnosticResult(
            check_name="SSH Connectivity",
            passed=success,
            message="SSH connection successful" if success else "Cannot connect via SSH",
            details=output if not success else None
        )
    
    def check_docker_running(self) -> DiagnosticResult:
        """Check if Docker daemon is running."""
        success, output = self._ssh_cmd("sudo systemctl is-active docker")
        is_active = "active" in output.lower()
        return DiagnosticResult(
            check_name="Docker Daemon",
            passed=is_active,
            message="Docker is running" if is_active else "Docker is not running",
            details=output
        )
    
    def check_containers(self) -> DiagnosticResult:
        """Check Docker container status."""
        success, output = self._ssh_cmd("sudo docker ps -a --format '{{.Names}}: {{.Status}}'")
        
        if not success:
            return DiagnosticResult(
                check_name="Container Status",
                passed=False,
                message="Cannot check containers",
                details=output
            )
        
        if not output.strip():
            return DiagnosticResult(
                check_name="Container Status",
                passed=False,
                message="No containers found",
                details="Docker containers have not been started"
            )
        
        # Check for unhealthy/restarting containers
        lines = output.strip().split('\n')
        issues = []
        for line in lines:
            if 'Restarting' in line or 'Exited' in line:
                issues.append(line)
        
        if issues:
            return DiagnosticResult(
                check_name="Container Status",
                passed=False,
                message=f"{len(issues)} container(s) have issues",
                details='\n'.join(issues)
            )
        
        return DiagnosticResult(
            check_name="Container Status",
            passed=True,
            message=f"All {len(lines)} containers running",
            details=output
        )
    
    def check_container_logs(self, container_name: str = None, tail: int = 30) -> DiagnosticResult:
        """Get container logs for debugging."""
        if container_name:
            cmd = f"sudo docker logs {container_name} --tail {tail} 2>&1"
        else:
            cmd = f"cd /opt/app && sudo docker compose logs --tail {tail} 2>&1"
        
        success, output = self._ssh_cmd(cmd, timeout=60)
        
        # Check for common errors in logs
        error_indicators = ['error', 'Error', 'ERROR', 'failed', 'Failed', 'FAILED', 'exception', 'Exception']
        has_errors = any(indicator in output for indicator in error_indicators)
        
        return DiagnosticResult(
            check_name="Container Logs",
            passed=not has_errors,
            message="Errors found in logs" if has_errors else "No obvious errors in logs",
            details=output
        )
    
    def check_app_directory(self) -> DiagnosticResult:
        """Check if application files exist."""
        success, output = self._ssh_cmd("ls -la /opt/app 2>&1")
        
        if not success or "No such file" in output:
            return DiagnosticResult(
                check_name="App Directory",
                passed=False,
                message="Application directory does not exist",
                details=output
            )
        
        # Check for docker-compose.yml
        has_compose = "docker-compose" in output.lower() or ".yml" in output.lower()
        
        return DiagnosticResult(
            check_name="App Directory",
            passed=has_compose,
            message="App files present" if has_compose else "docker-compose.yml not found",
            details=output
        )
    
    def check_cloud_init(self) -> DiagnosticResult:
        """Check cloud-init status."""
        success, output = self._ssh_cmd("cloud-init status 2>&1")
        
        if "done" in output.lower():
            return DiagnosticResult(
                check_name="Cloud Init",
                passed=True,
                message="Cloud-init completed successfully",
                details=output
            )
        elif "error" in output.lower():
            # Get more details
            _, log_output = self._ssh_cmd("sudo tail -50 /var/log/cloud-init-output.log 2>&1")
            return DiagnosticResult(
                check_name="Cloud Init",
                passed=False,
                message="Cloud-init encountered errors",
                details=log_output
            )
        else:
            return DiagnosticResult(
                check_name="Cloud Init",
                passed=False,
                message=f"Cloud-init status: {output.strip()}",
                details=output
            )
    
    def check_ports(self, ports: List[int]) -> DiagnosticResult:
        """Check if expected ports are listening."""
        success, output = self._ssh_cmd("sudo netstat -tlnp 2>/dev/null || sudo ss -tlnp")
        
        listening_ports = []
        for port in ports:
            if f":{port}" in output:
                listening_ports.append(port)
        
        missing = set(ports) - set(listening_ports)
        
        if missing:
            return DiagnosticResult(
                check_name="Port Status",
                passed=False,
                message=f"Ports not listening: {missing}",
                details=output
            )
        
        return DiagnosticResult(
            check_name="Port Status",
            passed=True,
            message=f"All expected ports listening: {ports}",
            details=None
        )
    
    def run_full_diagnostics(self, expected_ports: List[int] = None) -> Dict[str, DiagnosticResult]:
        """Run all diagnostic checks and return results."""
        logger.info(f"Running diagnostics on {self.host}...")
        
        results = {}
        
        # SSH connectivity must pass first
        results["ssh"] = self.check_ssh_connectivity()
        if not results["ssh"].passed:
            logger.error("Cannot connect via SSH - skipping remaining checks")
            return results
        
        # Run all other checks
        results["cloud_init"] = self.check_cloud_init()
        results["docker"] = self.check_docker_running()
        results["app_dir"] = self.check_app_directory()
        results["containers"] = self.check_containers()
        results["logs"] = self.check_container_logs()
        
        if expected_ports:
            results["ports"] = self.check_ports(expected_ports)
        
        # Summary
        passed = sum(1 for r in results.values() if r.passed)
        total = len(results)
        logger.info(f"Diagnostics complete: {passed}/{total} checks passed")
        
        # Log failures
        for name, result in results.items():
            if not result.passed:
                logger.warning(f"FAILED: {result.check_name} - {result.message}")
                if result.details:
                    logger.debug(f"Details: {result.details[:500]}")
        
        return results
    
    def get_suggested_fixes(self, results: Dict[str, DiagnosticResult]) -> List[str]:
        """Analyze diagnostic results and suggest fixes."""
        suggestions = []
        
        if not results.get("ssh", DiagnosticResult("", False, "")).passed:
            suggestions.append("Check that your SSH key is correct and the instance security group allows SSH (port 22)")
        
        if not results.get("cloud_init", DiagnosticResult("", True, "")).passed:
            suggestions.append("Cloud-init failed - check /var/log/cloud-init-output.log on the instance")
        
        if not results.get("docker", DiagnosticResult("", True, "")).passed:
            suggestions.append("Docker is not running - try: sudo systemctl start docker")
        
        if not results.get("app_dir", DiagnosticResult("", True, "")).passed:
            suggestions.append("Application files not deployed - check file provisioner in Terraform")
        
        if not results.get("containers", DiagnosticResult("", True, "")).passed:
            container_result = results.get("containers")
            if container_result and "No containers" in container_result.message:
                suggestions.append("Run: cd /opt/app && sudo docker compose up -d --build")
            elif container_result and "Restarting" in str(container_result.details):
                suggestions.append("Containers are crash-looping - check logs: sudo docker compose logs")
        
        return suggestions


def diagnose_deployment(host: str, ports: List[int] = None, key_path: str = "~/.ssh/id_rsa") -> dict:
    """
    Convenience function to diagnose a deployment.
    
    Args:
        host: IP address or hostname
        ports: List of ports that should be listening
        key_path: Path to SSH private key
        
    Returns:
        Dict with 'results', 'suggestions', and 'summary'
    """
    diag = RemoteDiagnostics(host, key_path=key_path)
    results = diag.run_full_diagnostics(expected_ports=ports)
    suggestions = diag.get_suggested_fixes(results)
    
    passed = sum(1 for r in results.values() if r.passed)
    total = len(results)
    
    return {
        "results": {k: {"passed": v.passed, "message": v.message} for k, v in results.items()},
        "suggestions": suggestions,
        "summary": f"{passed}/{total} checks passed",
        "healthy": passed == total
    }

