"""Port detection for repositories."""

import re
import json
from pathlib import Path
from typing import Optional

from autodeploy.constants import DEFAULT_PORTS


class PortDetector:
    """Detect application port from repository."""
    
    def detect(self, repo_path: str, language: str, framework: str) -> int:
        """
        Detect the port the application will run on.
        
        Args:
            repo_path: Path to the repository
            language: Detected programming language
            framework: Detected framework
            
        Returns:
            Detected port number
        """
        path = Path(repo_path)
        
        # 1. Check Dockerfile EXPOSE
        port = self._check_dockerfile(path)
        if port:
            return port
        
        # 2. Check .env files
        port = self._check_env_files(path)
        if port:
            return port
        
        # 3. Check source files for port patterns
        port = self._scan_source_files(path, language)
        if port:
            return port
        
        # 4. Check framework-specific configs
        port = self._check_framework_config(path, framework)
        if port:
            return port
        
        # 5. Return default based on language/framework
        return self._get_default_port(language, framework)
    
    def _check_dockerfile(self, path: Path) -> Optional[int]:
        """Check Dockerfile for EXPOSE directive."""
        dockerfile = path / "Dockerfile"
        if not dockerfile.exists():
            return None
        
        content = dockerfile.read_text()
        for line in content.splitlines():
            line = line.strip()
            if line.upper().startswith("EXPOSE"):
                match = re.search(r'\d+', line)
                if match:
                    return int(match.group())
        
        return None
    
    def _check_env_files(self, path: Path) -> Optional[int]:
        """Check environment files for PORT variable."""
        env_files = [".env", ".env.example", ".env.local", ".env.sample"]
        
        for env_file in env_files:
            env_path = path / env_file
            if env_path.exists():
                content = env_path.read_text()
                for line in content.splitlines():
                    if "PORT=" in line:
                        match = re.search(r'PORT=(\d+)', line)
                        if match:
                            return int(match.group(1))
        
        return None
    
    def _scan_source_files(self, path: Path, language: str) -> Optional[int]:
        """Scan source files for port patterns."""
        # File extensions by language
        extensions = {
            "python": ["*.py"],
            "javascript": ["*.js", "*.mjs"],
            "typescript": ["*.ts"],
            "go": ["*.go"],
            "rust": ["*.rs"],
            "java": ["*.java"],
            "ruby": ["*.rb"],
            "php": ["*.php"],
        }
        
        file_patterns = extensions.get(language, ["*"])
        
        # Port patterns to search for
        port_patterns = [
            r'port["\']?\s*[:=]\s*(\d{4,5})',  # port = 8080 or port: 8080
            r'PORT["\']?\s*[:=]\s*(\d{4,5})',  # PORT = 8080
            r'\.listen\s*\(\s*(\d{4,5})',       # .listen(8080)
            r'bind.*[:"](\d{4,5})',             # bind("0.0.0.0:8080")
            r'addr.*[:"](\d{4,5})',             # addr = ":8080"
        ]
        
        for pattern in file_patterns:
            for file_path in path.glob(f"**/{pattern}"):
                # Skip directories and non-files
                if not file_path.is_file():
                    continue
                
                # Skip node_modules, venv, etc.
                if any(x in str(file_path) for x in ["node_modules", "venv", ".git", "__pycache__"]):
                    continue
                
                try:
                    content = file_path.read_text()
                    for port_pattern in port_patterns:
                        match = re.search(port_pattern, content, re.IGNORECASE)
                        if match:
                            port = int(match.group(1))
                            # Validate port range
                            if 1024 <= port <= 65535:
                                return port
                except (UnicodeDecodeError, PermissionError, IsADirectoryError):
                    continue
        
        return None
    
    def _check_framework_config(self, path: Path, framework: str) -> Optional[int]:
        """Check framework-specific configuration files."""
        # Next.js
        if framework == "nextjs":
            for config_file in ["next.config.js", "next.config.mjs"]:
                config_path = path / config_file
                if config_path.exists():
                    content = config_path.read_text()
                    match = re.search(r'port["\']?\s*[:=]\s*(\d+)', content)
                    if match:
                        return int(match.group(1))
        
        # Django
        if framework == "django":
            settings_patterns = ["settings.py", "settings/base.py", "settings/local.py"]
            for settings_file in settings_patterns:
                settings_path = path / settings_file
                if settings_path.exists():
                    content = settings_path.read_text()
                    # Check for custom port in DEBUG server
                    match = re.search(r'PORT\s*=\s*(\d+)', content)
                    if match:
                        return int(match.group(1))
        
        # package.json scripts
        package_json = path / "package.json"
        if package_json.exists():
            try:
                pkg = json.loads(package_json.read_text())
                scripts = pkg.get("scripts", {})
                
                for script in scripts.values():
                    match = re.search(r'--port[=\s]+(\d+)', script)
                    if match:
                        return int(match.group(1))
                    match = re.search(r'-p[=\s]+(\d+)', script)
                    if match:
                        return int(match.group(1))
            except json.JSONDecodeError:
                pass
        
        return None
    
    def _get_default_port(self, language: str, framework: str) -> int:
        """Get default port based on language and framework."""
        lang_ports = DEFAULT_PORTS.get(language, {"default": 8080})
        return lang_ports.get(framework, lang_ports.get("default", 8080))

