"""Deployment result models."""

from dataclasses import dataclass, field
from typing import Optional, List
from datetime import datetime


@dataclass
class DeploymentResult:
    """Result of a deployment operation."""
    deployment_id: str
    status: str  # success, failed, partial
    
    # Deployment info
    public_ip: Optional[str] = None
    url: Optional[str] = None
    port: int = 8080
    
    # Cloud info
    cloud_provider: Optional[str] = None
    region: Optional[str] = None
    instance_id: Optional[str] = None
    
    # Timing
    started_at: datetime = field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None
    duration_seconds: float = 0.0
    
    # Details
    terraform_output: dict = field(default_factory=dict)
    logs: List[str] = field(default_factory=list)
    error_message: Optional[str] = None
    
    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "deployment_id": self.deployment_id,
            "status": self.status,
            "public_ip": self.public_ip,
            "url": self.url,
            "port": self.port,
            "cloud_provider": self.cloud_provider,
            "region": self.region,
            "instance_id": self.instance_id,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "duration_seconds": self.duration_seconds,
            "error_message": self.error_message,
        }

