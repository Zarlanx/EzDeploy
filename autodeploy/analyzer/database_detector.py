"""Database detection for repositories."""

import re
import json
from pathlib import Path
from typing import Optional, List

from autodeploy.models.analysis import DatabaseType, DatabaseConfig
from autodeploy.constants import DATABASE_INDICATORS


class DatabaseDetector:
    """Detect database requirements from repository."""
    
    # Environment variable patterns
    ENV_PATTERNS = {
        DatabaseType.POSTGRES: [
            r"DATABASE_URL.*postgres",
            r"POSTGRES_",
            r"PG_",
            r"PGHOST",
        ],
        DatabaseType.MYSQL: [
            r"DATABASE_URL.*mysql",
            r"MYSQL_",
            r"DB_HOST",
        ],
        DatabaseType.MONGODB: [
            r"MONGODB_URI",
            r"MONGO_",
        ],
        DatabaseType.REDIS: [
            r"REDIS_URL",
            r"REDIS_HOST",
        ],
    }
    
    def detect(self, repo_path: str) -> DatabaseConfig:
        """
        Detect database from repository.
        
        Args:
            repo_path: Path to the repository
            
        Returns:
            DatabaseConfig with detected information
        """
        path = Path(repo_path)
        
        # Check dependencies
        db_type = self._check_dependencies(path)
        
        # Check environment files
        if db_type == DatabaseType.NONE:
            db_type = self._check_env_files(path)
        
        # Check docker-compose for database services
        if db_type == DatabaseType.NONE:
            db_type = self._check_docker_compose(path)
        
        # Find connection string env var
        conn_env = self._find_connection_env(path, db_type)
        
        return DatabaseConfig(
            type=db_type,
            connection_string_env=conn_env,
            requires_provisioning=db_type != DatabaseType.NONE and db_type != DatabaseType.SQLITE
        )
    
    def _check_dependencies(self, path: Path) -> DatabaseType:
        """Check dependency files for database libraries."""
        dep_files = {
            "requirements.txt": self._parse_requirements,
            "package.json": self._parse_package_json,
            "go.mod": self._parse_go_mod,
            "Cargo.toml": self._parse_cargo_toml,
            "Gemfile": self._parse_gemfile,
            "composer.json": self._parse_composer_json,
        }
        
        for filename, parser in dep_files.items():
            filepath = path / filename
            if filepath.exists():
                deps = parser(filepath)
                
                for db_name, indicators in DATABASE_INDICATORS.items():
                    db_type = DatabaseType(db_name)
                    for indicator in indicators:
                        for dep in deps:
                            if indicator.lower() in dep.lower():
                                return db_type
        
        return DatabaseType.NONE
    
    def _check_env_files(self, path: Path) -> DatabaseType:
        """Check .env files for database configuration."""
        env_files = [".env", ".env.example", ".env.sample", ".env.local"]
        
        for env_file in env_files:
            filepath = path / env_file
            if filepath.exists():
                try:
                    content = filepath.read_text()
                    for db_type, patterns in self.ENV_PATTERNS.items():
                        if any(re.search(pattern, content, re.IGNORECASE) for pattern in patterns):
                            return db_type
                except (IOError, UnicodeDecodeError):
                    continue
        
        return DatabaseType.NONE
    
    def _check_docker_compose(self, path: Path) -> DatabaseType:
        """Check docker-compose for database services."""
        compose_files = ["docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"]
        
        for compose_file in compose_files:
            filepath = path / compose_file
            if filepath.exists():
                try:
                    content = filepath.read_text().lower()
                    
                    if "postgres" in content:
                        return DatabaseType.POSTGRES
                    if "mysql" in content or "mariadb" in content:
                        return DatabaseType.MYSQL
                    if "mongo" in content:
                        return DatabaseType.MONGODB
                    if "redis" in content:
                        return DatabaseType.REDIS
                except (IOError, UnicodeDecodeError):
                    continue
        
        return DatabaseType.NONE
    
    def _find_connection_env(self, path: Path, db_type: DatabaseType) -> Optional[str]:
        """Find the environment variable for database connection."""
        common_vars = {
            DatabaseType.POSTGRES: ["DATABASE_URL", "POSTGRES_URL", "PG_CONNECTION_STRING"],
            DatabaseType.MYSQL: ["DATABASE_URL", "MYSQL_URL", "DB_CONNECTION_STRING"],
            DatabaseType.MONGODB: ["MONGODB_URI", "MONGO_URL", "MONGO_CONNECTION_STRING"],
            DatabaseType.REDIS: ["REDIS_URL", "REDIS_CONNECTION_STRING"],
        }
        
        if db_type not in common_vars:
            return None
        
        # Check env files for which var is used
        for env_file in [".env", ".env.example"]:
            filepath = path / env_file
            if filepath.exists():
                try:
                    content = filepath.read_text()
                    for var in common_vars[db_type]:
                        if var in content:
                            return var
                except (IOError, UnicodeDecodeError):
                    continue
        
        # Return most common default
        return common_vars[db_type][0] if db_type in common_vars else None
    
    # Dependency file parsers
    def _parse_requirements(self, path: Path) -> List[str]:
        """Parse Python requirements.txt."""
        try:
            content = path.read_text()
            return [
                line.split("==")[0].split(">=")[0].split("<=")[0].strip()
                for line in content.splitlines()
                if line.strip() and not line.startswith("#")
            ]
        except (IOError, UnicodeDecodeError):
            return []
    
    def _parse_package_json(self, path: Path) -> List[str]:
        """Parse Node.js package.json."""
        try:
            data = json.loads(path.read_text())
            deps = list(data.get("dependencies", {}).keys())
            deps.extend(data.get("devDependencies", {}).keys())
            return deps
        except (IOError, json.JSONDecodeError):
            return []
    
    def _parse_go_mod(self, path: Path) -> List[str]:
        """Parse Go go.mod."""
        try:
            content = path.read_text()
            return re.findall(r'^\s*(\S+)\s+v', content, re.MULTILINE)
        except (IOError, UnicodeDecodeError):
            return []
    
    def _parse_cargo_toml(self, path: Path) -> List[str]:
        """Parse Rust Cargo.toml."""
        try:
            content = path.read_text()
            # Simple extraction of dependency names
            return re.findall(r'^\s*(\w+)\s*=', content, re.MULTILINE)
        except (IOError, UnicodeDecodeError):
            return []
    
    def _parse_gemfile(self, path: Path) -> List[str]:
        """Parse Ruby Gemfile."""
        try:
            content = path.read_text()
            return re.findall(r"gem ['\"]([^'\"]+)['\"]", content)
        except (IOError, UnicodeDecodeError):
            return []
    
    def _parse_composer_json(self, path: Path) -> List[str]:
        """Parse PHP composer.json."""
        try:
            data = json.loads(path.read_text())
            deps = list(data.get("require", {}).keys())
            deps.extend(data.get("require-dev", {}).keys())
            return deps
        except (IOError, json.JSONDecodeError):
            return []

