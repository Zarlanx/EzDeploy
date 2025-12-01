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
        deployment_type = self._determine_deployment_type(analysis, user_request)
        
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
        
        # Currently only AWS is fully implemented
        if any(word in request_lower for word in ["aws", "amazon", "ec2", "eks", "lambda"]):
            return "aws"
        if any(word in request_lower for word in ["gcp", "google", "gce", "gke", "cloud run", "cloud function"]):
            return "gcp"  # Planned
        if any(word in request_lower for word in ["azure", "microsoft", "aks", "azure function"]):
            return "azure"  # Planned
        
        # Default to AWS (only fully implemented provider)
        return "aws"
    
    def _detect_deployment_type_from_request(self, user_request: str) -> str:
        """Detect preferred deployment type from user request."""
        request_lower = user_request.lower()
        
        # Check for serverless keywords
        if any(word in request_lower for word in ["lambda", "serverless", "function", "faas"]):
            return "serverless"
        
        # Check for Kubernetes keywords
        if any(word in request_lower for word in ["kubernetes", "k8s", "eks", "gke", "aks", "cluster"]):
            return "kubernetes"
        
        # Check for container keywords
        if any(word in request_lower for word in ["container", "docker", "ecs", "fargate"]):
            return "container"
        
        return None
    
    def _determine_deployment_type(self, analysis: AnalysisResult, user_request: str = "") -> str:
        """Determine the best deployment type."""
        # Check if user explicitly requested a deployment type
        requested_type = self._detect_deployment_type_from_request(user_request)
        if requested_type:
            return requested_type
        
        # Priority 1: If K8s config exists, use Kubernetes
        if analysis.kubernetes.has_k8s or analysis.kubernetes.has_helm:
            return "kubernetes"
        
        # Priority 2: Simple stateless apps can use serverless
        if self._is_serverless_candidate(analysis):
            return "serverless"
        
        # Priority 3: If Docker available, use VM with Docker
        if analysis.docker.has_dockerfile:
            return "vm"
        
        # Default to VM
        return "vm"
    
    def _is_serverless_candidate(self, analysis: AnalysisResult) -> bool:
        """Check if the application is suitable for serverless deployment."""
        # Serverless-friendly languages
        serverless_languages = [Language.PYTHON, Language.JAVASCRIPT, Language.TYPESCRIPT, Language.GO]
        
        if analysis.language not in serverless_languages:
            return False
        
        # Check for serverless-unfriendly frameworks (stateful, heavy)
        heavy_frameworks = [Framework.DJANGO, Framework.RAILS, Framework.SPRING, Framework.NEXTJS]
        if analysis.framework in heavy_frameworks:
            return False
        
        # Don't use serverless if it needs a database provisioned
        if analysis.database.requires_provisioning:
            return False
        
        # Don't use serverless for multi-service apps
        if analysis.is_multi_service:
            return False
        
        # Simple Flask, FastAPI, Express apps are good candidates
        serverless_friendly = [Framework.FLASK, Framework.FASTAPI, Framework.EXPRESS]
        return analysis.framework in serverless_friendly
    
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
        
        return defaults.get(cloud_provider, config.cloud.region or "us-east-1")
    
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
        
        if deployment_type == "serverless":
            reasons.append("Using serverless (Lambda) for lightweight, stateless application")
        elif deployment_type == "kubernetes":
            if use_existing_k8s:
                reasons.append("Using existing Kubernetes configuration from repository")
            else:
                reasons.append("Using EKS for scalable container orchestration")
        elif use_docker:
            reasons.append("Using Dockerfile for containerized deployment on VM")
        else:
            reasons.append("Using cloud-init for direct VM deployment")
        
        reasons.append(f"Deploying to {cloud_provider.upper()} as {deployment_type}")
        
        if analysis.database.requires_provisioning:
            reasons.append(f"Database ({analysis.database.type.value}) may need separate provisioning")
        
        return ". ".join(reasons) + "."

