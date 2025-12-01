"""Configuration management for autodeploy."""

import os
from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()


@dataclass
class CloudConfig:
    """Cloud provider configuration."""
    provider: str = "aws"  # aws, gcp (planned), azure (planned)
    region: str = "us-east-1"
    
    # AWS (fully implemented)
    aws_access_key: Optional[str] = field(default_factory=lambda: os.getenv("AWS_ACCESS_KEY_ID"))
    aws_secret_key: Optional[str] = field(default_factory=lambda: os.getenv("AWS_SECRET_ACCESS_KEY"))
    aws_default_instance: str = "t3.micro"
    aws_default_ami: str = "ami-0c7217cdde317cfec"  # Ubuntu 22.04 in us-east-1
    
    # GCP (planned)
    gcp_project: Optional[str] = field(default_factory=lambda: os.getenv("GCP_PROJECT_ID"))
    gcp_credentials: Optional[str] = field(default_factory=lambda: os.getenv("GOOGLE_APPLICATION_CREDENTIALS"))
    gcp_default_machine: str = "e2-micro"
    gcp_default_image: str = "ubuntu-os-cloud/ubuntu-2204-lts"
    
    # Azure (planned)
    azure_subscription: Optional[str] = field(default_factory=lambda: os.getenv("AZURE_SUBSCRIPTION_ID"))
    azure_default_size: str = "Standard_B1s"


@dataclass
class LLMConfig:
    """LLM configuration."""
    provider: str = "openai"
    model: str = "gpt-4o"
    api_key: Optional[str] = field(default_factory=lambda: os.getenv("OPENAI_API_KEY"))
    temperature: float = 0.1
    max_tokens: int = 2000
    timeout: int = 30


@dataclass
class DeploymentConfig:
    """Deployment settings."""
    work_dir: Path = field(default_factory=lambda: Path(os.getenv("WORK_DIR", "/tmp/autodeploy")))
    terraform_timeout: int = 600  # 10 minutes
    health_check_timeout: int = 300  # 5 minutes
    health_check_interval: int = 10
    max_retries: int = 3
    cleanup_on_failure: bool = True
    keep_terraform_files: bool = False


@dataclass
class LogConfig:
    """Logging configuration."""
    level: str = "INFO"
    format: str = "json"
    file: Optional[Path] = None
    include_timestamps: bool = True


@dataclass
class Config:
    """Main configuration container."""
    cloud: CloudConfig = field(default_factory=CloudConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    deployment: DeploymentConfig = field(default_factory=DeploymentConfig)
    log: LogConfig = field(default_factory=LogConfig)
    
    @classmethod
    def from_env(cls) -> "Config":
        """Load configuration from environment variables."""
        return cls(
            cloud=CloudConfig(
                provider=os.getenv("CLOUD_PROVIDER", "aws"),
                region=os.getenv("CLOUD_REGION", "us-east-2"),
            ),
            llm=LLMConfig(
                provider=os.getenv("LLM_PROVIDER", "openai"),
                model=os.getenv("LLM_MODEL", "gpt-4o"),
            ),
            deployment=DeploymentConfig(
                work_dir=Path(os.getenv("WORK_DIR", "/tmp/autodeploy")),
            ),
            log=LogConfig(
                level=os.getenv("LOG_LEVEL", "INFO"),
            ),
        )


# Global config instance
config = Config.from_env()

