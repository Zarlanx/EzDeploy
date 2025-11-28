"""Main repository analyzer orchestrator."""

import os
from pathlib import Path
from typing import Optional, List

from autodeploy.models.analysis import (
    Language,
    Framework,
    AnalysisResult,
    DockerConfig,
    KubernetesConfig,
    DatabaseConfig,
    ServiceInfo,
)
from autodeploy.analyzer.language_detector import LanguageDetector
from autodeploy.analyzer.framework_detector import FrameworkDetector
from autodeploy.analyzer.port_detector import PortDetector
from autodeploy.analyzer.docker_analyzer import DockerAnalyzer
from autodeploy.analyzer.kubernetes_detector import KubernetesDetector
from autodeploy.analyzer.env_detector import EnvDetector
from autodeploy.analyzer.database_detector import DatabaseDetector
from autodeploy.analyzer.multi_service_detector import MultiServiceDetector
from autodeploy.constants import START_COMMANDS, INSTALL_SCRIPTS


class RepoAnalyzer:
    """Analyze repositories to detect deployment requirements."""
    
    def __init__(self):
        self.language_detector = LanguageDetector()
        self.framework_detector = FrameworkDetector()
        self.port_detector = PortDetector()
        self.docker_analyzer = DockerAnalyzer()
        self.k8s_detector = KubernetesDetector()
        self.env_detector = EnvDetector()
        self.db_detector = DatabaseDetector()
        self.multi_service_detector = MultiServiceDetector()
    
    def analyze(self, repo_path: str) -> AnalysisResult:
        """
        Analyze a repository and return deployment requirements.
        
        Args:
            repo_path: Path to the repository
            
        Returns:
            AnalysisResult with all detected information
        """
        path = Path(repo_path)
        if not path.exists():
            raise ValueError(f"Repository path does not exist: {repo_path}")
        
        # Analyze Docker and K8s configuration first
        docker_config = self.docker_analyzer.analyze(repo_path)
        k8s_config = self.k8s_detector.detect(repo_path)
        
        # If existing container configs exist, use single-service analysis
        if docker_config.has_compose or k8s_config.has_k8s:
            return self._analyze_single_service(path, docker_config, k8s_config)
        
        # Try multi-service detection
        services = self.multi_service_detector.detect(path)
        if len(services) > 1:
            return self._analyze_multi_service(path, services, docker_config, k8s_config)
        
        # Fall back to single-service analysis
        return self._analyze_single_service(path, docker_config, k8s_config)
    
    def _analyze_single_service(
        self,
        path: Path,
        docker_config: DockerConfig,
        k8s_config: KubernetesConfig
    ) -> AnalysisResult:
        """Analyze as a single-service repository."""
        repo_path = str(path)
        repo_name = path.name
        
        # Detect language
        language_info = self.language_detector.detect(repo_path)
        language = language_info.get("language", Language.UNKNOWN)
        language_version = language_info.get("version")
        
        # Detect framework
        framework = self.framework_detector.detect(repo_path, language)
        
        # Detect port
        port = self.port_detector.detect(repo_path, language.value, framework.value)
        
        # Detect environment variables
        env_vars = self.env_detector.detect(repo_path)
        
        # Detect database
        db_config = self.db_detector.detect(repo_path)
        
        # Get start command
        start_command = self._get_start_command(repo_path, language.value, framework.value)
        
        # Get install command
        install_command = self._get_install_script(language.value)
        
        # Check for additional metadata
        has_tests = self._has_tests(repo_path)
        has_ci = self._has_ci(repo_path)
        readme_path = self._find_readme(repo_path)
        
        # Calculate confidence
        confidence = self._calculate_confidence(language, framework, docker_config)
        warnings = self._generate_warnings(language, framework, docker_config, k8s_config)
        
        return AnalysisResult(
            repo_path=str(path.absolute()),
            repo_name=repo_name,
            language=language,
            framework=framework,
            language_version=language_version,
            port=port,
            start_command=start_command,
            install_command=install_command,
            env_vars=env_vars,
            docker=docker_config,
            kubernetes=k8s_config,
            database=db_config,
            has_tests=has_tests,
            has_ci=has_ci,
            readme_path=readme_path,
            confidence=confidence,
            warnings=warnings,
            is_multi_service=False,
            services=[],
        )
    
    def _analyze_multi_service(
        self,
        path: Path,
        services: List[ServiceInfo],
        docker_config: DockerConfig,
        k8s_config: KubernetesConfig
    ) -> AnalysisResult:
        """Analyze as a multi-service repository."""
        repo_path = str(path)
        repo_name = path.name
        
        # Use the primary service (first backend or first service) for main language/framework
        primary_service = self._get_primary_service(services)
        
        # Detect environment variables at root level
        env_vars = self.env_detector.detect(repo_path)
        
        # Aggregate database requirements
        db_config = self._aggregate_database_config(services)
        
        # Check for additional metadata
        has_tests = self._has_tests(repo_path)
        has_ci = self._has_ci(repo_path)
        readme_path = self._find_readme(repo_path)
        
        # Calculate confidence (higher for multi-service with clear structure)
        confidence = self._calculate_multi_service_confidence(services)
        
        # Generate warnings
        warnings = self._generate_multi_service_warnings(services, docker_config, k8s_config)
        
        return AnalysisResult(
            repo_path=str(path.absolute()),
            repo_name=repo_name,
            language=primary_service.language,
            framework=primary_service.framework,
            port=primary_service.port,
            start_command=primary_service.start_command,
            env_vars=env_vars,
            docker=docker_config,
            kubernetes=k8s_config,
            database=db_config,
            has_tests=has_tests,
            has_ci=has_ci,
            readme_path=readme_path,
            confidence=confidence,
            warnings=warnings,
            is_multi_service=True,
            services=services,
        )
    
    def _get_primary_service(self, services: List[ServiceInfo]) -> ServiceInfo:
        """Get the primary service from a list of services."""
        from autodeploy.models.analysis import ServiceType
        
        # Prefer backend services
        for service in services:
            if service.service_type in {ServiceType.BACKEND, ServiceType.API}:
                return service
        
        # Fall back to first service
        return services[0]
    
    def _aggregate_database_config(self, services: List[ServiceInfo]) -> DatabaseConfig:
        """Aggregate database configurations from all services."""
        from autodeploy.models.analysis import DatabaseType
        
        # Find the first service with a database
        for service in services:
            if service.database.type != DatabaseType.NONE:
                return service.database
        
        return DatabaseConfig()
    
    def _calculate_multi_service_confidence(self, services: List[ServiceInfo]) -> float:
        """Calculate confidence for multi-service analysis."""
        confidence = 0.6  # Base confidence for detecting multi-service
        
        # Add confidence for each well-detected service
        well_detected = sum(1 for s in services if s.language != Language.UNKNOWN)
        confidence += min(0.3, well_detected * 0.1)
        
        return min(confidence, 1.0)
    
    def _generate_multi_service_warnings(
        self,
        services: List[ServiceInfo],
        docker: DockerConfig,
        k8s: KubernetesConfig
    ) -> List[str]:
        """Generate warnings for multi-service analysis."""
        warnings = []
        
        warnings.append(f"Multi-service repository detected with {len(services)} services")
        
        services_without_dockerfile = [s for s in services if not s.has_dockerfile]
        if services_without_dockerfile:
            names = ", ".join(s.name for s in services_without_dockerfile)
            warnings.append(f"Auto-generating Dockerfiles for: {names}")
        
        if not docker.has_compose and not k8s.has_k8s:
            warnings.append("Will auto-generate docker-compose.yml for orchestration")
        
        return warnings
    
    def _get_start_command(self, repo_path: str, language: str, framework: str) -> Optional[str]:
        """Get the appropriate start command."""
        path = Path(repo_path)
        
        # Check for Procfile first
        procfile = path / "Procfile"
        if procfile.exists():
            content = procfile.read_text()
            for line in content.splitlines():
                if line.startswith("web:"):
                    return line.split("web:")[1].strip()
        
        # Check for npm start script
        package_json = path / "package.json"
        if package_json.exists():
            import json
            try:
                pkg = json.loads(package_json.read_text())
                scripts = pkg.get("scripts", {})
                if "start" in scripts:
                    return "npm start"
                if "start:prod" in scripts:
                    return "npm run start:prod"
            except json.JSONDecodeError:
                pass
        
        # Use default commands
        lang_commands = START_COMMANDS.get(language, {"default": "echo 'Unknown language'"})
        return lang_commands.get(framework, lang_commands.get("default"))
    
    def _get_install_script(self, language: str) -> Optional[str]:
        """Get the install script for the language."""
        return INSTALL_SCRIPTS.get(language)
    
    def _has_tests(self, repo_path: str) -> bool:
        """Check if repository has tests."""
        path = Path(repo_path)
        test_patterns = ["tests", "test", "__tests__", "spec", "specs"]
        
        for pattern in test_patterns:
            if (path / pattern).exists():
                return True
        
        # Check for test files
        for file in path.glob("**/test_*.py"):
            return True
        for file in path.glob("**/*.test.js"):
            return True
        for file in path.glob("**/*.spec.ts"):
            return True
        
        return False
    
    def _has_ci(self, repo_path: str) -> bool:
        """Check if repository has CI configuration."""
        path = Path(repo_path)
        ci_patterns = [
            ".github/workflows",
            ".gitlab-ci.yml",
            ".circleci",
            "Jenkinsfile",
            ".travis.yml",
            "azure-pipelines.yml",
        ]
        
        for pattern in ci_patterns:
            if (path / pattern).exists():
                return True
        
        return False
    
    def _find_readme(self, repo_path: str) -> Optional[str]:
        """Find README file."""
        path = Path(repo_path)
        readme_patterns = ["README.md", "readme.md", "README.rst", "README.txt", "README"]
        
        for pattern in readme_patterns:
            readme_path = path / pattern
            if readme_path.exists():
                return str(readme_path)
        
        return None
    
    def _calculate_confidence(
        self,
        language: Language,
        framework: Framework,
        docker: DockerConfig
    ) -> float:
        """Calculate confidence score for the analysis."""
        confidence = 0.5  # Base confidence
        
        if language != Language.UNKNOWN:
            confidence += 0.2
        
        if framework != Framework.UNKNOWN and framework != Framework.NONE:
            confidence += 0.2
        
        if docker.has_dockerfile:
            confidence += 0.1
        
        return min(confidence, 1.0)
    
    def _generate_warnings(
        self,
        language: Language,
        framework: Framework,
        docker: DockerConfig,
        k8s: KubernetesConfig
    ) -> list:
        """Generate warnings for potential issues."""
        warnings = []
        
        if language == Language.UNKNOWN:
            warnings.append("Could not detect programming language")
        
        if framework == Framework.UNKNOWN:
            warnings.append("Could not detect web framework")
        
        if not docker.has_dockerfile and not k8s.has_k8s:
            warnings.append("No Dockerfile or Kubernetes config found - will use cloud-init deployment")
        
        return warnings

