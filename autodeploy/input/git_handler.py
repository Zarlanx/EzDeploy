"""Git repository handler."""

import os
from pathlib import Path
from typing import Optional

from git import Repo, GitCommandError

from autodeploy.exceptions import GitCloneError


class GitHandler:
    """Handle Git repository operations."""
    
    def clone(self, repo_url: str, destination: Path, branch: Optional[str] = None) -> Path:
        """
        Clone a Git repository.
        
        Args:
            repo_url: URL of the repository to clone
            destination: Directory to clone into
            branch: Optional branch to checkout
            
        Returns:
            Path to the cloned repository
        """
        # Ensure destination directory exists
        destination.mkdir(parents=True, exist_ok=True)
        
        try:
            # Clone the repository
            clone_args = {"depth": 1}  # Shallow clone for speed
            
            if branch:
                clone_args["branch"] = branch
            
            repo = Repo.clone_from(repo_url, str(destination), **clone_args)
            
            return destination
            
        except GitCommandError as e:
            raise GitCloneError(
                f"Failed to clone repository: {repo_url}",
                details={"error": str(e), "url": repo_url}
            )
        except Exception as e:
            raise GitCloneError(
                f"Unexpected error cloning repository: {repo_url}",
                details={"error": str(e), "url": repo_url}
            )
    
    def get_repo_name(self, repo_url: str) -> str:
        """Extract repository name from URL."""
        # Remove trailing .git if present
        url = repo_url.rstrip("/")
        if url.endswith(".git"):
            url = url[:-4]
        
        # Get the last part of the URL
        name = url.split("/")[-1]
        
        return name
    
    def validate_url(self, repo_url: str) -> bool:
        """Validate a Git repository URL."""
        # Basic validation
        if not repo_url:
            return False
        
        # Check for common Git URL patterns
        valid_patterns = [
            "https://github.com/",
            "https://gitlab.com/",
            "https://bitbucket.org/",
            "git@github.com:",
            "git@gitlab.com:",
            "git@bitbucket.org:",
        ]
        
        return any(repo_url.startswith(pattern) for pattern in valid_patterns)

