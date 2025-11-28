"""Heuristic-based deployment planner."""

import re
from typing import Dict, Any

from autodeploy.models.analysis import AnalysisResult, Language, Framework
from autodeploy.config import config


class HeuristicPlanner:
    """Rule-based deployment planner as fallback."""
    
    def plan(self, user_request: str, analysis: AnalysisResult) -> Dict[str, Any]:
        """
        Create deployment plan using heuristics.
        
        Args:
            user_request: Natural language deployment description
            analysis: Repository analysis result
            
        Returns:
            Dictionary with deployment configuration
        """
        # Detect cloud provider from user request
        cloud_provider = self._detect_cloud_provider(user_request)
        
        # Determine deployment type
        deployment_type = self._determine_deployment_type(analysis)
        
        # Get region
        region = self._get_region(user_request, cloud_provider)
        
        # Get instance type
        instance_type = self._get_instance_type(cloud_provider, analysis)
        
        # Determine if we should use Docker
        use_docker = analysis.docker.has_dockerfile
        
        # Check for existing K8s config
        use_existing_k8s = analysis.kubernetes.has_k8s or analysis.kubernetes.has_helm
        
        # Determine health check path
        health_check_path = self._get_health_check_path(analysis)
        
        # Generate reasoning
        reasoning = self._generate_reasoning(
            cloud_provider, deployment_type, use_docker, use_existing_k8s, analysis
        )
        
        return {
            "cloud_provider": cloud_provider,
            "deployment_type": deployment_type,
            "region": region,
            "instance_type": instance_type,
            "use_docker": use_docker,
            "use_existing_k8s": use_existing_k8s,
            "health_check_path": health_check_path,
            "reasoning": reasoning,
        }
    
    def _detect_cloud_provider(self, user_request: str) -> str:
        """Detect cloud provider from user request."""
        request_lower = user_request.lower()
        
        if any(word in request_lower for word in ["aws", "amazon", "ec2", "eks"]):
            return "aws"
        if any(word in request_lower for word in ["gcp", "google", "gce", "gke"]):
            return "gcp"
        if any(word in request_lower for word in ["azure", "microsoft", "aks"]):
            return "azure"
        
        # Default to configured provider
        return config.cloud.provider
    
    def _determine_deployment_type(self, analysis: AnalysisResult) -> str:
        """Determine the best deployment type."""
        # Priority 1: If K8s config exists, use Kubernetes
        if analysis.kubernetes.has_k8s or analysis.kubernetes.has_helm:
            return "kubernetes"
        
        # Priority 2: If Docker available, use container or VM with Docker
        if analysis.docker.has_dockerfile:
            return "vm"  # VM with Docker for MVP
        
        # Priority 3: Serverless for simple stateless apps (stretch goal)
        # For now, default to VM
        return "vm"
    
    def _get_region(self, user_request: str, cloud_provider: str) -> str:
        """Get the deployment region."""
        # Check if user specified a region
        region_patterns = {
            "aws": [
                r"us-east-\d", r"us-west-\d", r"eu-west-\d", r"eu-central-\d",
                r"ap-southeast-\d", r"ap-northeast-\d"
            ],
            "gcp": [
                r"us-central\d", r"us-east\d", r"us-west\d",
                r"europe-west\d", r"asia-east\d"
            ],
            "azure": [
                r"eastus", r"westus", r"westeurope", r"northeurope",
                r"eastasia", r"southeastasia"
            ],
        }
        
        patterns = region_patterns.get(cloud_provider, [])
        for pattern in patterns:
            match = re.search(pattern, user_request.lower())
            if match:
                return match.group()
        
        # Default regions
        defaults = {
            "aws": "us-east-1",
            "gcp": "us-central1",
            "azure": "eastus",
        }
        
        return defaults.get(cloud_provider, config.cloud.region)
    
    def _get_instance_type(self, cloud_provider: str, analysis: AnalysisResult) -> str:
        """Get appropriate instance type."""
        # Determine size based on analysis
        is_heavy = analysis.framework.value in ["django", "spring", "rails", "phoenix"]
        needs_db = analysis.database.requires_provisioning
        
        if is_heavy or needs_db:
            size = "small"
        else:
            size = "micro"
        
        instance_types = {
            "aws": {"micro": "t3.micro", "small": "t3.small", "medium": "t3.medium"},
            "gcp": {"micro": "e2-micro", "small": "e2-small", "medium": "e2-medium"},
            "azure": {"micro": "Standard_B1s", "small": "Standard_B1ms", "medium": "Standard_B2s"},
        }
        
        return instance_types.get(cloud_provider, {}).get(size, "t3.micro")
    
    def _get_health_check_path(self, analysis: AnalysisResult) -> str:
        """Determine health check path based on framework."""
        framework_health_paths = {
            Framework.FASTAPI: "/docs",  # FastAPI has docs endpoint
            Framework.DJANGO: "/admin/",
            Framework.SPRING: "/actuator/health",
            Framework.NESTJS: "/health",
        }
        
        return framework_health_paths.get(analysis.framework, "/")
    
    def _generate_reasoning(
        self,
        cloud_provider: str,
        deployment_type: str,
        use_docker: bool,
        use_existing_k8s: bool,
        analysis: AnalysisResult
    ) -> str:
        """Generate reasoning for the deployment decision."""
        reasons = []
        
        reasons.append(f"Detected {analysis.language.value} application with {analysis.framework.value} framework")
        
        if use_existing_k8s:
            reasons.append("Using existing Kubernetes configuration from repository")
        elif use_docker:
            reasons.append("Using Dockerfile for containerized deployment")
        else:
            reasons.append("Using cloud-init for direct VM deployment")
        
        reasons.append(f"Deploying to {cloud_provider.upper()} as {deployment_type}")
        
        if analysis.database.requires_provisioning:
            reasons.append(f"Database ({analysis.database.type.value}) may need separate provisioning")
        
        return ". ".join(reasons) + "."

