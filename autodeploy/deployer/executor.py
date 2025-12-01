"""Main deployment executor."""

from pathlib import Path
from typing import Dict, Any, Optional, Callable

from autodeploy.deployer.terraform_runner import TerraformRunner
from autodeploy.deployer.health_checker import HealthChecker
from autodeploy.config import config
from autodeploy.exceptions import DeploymentError


class Deployer:
    """Execute deployment operations."""
    
    def __init__(self, work_dir: Path):
        """
        Initialize the deployer.
        
        Args:
            work_dir: Working directory containing Terraform files
        """
        self.work_dir = Path(work_dir)
        self.tf = TerraformRunner(work_dir)
        self.health_checker = HealthChecker()
    
    def deploy(self, repo_url: str, on_log: Optional[Callable[[str], None]] = None) -> Dict[str, Any]:
        """
        Execute the deployment.
        
        Args:
            repo_url: URL of the repository to deploy
            on_log: Optional callback for log messages
            
        Returns:
            Dictionary with deployment results
        """
        def log(message: str):
            if on_log:
                on_log(message)
        
        try:
            # Set the repo URL in tfvars
            self._update_tfvars(repo_url)
            
            # Initialize Terraform
            log("Initializing Terraform...")
            self.tf.init()
            
            # Plan
            log("Creating execution plan...")
            plan_output = self.tf.plan()
            
            # Apply
            log("Applying infrastructure changes...")
            apply_output = self.tf.apply()
            
            # Get outputs
            log("Retrieving outputs...")
            outputs = self.tf.output()
            
            public_ip = outputs.get("public_ip", {}).get("value")
            app_url = outputs.get("app_url", {}).get("value")
            instance_id = outputs.get("instance_id", {}).get("value")
            function_url = outputs.get("function_url", {}).get("value")  # For Lambda
            
            return {
                "public_ip": public_ip,
                "app_url": app_url,
                "instance_id": instance_id,
                "function_url": function_url,
                "outputs": outputs,
                "status": "success",
            }
            
        except Exception as e:
            # Preserve error details from Terraform exceptions
            details = {"work_dir": str(self.work_dir)}
            if hasattr(e, 'details') and e.details:
                details.update(e.details)
            raise DeploymentError(
                f"Deployment failed: {str(e)}",
                details=details
            )
    
    def destroy(self, on_log: Optional[Callable[[str], None]] = None) -> bool:
        """
        Destroy the deployed infrastructure.
        
        Args:
            on_log: Optional callback for log messages
            
        Returns:
            True if successful
        """
        def log(message: str):
            if on_log:
                on_log(message)
        
        try:
            log("Destroying infrastructure...")
            self.tf.destroy()
            log("Infrastructure destroyed successfully")
            return True
        except Exception as e:
            log(f"Failed to destroy infrastructure: {e}")
            return False
    
    def _update_tfvars(self, repo_url: str):
        """Update terraform.tfvars with the repository URL."""
        tfvars_path = self.work_dir / "terraform.tfvars"
        
        if tfvars_path.exists():
            content = tfvars_path.read_text()
            
            # Check if repo_url is already in the file
            if "repo_url" not in content:
                content += f'\nrepo_url = "{repo_url}"\n'
            else:
                # Update existing repo_url
                import re
                content = re.sub(
                    r'repo_url\s*=\s*"[^"]*"',
                    f'repo_url = "{repo_url}"',
                    content
                )
            
            tfvars_path.write_text(content)
        else:
            # Create new tfvars file
            tfvars_path.write_text(f'repo_url = "{repo_url}"\n')

