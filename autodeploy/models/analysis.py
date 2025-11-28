"""Analysis result models."""

from dataclasses import dataclass, field
from typing import Optional, List, Dict
from enum import Enum


class Language(Enum):
    """Supported programming languages."""
    PYTHON = "python"
    JAVASCRIPT = "javascript"
    TYPESCRIPT = "typescript"
    GO = "go"
    RUST = "rust"
    JAVA = "java"
    KOTLIN = "kotlin"
    CSHARP = "csharp"
    PHP = "php"
    RUBY = "ruby"
    ELIXIR = "elixir"
    SCALA = "scala"
    SWIFT = "swift"
    DART = "dart"
    CPP = "cpp"
    DENO = "deno"
    BUN = "bun"
    UNKNOWN = "unknown"


class Framework(Enum):
    """Supported frameworks."""
    # Python
    FLASK = "flask"
    DJANGO = "django"
    FASTAPI = "fastapi"
    # JavaScript/TypeScript
    EXPRESS = "express"
    NEXTJS = "nextjs"
    NUXT = "nuxt"
    NESTJS = "nestjs"
    # Go
    GIN = "gin"
    FIBER = "fiber"
    ECHO = "echo"
    # Java
    SPRING = "spring"
    QUARKUS = "quarkus"
    # Ruby
    RAILS = "rails"
    SINATRA = "sinatra"
    # PHP
    LARAVEL = "laravel"
    SYMFONY = "symfony"
    # Rust
    ACTIX = "actix"
    ROCKET = "rocket"
    AXUM = "axum"
    # Kotlin
    KTOR = "ktor"
    # Elixir
    PHOENIX = "phoenix"
    # Swift
    VAPOR = "vapor"
    # Other
    NONE = "none"
    UNKNOWN = "unknown"


class DatabaseType(Enum):
    """Database types."""
    POSTGRES = "postgres"
    MYSQL = "mysql"
    MONGODB = "mongodb"
    REDIS = "redis"
    SQLITE = "sqlite"
    NONE = "none"


@dataclass
class DependencyInfo:
    """Information about a dependency."""
    name: str
    version: Optional[str] = None
    is_dev: bool = False


@dataclass
class EnvironmentVariable:
    """Environment variable requirement."""
    name: str
    required: bool = True
    default: Optional[str] = None
    description: Optional[str] = None
    is_secret: bool = False


@dataclass
class KubernetesConfig:
    """Kubernetes configuration details."""
    has_k8s: bool = False
    has_helm: bool = False
    k8s_path: Optional[str] = None
    helm_path: Optional[str] = None
    manifests: List[str] = field(default_factory=list)
    services: List[str] = field(default_factory=list)
    deployments: List[str] = field(default_factory=list)
    ingress: Optional[str] = None


@dataclass
class DockerConfig:
    """Docker configuration details."""
    has_dockerfile: bool = False
    dockerfile_path: Optional[str] = None
    has_compose: bool = False
    compose_path: Optional[str] = None
    base_image: Optional[str] = None
    exposed_ports: List[int] = field(default_factory=list)
    build_args: Dict[str, str] = field(default_factory=dict)


@dataclass
class DatabaseConfig:
    """Database configuration details."""
    type: DatabaseType = DatabaseType.NONE
    connection_string_env: Optional[str] = None
    requires_provisioning: bool = False


class ServiceType(Enum):
    """Type of service in a multi-service app."""
    BACKEND = "backend"
    FRONTEND = "frontend"
    API = "api"
    WORKER = "worker"
    DATABASE = "database"
    CACHE = "cache"
    UNKNOWN = "unknown"


@dataclass
class ServiceInfo:
    """Information about a single service in a multi-service app."""
    name: str                    # e.g., "backend", "frontend"
    path: str                    # Relative path in repo
    language: Language
    framework: Framework
    port: int
    start_command: Optional[str] = None
    build_command: Optional[str] = None
    install_command: Optional[str] = None
    service_type: ServiceType = ServiceType.UNKNOWN
    depends_on: List[str] = field(default_factory=list)  # Other service names
    env_vars: List[EnvironmentVariable] = field(default_factory=list)
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    has_dockerfile: bool = False
    
    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "name": self.name,
            "path": self.path,
            "language": self.language.value,
            "framework": self.framework.value,
            "port": self.port,
            "start_command": self.start_command,
            "service_type": self.service_type.value,
            "depends_on": self.depends_on,
            "has_dockerfile": self.has_dockerfile,
        }


@dataclass
class AnalysisResult:
    """Complete repository analysis result."""
    # Basic info
    repo_path: str
    repo_name: str
    
    # Language and framework
    language: Language
    framework: Framework
    language_version: Optional[str] = None
    
    # Dependencies
    dependencies: List[DependencyInfo] = field(default_factory=list)
    dev_dependencies: List[DependencyInfo] = field(default_factory=list)
    
    # Runtime
    port: int = 8080
    start_command: Optional[str] = None
    build_command: Optional[str] = None
    install_command: Optional[str] = None
    
    # Environment
    env_vars: List[EnvironmentVariable] = field(default_factory=list)
    
    # Docker
    docker: DockerConfig = field(default_factory=DockerConfig)
    
    # Kubernetes
    kubernetes: KubernetesConfig = field(default_factory=KubernetesConfig)
    
    # Database
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    
    # Metadata
    has_tests: bool = False
    has_ci: bool = False
    readme_path: Optional[str] = None
    license: Optional[str] = None
    
    # Confidence scores
    confidence: float = 1.0
    warnings: List[str] = field(default_factory=list)
    
    # Multi-service support
    is_multi_service: bool = False
    services: List[ServiceInfo] = field(default_factory=list)
    
    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "repo_path": self.repo_path,
            "repo_name": self.repo_name,
            "language": self.language.value,
            "framework": self.framework.value,
            "language_version": self.language_version,
            "port": self.port,
            "start_command": self.start_command,
            "build_command": self.build_command,
            "install_command": self.install_command,
            "docker": {
                "has_dockerfile": self.docker.has_dockerfile,
                "has_compose": self.docker.has_compose,
                "exposed_ports": self.docker.exposed_ports,
            },
            "kubernetes": {
                "has_k8s": self.kubernetes.has_k8s,
                "has_helm": self.kubernetes.has_helm,
                "manifests": self.kubernetes.manifests,
            },
            "database": {
                "type": self.database.type.value,
                "requires_provisioning": self.database.requires_provisioning,
            },
            "confidence": self.confidence,
            "warnings": self.warnings,
            "is_multi_service": self.is_multi_service,
            "services": [s.to_dict() for s in self.services],
        }

