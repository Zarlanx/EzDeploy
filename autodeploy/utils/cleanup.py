"""Resource cleanup utilities."""

import shutil
from pathlib import Path
from typing import Optional

from autodeploy.deployer.terraform_runner import TerraformRunner
from autodeploy.utils.logger import logger


class ResourceCleaner:
    """Clean up resources after deployment failure or completion."""
    
    def __init__(self, work_dir: Path):
        self.work_dir = Path(work_dir)
        self.tf = TerraformRunner(work_dir) if work_dir.exists() else None
    
    def cleanup_terraform_state(self):
        """Remove local Terraform state files."""
        state_files = [
            ".terraform",
            ".terraform.lock.hcl",
            "terraform.tfstate",
            "terraform.tfstate.backup",
        ]
        
        for file in state_files:
            path = self.work_dir / file
            if path.exists():
                if path.is_dir():
                    shutil.rmtree(path)
                else:
                    path.unlink()
                logger.debug(f"Removed: {path}")
    
    def destroy_infrastructure(self, region: str = "us-east-1") -> bool:
        """Destroy provisioned infrastructure."""
        if not self.tf:
            return False
        
        logger.info("Destroying infrastructure")
        
        try:
            self.tf.destroy()
            logger.info("Infrastructure destroyed successfully")
            return True
        except Exception as e:
            logger.error(f"Failed to destroy via Terraform: {e}")
            logger.info("Attempting AWS CLI cleanup as fallback...")
            
            # Fallback to AWS CLI cleanup for orphaned resources
            try:
                from autodeploy.utils.aws_cleanup import AWSResourceCleaner
                cleaner = AWSResourceCleaner(region=region)
                result = cleaner.full_cleanup()
                logger.info(f"AWS cleanup: {result}")
                return result.get("vpcs_cleaned", 0) > 0
            except Exception as cleanup_error:
                logger.error(f"AWS CLI cleanup also failed: {cleanup_error}")
                return False
    
    def cleanup_work_dir(self):
        """Remove entire work directory."""
        if self.work_dir.exists():
            shutil.rmtree(self.work_dir)
            logger.info(f"Removed work directory: {self.work_dir}")
    
    def full_cleanup(self, destroy: bool = True):
        """Perform full cleanup."""
        if destroy and self.tf:
            self.destroy_infrastructure()
        self.cleanup_work_dir()


class DeploymentRollback:
    """Handle deployment rollbacks."""
    
    def __init__(self, work_dir: Path):
        self.work_dir = Path(work_dir)
        self.cleaner = ResourceCleaner(work_dir)
        self.checkpoints = []
    
    def save_checkpoint(self, name: str, data: dict):
        """Save a rollback checkpoint."""
        self.checkpoints.append({
            "name": name,
            "data": data
        })
        logger.debug(f"Checkpoint saved: {name}")
    
    def rollback_to(self, checkpoint_name: str):
        """Rollback to a specific checkpoint."""
        logger.info(f"Rolling back to: {checkpoint_name}")
        
        # Find checkpoint
        checkpoint_idx = None
        for i, cp in enumerate(self.checkpoints):
            if cp["name"] == checkpoint_name:
                checkpoint_idx = i
                break
        
        if checkpoint_idx is None:
            raise ValueError(f"Checkpoint not found: {checkpoint_name}")
        
        # Execute rollback steps in reverse
        for cp in reversed(self.checkpoints[checkpoint_idx + 1:]):
            self._execute_rollback_step(cp)
    
    def rollback_all(self):
        """Rollback all changes."""
        logger.info("Rolling back all changes")
        self.cleaner.full_cleanup(destroy=True)
    
    def _execute_rollback_step(self, checkpoint: dict):
        """Execute a single rollback step."""
        name = checkpoint["name"]
        data = checkpoint["data"]
        
        if name == "terraform_applied":
            self.cleaner.destroy_infrastructure()
        elif name == "repo_cloned":
            repo_path = data.get("repo_path")
            if repo_path and Path(repo_path).exists():
                shutil.rmtree(repo_path)
        
        logger.info(f"Rolled back: {name}")

