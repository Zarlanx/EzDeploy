"""Environment variable detector."""

import re
from pathlib import Path
from typing import List

from autodeploy.models.analysis import EnvironmentVariable


class EnvDetector:
    """Detect required environment variables from repository."""
    
    # Patterns that indicate sensitive data
    SENSITIVE_PATTERNS = [
        "password", "secret", "key", "token", "credential",
        "api_key", "apikey", "private", "auth", "jwt"
    ]
    
    def detect(self, repo_path: str) -> List[EnvironmentVariable]:
        """
        Detect environment variables required by the application.
        
        Args:
            repo_path: Path to the repository
            
        Returns:
            List of EnvironmentVariable objects
        """
        path = Path(repo_path)
        env_vars = {}
        
        # Check .env.example and .env.sample
        for env_file in [".env.example", ".env.sample", ".env.template"]:
            env_path = path / env_file
            if env_path.exists():
                self._parse_env_file(env_path, env_vars)
        
        # Check .env (but don't use values, just names)
        env_path = path / ".env"
        if env_path.exists():
            self._parse_env_file(env_path, env_vars, include_values=False)
        
        # Scan source files for env var usage
        self._scan_source_files(path, env_vars)
        
        return list(env_vars.values())
    
    def _parse_env_file(self, env_path: Path, env_vars: dict, include_values: bool = True):
        """Parse an environment file."""
        try:
            content = env_path.read_text()
            
            for line in content.splitlines():
                line = line.strip()
                
                # Skip comments and empty lines
                if not line or line.startswith("#"):
                    continue
                
                # Parse KEY=VALUE
                if "=" in line:
                    parts = line.split("=", 1)
                    name = parts[0].strip()
                    value = parts[1].strip() if len(parts) > 1 else ""
                    
                    # Remove quotes
                    if value.startswith('"') and value.endswith('"'):
                        value = value[1:-1]
                    elif value.startswith("'") and value.endswith("'"):
                        value = value[1:-1]
                    
                    # Check if sensitive
                    is_secret = any(
                        pattern in name.lower()
                        for pattern in self.SENSITIVE_PATTERNS
                    )
                    
                    # Only add if not already present
                    if name not in env_vars:
                        env_vars[name] = EnvironmentVariable(
                            name=name,
                            required=True,
                            default=value if include_values and value else None,
                            is_secret=is_secret,
                        )
        except (IOError, UnicodeDecodeError):
            pass
    
    def _scan_source_files(self, path: Path, env_vars: dict):
        """Scan source files for environment variable usage."""
        # Patterns for env var access
        patterns = [
            r'os\.environ\.get\s*\(\s*["\'](\w+)["\']',  # Python
            r'os\.environ\s*\[\s*["\'](\w+)["\']',        # Python
            r'os\.getenv\s*\(\s*["\'](\w+)["\']',         # Python
            r'process\.env\.(\w+)',                        # Node.js
            r'env\s*\(\s*["\'](\w+)["\']',                # Various
            r'ENV\s*\[\s*["\'](\w+)["\']',                # Ruby
            r'getenv\s*\(\s*["\'](\w+)["\']',             # PHP/C
        ]
        
        # File extensions to scan
        extensions = ["*.py", "*.js", "*.ts", "*.rb", "*.php", "*.go", "*.rs"]
        
        for ext in extensions:
            for file_path in path.glob(f"**/{ext}"):
                # Skip common non-source directories
                if any(x in str(file_path) for x in ["node_modules", "venv", ".git", "__pycache__", "vendor"]):
                    continue
                
                try:
                    content = file_path.read_text()
                    
                    for pattern in patterns:
                        matches = re.findall(pattern, content)
                        for match in matches:
                            name = match
                            
                            # Skip common non-configurable vars
                            if name in ["PATH", "HOME", "USER", "PWD", "SHELL"]:
                                continue
                            
                            if name not in env_vars:
                                is_secret = any(
                                    pattern in name.lower()
                                    for pattern in self.SENSITIVE_PATTERNS
                                )
                                
                                env_vars[name] = EnvironmentVariable(
                                    name=name,
                                    required=False,  # Found in code, not env file
                                    is_secret=is_secret,
                                )
                except (IOError, UnicodeDecodeError):
                    continue

