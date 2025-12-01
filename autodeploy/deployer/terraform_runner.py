"""Terraform command runner."""

import subprocess
import json
import os
from pathlib import Path
from typing import Dict, Any, Tuple, Optional

from autodeploy.exceptions import (
    TerraformError,
    TerraformInitError,
    TerraformPlanError,
    TerraformApplyError,
)
from autodeploy.config import config


class TerraformRunner:
    """Run Terraform commands."""
    
    def __init__(self, work_dir: Path):
        """
        Initialize the Terraform runner.
        
        Args:
            work_dir: Working directory containing Terraform files
        """
        self.work_dir = Path(work_dir)
    
    def init(self) -> str:
        """
        Run terraform init.
        
        Returns:
            Command output
        """
        return_code, stdout, stderr = self._run_command(["terraform", "init", "-input=false"])
        
        if return_code != 0:
            raise TerraformInitError(
                "Terraform init failed",
                details={"stdout": stdout, "stderr": stderr}
            )
        
        return stdout
    
    def plan(self, out_file: Optional[str] = None) -> str:
        """
        Run terraform plan.
        
        Args:
            out_file: Optional file to save the plan
            
        Returns:
            Command output
        """
        cmd = ["terraform", "plan", "-input=false"]
        
        if out_file:
            cmd.extend(["-out", out_file])
        
        return_code, stdout, stderr = self._run_command(cmd)
        
        if return_code != 0:
            raise TerraformPlanError(
                "Terraform plan failed",
                details={"stdout": stdout, "stderr": stderr}
            )
        
        return stdout
    
    def apply(self, plan_file: Optional[str] = None) -> str:
        """
        Run terraform apply.
        
        Args:
            plan_file: Optional plan file to apply
            
        Returns:
            Command output
        """
        cmd = ["terraform", "apply", "-auto-approve", "-input=false"]
        
        if plan_file:
            cmd.append(plan_file)
        
        return_code, stdout, stderr = self._run_command(
            cmd,
            timeout=config.deployment.terraform_timeout
        )
        
        if return_code != 0:
            raise TerraformApplyError(
                "Terraform apply failed",
                details={"stdout": stdout, "stderr": stderr}
            )
        
        return stdout
    
    def destroy(self) -> str:
        """
        Run terraform destroy.
        
        Returns:
            Command output
        """
        return_code, stdout, stderr = self._run_command(
            ["terraform", "destroy", "-auto-approve", "-input=false"],
            timeout=config.deployment.terraform_timeout
        )
        
        if return_code != 0:
            raise TerraformError(
                "Terraform destroy failed",
                details={"stdout": stdout, "stderr": stderr}
            )
        
        return stdout
    
    def output(self) -> Dict[str, Any]:
        """
        Get terraform outputs.
        
        Returns:
            Dictionary of outputs
        """
        return_code, stdout, stderr = self._run_command(
            ["terraform", "output", "-json"]
        )
        
        if return_code != 0:
            raise TerraformError(
                "Failed to get Terraform outputs",
                details={"stdout": stdout, "stderr": stderr}
            )
        
        try:
            return json.loads(stdout)
        except json.JSONDecodeError:
            return {}
    
    def state_list(self) -> list:
        """
        List resources in the state.
        
        Returns:
            List of resource addresses
        """
        return_code, stdout, stderr = self._run_command(
            ["terraform", "state", "list"]
        )
        
        if return_code != 0:
            return []
        
        return [line.strip() for line in stdout.splitlines() if line.strip()]
    
    def _run_command(
        self,
        cmd: list,
        timeout: Optional[int] = None
    ) -> Tuple[int, str, str]:
        """
        Run a command and capture output.
        
        Args:
            cmd: Command to run
            timeout: Optional timeout in seconds
            
        Returns:
            Tuple of (return_code, stdout, stderr)
        """        
        # Build environment with cloud credentials from config/os.environ
        env = os.environ.copy()
        
        # AWS credentials
        if config.cloud.aws_access_key:
            env["AWS_ACCESS_KEY_ID"] = config.cloud.aws_access_key
        if config.cloud.aws_secret_key:
            env["AWS_SECRET_ACCESS_KEY"] = config.cloud.aws_secret_key
        
        # GCP credentials (for future use)
        if config.cloud.gcp_credentials:
            env["GOOGLE_APPLICATION_CREDENTIALS"] = config.cloud.gcp_credentials
        if config.cloud.gcp_project:
            env["GOOGLE_PROJECT"] = config.cloud.gcp_project
        
        # Azure credentials (for future use)
        if config.cloud.azure_subscription:
            env["ARM_SUBSCRIPTION_ID"] = config.cloud.azure_subscription
        
        try:
            result = subprocess.run(
                cmd,
                cwd=str(self.work_dir),
                capture_output=True,
                text=True,
                timeout=timeout or 300,
                env=env,
            )
            
            return result.returncode, result.stdout, result.stderr
            
        except subprocess.TimeoutExpired as e:
            raise TerraformError(
                f"Terraform command timed out after {timeout}s",
                details={"command": " ".join(cmd)}
            )
        except FileNotFoundError:
            raise TerraformError(
                "Terraform not found. Please install Terraform.",
                details={"command": " ".join(cmd)}
            )

