"""Multi-service detector for monorepo architectures."""

from pathlib import Path
from typing import List, Optional, Set

from autodeploy.models.analysis import (
    Language,
    Framework,
    ServiceType,
    ServiceInfo,
    DatabaseConfig,
    EnvironmentVariable,
)
from autodeploy.analyzer.language_detector import LanguageDetector
from autodeploy.analyzer.framework_detector import FrameworkDetector
from autodeploy.analyzer.port_detector import PortDetector
from autodeploy.analyzer.database_detector import DatabaseDetector
from autodeploy.analyzer.env_detector import EnvDetector
from autodeploy.constants import START_COMMANDS


class MultiServiceDetector:
    """Detect multiple services in a monorepo."""
    
    # Common directory patterns for different service types
    BACKEND_PATTERNS = {"backend", "api", "server", "app", "service"}
    FRONTEND_PATTERNS = {"frontend", "web", "client", "ui", "app"}
    WORKER_PATTERNS = {"worker", "workers", "jobs", "tasks", "queue"}
    
    # File indicators that mark a directory as a service
    SERVICE_INDICATORS = [
        "package.json",
        "requirements.txt",
        "pyproject.toml",
        "go.mod",
        "Cargo.toml",
        "pom.xml",
        "build.gradle",
        "build.gradle.kts",
        "composer.json",
        "Gemfile",
        "mix.exs",
        "pubspec.yaml",
    ]
    
    def __init__(self):
        self.language_detector = LanguageDetector()
        self.framework_detector = FrameworkDetector()
        self.port_detector = PortDetector()
        self.db_detector = DatabaseDetector()
        self.env_detector = EnvDetector()
    
    def detect(self, repo_path: Path) -> List[ServiceInfo]:
        """
        Detect multiple services in a repository.
        
        Args:
            repo_path: Path to the repository
            
        Returns:
            List of ServiceInfo objects for each detected service.
            Returns empty list if no multi-service structure detected.
        """
        services: List[ServiceInfo] = []
        seen_paths: Set[str] = set()
        
        # Scan common patterns
        services.extend(self._scan_direct_subdirs(repo_path, seen_paths))
        services.extend(self._scan_services_directory(repo_path, seen_paths))
        services.extend(self._scan_packages_directory(repo_path, seen_paths))
        
        # Infer dependencies between services
        if services:
            self._infer_dependencies(services)
        
        return services
    
    def _scan_direct_subdirs(self, repo_path: Path, seen: Set[str]) -> List[ServiceInfo]:
        """Scan direct subdirectories for services (backend/, frontend/, etc.)."""
        services = []
        
        for subdir in repo_path.iterdir():
            if not subdir.is_dir():
                continue
            
            name = subdir.name.lower()
            
            # Skip common non-service directories
            if name in {".git", "node_modules", "__pycache__", "venv", ".venv", 
                        "dist", "build", "target", "vendor", ".idea", ".vscode",
                        "docs", "documentation", "test", "tests", "spec", "specs"}:
                continue
            
            # Check if this looks like a service
            if self._is_service_directory(subdir):
                rel_path = str(subdir.relative_to(repo_path))
                if rel_path not in seen:
                    seen.add(rel_path)
                    service = self._analyze_service_directory(subdir, repo_path)
                    if service:
                        services.append(service)
        
        return services
    
    def _scan_services_directory(self, repo_path: Path, seen: Set[str]) -> List[ServiceInfo]:
        """Scan services/ or microservices/ directory for multiple services."""
        services = []
        
        for services_dir_name in ["services", "microservices", "apps", "packages"]:
            services_dir = repo_path / services_dir_name
            if services_dir.is_dir():
                for subdir in services_dir.iterdir():
                    if subdir.is_dir() and self._is_service_directory(subdir):
                        rel_path = str(subdir.relative_to(repo_path))
                        if rel_path not in seen:
                            seen.add(rel_path)
                            service = self._analyze_service_directory(subdir, repo_path)
                            if service:
                                services.append(service)
        
        return services
    
    def _scan_packages_directory(self, repo_path: Path, seen: Set[str]) -> List[ServiceInfo]:
        """Scan packages/ directory (monorepo with shared packages)."""
        services = []
        packages_dir = repo_path / "packages"
        
        if packages_dir.is_dir():
            for subdir in packages_dir.iterdir():
                if subdir.is_dir() and self._is_service_directory(subdir):
                    # Only include if it looks like a deployable service
                    if self._is_deployable_service(subdir):
                        rel_path = str(subdir.relative_to(repo_path))
                        if rel_path not in seen:
                            seen.add(rel_path)
                            service = self._analyze_service_directory(subdir, repo_path)
                            if service:
                                services.append(service)
        
        return services
    
    def _is_service_directory(self, path: Path) -> bool:
        """Check if a directory contains a service (has dependency file)."""
        for indicator in self.SERVICE_INDICATORS:
            if (path / indicator).exists():
                return True
        return False
    
    def _is_deployable_service(self, path: Path) -> bool:
        """Check if a service is deployable (not just a shared library)."""
        # Check for main entry points or server-related files at root level
        root_deployable_indicators = [
            "Dockerfile",
            "main.py", "app.py", "server.py", "run.py", "wsgi.py",
            "main.go", "cmd",
            "main.ts", "main.js", "server.ts", "server.js",
            "index.ts", "index.js",
        ]
        
        for indicator in root_deployable_indicators:
            if (path / indicator).exists():
                return True
        
        # Check for Java/Kotlin main entry points anywhere in src
        if (path / "pom.xml").exists() or (path / "build.gradle").exists() or (path / "build.gradle.kts").exists():
            # Maven/Gradle projects are typically deployable
            return True
        
        # Check for src directory with Java files
        src_dir = path / "src"
        if src_dir.exists():
            java_files = list(src_dir.glob("**/*.java"))
            kt_files = list(src_dir.glob("**/*.kt"))
            if java_files or kt_files:
                return True
        
        # Check package.json for start script
        package_json = path / "package.json"
        if package_json.exists():
            try:
                import json
                with open(package_json) as f:
                    pkg = json.load(f)
                    scripts = pkg.get("scripts", {})
                    if "start" in scripts or "serve" in scripts or "dev" in scripts or "build" in scripts:
                        return True
            except (json.JSONDecodeError, IOError):
                pass
        
        # Check for Cargo.toml (Rust)
        if (path / "Cargo.toml").exists():
            return True
        
        return False
    
    def _analyze_service_directory(self, service_path: Path, repo_path: Path) -> Optional[ServiceInfo]:
        """Analyze a service directory and create ServiceInfo."""
        try:
            # Detect language
            lang_result = self.language_detector.detect(str(service_path))
            language = lang_result.get("language", Language.UNKNOWN)
            
            if language == Language.UNKNOWN:
                return None
            
            # Detect framework
            framework = self.framework_detector.detect(str(service_path), language)
            
            # Detect port (pass string values, not enums)
            port = self.port_detector.detect(str(service_path), language.value, framework.value)
            
            # Get service name and type
            service_name = service_path.name
            service_type = self._infer_service_type(service_path, language, framework)
            
            # Get relative path
            rel_path = str(service_path.relative_to(repo_path))
            
            # Get start command
            start_command = self._get_start_command(language, framework)
            
            # Detect database
            db_config = self.db_detector.detect(str(service_path))
            
            # Detect env vars
            env_vars = self.env_detector.detect(str(service_path))
            
            # Check for Dockerfile
            has_dockerfile = (service_path / "Dockerfile").exists()
            
            return ServiceInfo(
                name=service_name,
                path=rel_path,
                language=language,
                framework=framework,
                port=port,
                start_command=start_command,
                service_type=service_type,
                depends_on=[],
                env_vars=env_vars,
                database=db_config,
                has_dockerfile=has_dockerfile,
            )
            
        except Exception:
            return None
    
    def _infer_service_type(self, path: Path, language: Language, framework: Framework) -> ServiceType:
        """Infer the service type based on directory name and framework."""
        name = path.name.lower()
        
        # Check directory name patterns
        if name in self.BACKEND_PATTERNS or name.endswith("-api") or name.endswith("-backend"):
            return ServiceType.BACKEND
        
        if name in self.FRONTEND_PATTERNS or name.endswith("-web") or name.endswith("-ui"):
            return ServiceType.FRONTEND
        
        if name in self.WORKER_PATTERNS or name.endswith("-worker"):
            return ServiceType.WORKER
        
        # Infer from framework
        frontend_frameworks = {Framework.NEXTJS, Framework.NUXT}
        if framework in frontend_frameworks:
            return ServiceType.FRONTEND
        
        backend_frameworks = {
            Framework.FLASK, Framework.DJANGO, Framework.FASTAPI,
            Framework.EXPRESS, Framework.NESTJS, Framework.SPRING,
            Framework.GIN, Framework.FIBER, Framework.ECHO,
            Framework.RAILS, Framework.LARAVEL,
        }
        if framework in backend_frameworks:
            return ServiceType.BACKEND
        
        # Default to API for most services
        return ServiceType.API
    
    def _get_start_command(self, language: Language, framework: Framework) -> str:
        """Get the start command for a language/framework."""
        lang_commands = START_COMMANDS.get(language.value, {})
        if isinstance(lang_commands, dict):
            return lang_commands.get(framework.value, lang_commands.get("default", ""))
        return ""
    
    def _infer_dependencies(self, services: List[ServiceInfo]) -> None:
        """Infer dependencies between services based on service types."""
        # Build a map of service types
        backends = [s for s in services if s.service_type in {ServiceType.BACKEND, ServiceType.API}]
        frontends = [s for s in services if s.service_type == ServiceType.FRONTEND]
        
        # Frontends typically depend on backends
        if backends and frontends:
            backend_names = [b.name for b in backends]
            for frontend in frontends:
                frontend.depends_on = backend_names
        
        # Workers might depend on the main API
        workers = [s for s in services if s.service_type == ServiceType.WORKER]
        if backends and workers:
            main_backend = backends[0].name
            for worker in workers:
                if main_backend not in worker.depends_on:
                    worker.depends_on.append(main_backend)

