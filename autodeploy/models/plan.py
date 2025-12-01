"""Deployment plan models."""

from dataclasses import dataclass, field
from typing import List, Optional
from enum import Enum


class CloudProvider(Enum):
    """Supported cloud providers."""
    AWS = "aws"
    GCP = "gcp"      # Planned
    AZURE = "azure"  # Planned


class DeploymentType(Enum):
    """Deployment types."""
    VM = "vm"
    KUBERNETES = "kubernetes"
    SERVERLESS = "serverless"
    CONTAINER = "container"


class OrchestrationMode(Enum):
    """Orchestration mode for multi-service deployments."""
    NONE = "none"              # Single service, no orchestration
    DOCKER_COMPOSE = "docker-compose"  # Docker Compose on single VM
    KUBERNETES = "kubernetes"  # Kubernetes cluster


class InstanceSize(Enum):
    """Instance sizes."""
    MICRO = "micro"
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"


@dataclass
class ResourceRequirements:
    """Estimated resource requirements."""
    cpu_cores: int = 1
    memory_mb: int = 512
    storage_gb: int = 10
    
    def get_instance_type(self, provider: CloudProvider) -> str:
        """Get appropriate instance type for provider."""
        instance_map = {
            CloudProvider.AWS: {
                (1, 512): "t3.micro",    # Free tier eligible
                (1, 1024): "t3.micro",   # Free tier eligible (1GB RAM)
                (2, 2048): "t3.small",
                (2, 4096): "t3.medium",
            },
            CloudProvider.GCP: {  # Planned
                (1, 512): "e2-micro",
                (1, 1024): "e2-small",
                (2, 2048): "e2-medium",
                (2, 4096): "e2-standard-2",
            },
            CloudProvider.AZURE: {  # Planned
                (1, 512): "Standard_B1s",
                (1, 1024): "Standard_B1ms",
                (2, 2048): "Standard_B2s",
                (2, 4096): "Standard_B2ms",
            },
        }
        
        # Find best match
        provider_map = instance_map.get(provider, instance_map[CloudProvider.AWS])
        for (cpu, mem), instance in provider_map.items():
            if self.cpu_cores <= cpu and self.memory_mb <= mem:
                return instance
        
        # Return largest if nothing matches
        return list(provider_map.values())[-1]


@dataclass
class NetworkConfig:
    """Network configuration for deployment."""
    expose_port: int
    allow_ssh: bool = True
    allow_http: bool = True
    allow_https: bool = True
    custom_ports: List[int] = field(default_factory=list)
    vpc_cidr: str = "10.0.0.0/16"


@dataclass
class DeploymentPlan:
    """Complete deployment plan."""
    # Target
    cloud_provider: CloudProvider
    deployment_type: DeploymentType
    region: str
    
    # Resources
    resources: ResourceRequirements
    instance_type: str
    
    # Deployment method
    use_docker: bool = False
    use_existing_k8s: bool = False
    
    # Network
    network: NetworkConfig = field(default_factory=lambda: NetworkConfig(expose_port=8080))
    
    # Commands
    install_script: str = ""
    start_command: str = ""
    health_check_path: str = "/"
    
    # Multi-service support
    is_multi_service: bool = False
    orchestration_mode: OrchestrationMode = OrchestrationMode.NONE
    service_ports: List[int] = field(default_factory=list)  # All ports to expose
    
    # Metadata
    reasoning: str = ""
    estimated_cost_hourly: float = 0.0
    estimated_deploy_time_minutes: int = 10
    
    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "cloud_provider": self.cloud_provider.value,
            "deployment_type": self.deployment_type.value,
            "region": self.region,
            "instance_type": self.instance_type,
            "use_docker": self.use_docker,
            "use_existing_k8s": self.use_existing_k8s,
            "is_multi_service": self.is_multi_service,
            "orchestration_mode": self.orchestration_mode.value,
            "service_ports": self.service_ports,
            "network": {
                "expose_port": self.network.expose_port,
                "allow_ssh": self.network.allow_ssh,
            },
            "install_script": self.install_script,
            "start_command": self.start_command,
            "reasoning": self.reasoning,
        }

