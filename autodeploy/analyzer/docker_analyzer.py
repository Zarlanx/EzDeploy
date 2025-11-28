"""Docker configuration analyzer."""

import re
from pathlib import Path
from typing import List

from autodeploy.models.analysis import DockerConfig


class DockerAnalyzer:
    """Analyze Docker configuration in repository."""
    
    def analyze(self, repo_path: str) -> DockerConfig:
        """
        Analyze Docker configuration in a repository.
        
        Args:
            repo_path: Path to the repository
            
        Returns:
            DockerConfig with detected information
        """
        path = Path(repo_path)
        
        config = DockerConfig()
        
        # Check for Dockerfile
        dockerfile = path / "Dockerfile"
        if dockerfile.exists():
            config.has_dockerfile = True
            config.dockerfile_path = str(dockerfile)
            config.base_image = self._get_base_image(dockerfile)
            config.exposed_ports = self._get_exposed_ports(dockerfile)
            config.build_args = self._get_build_args(dockerfile)
        
        # Check for docker-compose
        compose_files = ["docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"]
        for compose_file in compose_files:
            compose_path = path / compose_file
            if compose_path.exists():
                config.has_compose = True
                config.compose_path = str(compose_path)
                break
        
        return config
    
    def _get_base_image(self, dockerfile: Path) -> str:
        """Extract base image from Dockerfile."""
        content = dockerfile.read_text()
        
        for line in content.splitlines():
            line = line.strip()
            if line.upper().startswith("FROM"):
                # Remove FROM and any AS alias
                parts = line.split()
                if len(parts) >= 2:
                    image = parts[1]
                    # Remove AS clause if present
                    if " AS " in line.upper():
                        image = parts[1]
                    return image
        
        return ""
    
    def _get_exposed_ports(self, dockerfile: Path) -> List[int]:
        """Extract exposed ports from Dockerfile."""
        content = dockerfile.read_text()
        ports = []
        
        for line in content.splitlines():
            line = line.strip()
            if line.upper().startswith("EXPOSE"):
                # Find all port numbers
                matches = re.findall(r'\d+', line)
                for match in matches:
                    port = int(match)
                    if 1 <= port <= 65535:
                        ports.append(port)
        
        return ports
    
    def _get_build_args(self, dockerfile: Path) -> dict:
        """Extract build arguments from Dockerfile."""
        content = dockerfile.read_text()
        build_args = {}
        
        for line in content.splitlines():
            line = line.strip()
            if line.upper().startswith("ARG"):
                # Parse ARG name=default or ARG name
                match = re.match(r'ARG\s+(\w+)(?:=(.+))?', line, re.IGNORECASE)
                if match:
                    name = match.group(1)
                    default = match.group(2) if match.group(2) else ""
                    build_args[name] = default
        
        return build_args

