"""Main deployment planner."""

from pathlib import Path
from typing import Optional, List

from autodeploy.models.analysis import AnalysisResult, Language, ServiceType, DatabaseType
from autodeploy.models.plan import (
    CloudProvider,
    DeploymentType,
    OrchestrationMode,
    DeploymentPlan,
    ResourceRequirements,
    NetworkConfig,
)
from autodeploy.planner.llm_planner import LLMPlanner
from autodeploy.planner.heuristic_planner import HeuristicPlanner
from autodeploy.config import config
from autodeploy.constants import INSTALL_SCRIPTS, START_COMMANDS


class DeploymentPlanner:
    """Plan deployment strategy based on repository analysis."""
    
    # Threshold for choosing K8s over Docker Compose
    K8S_SERVICE_THRESHOLD = 4
    
    def __init__(self):
        self.llm_planner = LLMPlanner()
        self.heuristic_planner = HeuristicPlanner()
    
    def plan(self, user_request: str, analysis: AnalysisResult, repo_path: Optional[Path] = None) -> DeploymentPlan:
        """
        Create a deployment plan based on user request and analysis.
        
        Args:
            user_request: Natural language deployment description
            analysis: Repository analysis result
            repo_path: Path to the repository (for LLM to read README and structure)
            
        Returns:
            DeploymentPlan with full configuration
        """
        # Handle multi-service apps differently
        if analysis.is_multi_service:
            return self._plan_multi_service(user_request, analysis, repo_path)
        
        return self._plan_single_service(user_request, analysis, repo_path)
    
    def _plan_single_service(self, user_request: str, analysis: AnalysisResult, repo_path: Optional[Path] = None) -> DeploymentPlan:
        """Plan deployment for a single-service application."""
        # Try LLM-based planning first (with repo context)
        llm_result = None
        if config.llm.api_key:
            try:
                llm_result = self.llm_planner.plan(user_request, analysis, repo_path)
            except Exception as e:
                print(f"LLM planning failed, falling back to heuristics: {e}")
        
        # Fall back to heuristic planning
        if llm_result is None:
            llm_result = self.heuristic_planner.plan(user_request, analysis)
        
        # Build complete deployment plan
        cloud_provider = CloudProvider(llm_result.get("cloud_provider", "aws"))
        deployment_type = DeploymentType(llm_result.get("deployment_type", "vm"))
        region = llm_result.get("region", config.cloud.region)
        
        # Calculate resources
        resources = self._calculate_resources(analysis)
        instance_type = llm_result.get("instance_type") or resources.get_instance_type(cloud_provider)
        
        # Determine if we should use Docker
        use_docker = llm_result.get("use_docker", analysis.docker.has_dockerfile)
        
        # Check for existing K8s config
        use_existing_k8s = llm_result.get("use_existing_k8s", analysis.kubernetes.has_k8s)
        
        # Get install script and start command
        language = analysis.language.value
        framework = analysis.framework.value
        
        install_script = self._get_install_script(language, use_docker)
        start_command = analysis.start_command or self._get_start_command(language, framework)
        
        # Create network config
        network = NetworkConfig(
            expose_port=analysis.port,
            allow_ssh=True,
            allow_http=True,
            allow_https=True,
        )
        
        return DeploymentPlan(
            cloud_provider=cloud_provider,
            deployment_type=deployment_type,
            region=region,
            resources=resources,
            instance_type=instance_type,
            use_docker=use_docker,
            use_existing_k8s=use_existing_k8s,
            network=network,
            install_script=install_script,
            start_command=start_command,
            health_check_path=llm_result.get("health_check_path", "/"),
            reasoning=llm_result.get("reasoning", "Heuristic-based decision"),
            estimated_cost_hourly=self._estimate_cost(cloud_provider, instance_type),
            estimated_deploy_time_minutes=self._estimate_deploy_time(deployment_type, use_docker),
            is_multi_service=False,
            orchestration_mode=OrchestrationMode.NONE,
        )
    
    def _plan_multi_service(self, user_request: str, analysis: AnalysisResult, repo_path: Optional[Path] = None) -> DeploymentPlan:
        """Plan deployment for a multi-service application."""
        # Try LLM-based planning first for cloud/region decisions
        llm_result = None
        if config.llm.api_key:
            try:
                llm_result = self.llm_planner.plan_multi_service(user_request, analysis)
            except Exception as e:
                print(f"LLM planning failed, falling back to heuristics: {e}")
        
        # Fall back to heuristic planning
        if llm_result is None:
            llm_result = self._heuristic_multi_service_plan(user_request, analysis)
        
        # Build deployment plan
        cloud_provider = CloudProvider(llm_result.get("cloud_provider", "aws"))
        region = llm_result.get("region", config.cloud.region)
        
        # Decide orchestration mode
        orchestration_mode = self._decide_orchestration_mode(analysis, llm_result)
        
        # Set deployment type based on orchestration
        if orchestration_mode == OrchestrationMode.KUBERNETES:
            deployment_type = DeploymentType.KUBERNETES
        else:
            deployment_type = DeploymentType.VM
        
        # Calculate resources for multi-service (needs more resources)
        resources = self._calculate_multi_service_resources(analysis)
        instance_type = llm_result.get("instance_type") or resources.get_instance_type(cloud_provider)
        
        # Collect all service ports
        service_ports = [s.port for s in analysis.services]
        
        # Create network config with all ports
        network = NetworkConfig(
            expose_port=service_ports[0] if service_ports else 80,
            allow_ssh=True,
            allow_http=True,
            allow_https=True,
            custom_ports=service_ports,
        )
        
        # Install script for Docker Compose deployment
        install_script = self._get_multi_service_install_script(orchestration_mode)
        
        # Start command for multi-service
        start_command = self._get_multi_service_start_command(orchestration_mode)
        
        reasoning = llm_result.get("reasoning", self._generate_multi_service_reasoning(
            analysis, orchestration_mode
        ))
        
        return DeploymentPlan(
            cloud_provider=cloud_provider,
            deployment_type=deployment_type,
            region=region,
            resources=resources,
            instance_type=instance_type,
            use_docker=True,  # Always use Docker for multi-service
            use_existing_k8s=analysis.kubernetes.has_k8s,
            network=network,
            install_script=install_script,
            start_command=start_command,
            health_check_path="/",
            reasoning=reasoning,
            estimated_cost_hourly=self._estimate_cost(cloud_provider, instance_type),
            estimated_deploy_time_minutes=self._estimate_multi_service_deploy_time(
                orchestration_mode, len(analysis.services)
            ),
            is_multi_service=True,
            orchestration_mode=orchestration_mode,
            service_ports=service_ports,
        )
    
    def _decide_orchestration_mode(
        self,
        analysis: AnalysisResult,
        llm_result: dict
    ) -> OrchestrationMode:
        """Decide between Docker Compose and Kubernetes for multi-service apps."""
        # If LLM explicitly recommends K8s
        if llm_result.get("orchestration") == "kubernetes":
            return OrchestrationMode.KUBERNETES
        
        # If existing K8s config, use K8s
        if analysis.kubernetes.has_k8s:
            return OrchestrationMode.KUBERNETES
        
        # Heuristics for complexity
        num_services = len(analysis.services)
        has_stateful = any(
            s.database.type != DatabaseType.NONE 
            for s in analysis.services
        )
        
        # Use K8s for complex deployments
        if num_services >= self.K8S_SERVICE_THRESHOLD:
            return OrchestrationMode.KUBERNETES
        
        # Use K8s if there are multiple stateful services
        stateful_count = sum(
            1 for s in analysis.services 
            if s.database.type != DatabaseType.NONE
        )
        if stateful_count >= 2:
            return OrchestrationMode.KUBERNETES
        
        # Default to Docker Compose for simpler deployments
        return OrchestrationMode.DOCKER_COMPOSE
    
    def _heuristic_multi_service_plan(
        self,
        user_request: str,
        analysis: AnalysisResult
    ) -> dict:
        """Generate heuristic-based plan for multi-service apps."""
        # Parse user request for cloud preference
        request_lower = user_request.lower()
        
        if "gcp" in request_lower or "google" in request_lower:
            cloud_provider = "gcp"
        elif "azure" in request_lower or "microsoft" in request_lower:
            cloud_provider = "azure"
        else:
            cloud_provider = "aws"  # Default (only fully implemented)
        
        # Determine orchestration based on complexity
        num_services = len(analysis.services)
        if num_services >= self.K8S_SERVICE_THRESHOLD:
            orchestration = "kubernetes"
        else:
            orchestration = "docker-compose"
        
        return {
            "cloud_provider": cloud_provider,
            "region": config.cloud.region or "us-east-1",
            "orchestration": orchestration,
            "reasoning": f"Multi-service app with {num_services} services. "
                        f"Using {orchestration} for orchestration.",
        }
    
    def _calculate_multi_service_resources(self, analysis: AnalysisResult) -> ResourceRequirements:
        """Calculate resource requirements for multi-service apps."""
        base_cpu = 1
        base_memory = 1024  # Start with more memory for multi-service
        base_storage = 20
        
        # Add resources per service
        for service in analysis.services:
            # Each service needs some baseline resources
            base_cpu += 0.5
            base_memory += 256
            
            # Heavy frameworks need more
            heavy_frameworks = ["django", "spring", "rails", "phoenix", "nestjs"]
            if service.framework.value in heavy_frameworks:
                base_memory += 256
            
            # Database services need more
            if service.database.type != DatabaseType.NONE:
                base_memory += 512
                base_storage += 10
        
        return ResourceRequirements(
            cpu_cores=max(2, int(base_cpu)),
            memory_mb=int(base_memory),
            storage_gb=int(base_storage),
        )
    
    def _get_multi_service_install_script(self, mode: OrchestrationMode) -> str:
        """Get install script for multi-service deployment."""
        if mode == OrchestrationMode.DOCKER_COMPOSE:
            return """
apt-get update
apt-get install -y docker.io docker-compose-v2
systemctl start docker
systemctl enable docker
"""
        elif mode == OrchestrationMode.KUBERNETES:
            return """
# Install kubectl
curl -LO "https://dl.k8s.io/release/$(curl -L -s https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl"
install -o root -g root -m 0755 kubectl /usr/local/bin/kubectl
"""
        return ""
    
    def _get_multi_service_start_command(self, mode: OrchestrationMode) -> str:
        """Get start command for multi-service deployment."""
        if mode == OrchestrationMode.DOCKER_COMPOSE:
            return "docker compose up -d"
        elif mode == OrchestrationMode.KUBERNETES:
            return "kubectl apply -f k8s/"
        return ""
    
    def _generate_multi_service_reasoning(
        self,
        analysis: AnalysisResult,
        mode: OrchestrationMode
    ) -> str:
        """Generate reasoning for multi-service deployment decision."""
        service_names = [s.name for s in analysis.services]
        service_langs = list(set(s.language.value for s in analysis.services))
        
        return (
            f"Multi-service application detected with {len(analysis.services)} services "
            f"({', '.join(service_names)}). Technologies: {', '.join(service_langs)}. "
            f"Using {mode.value} for orchestration based on complexity analysis."
        )
    
    def _estimate_multi_service_deploy_time(
        self,
        mode: OrchestrationMode,
        num_services: int
    ) -> int:
        """Estimate deployment time for multi-service apps."""
        base_time = 10 if mode == OrchestrationMode.DOCKER_COMPOSE else 20
        # Add time per service for building images
        return base_time + (num_services * 3)
    
    def _calculate_resources(self, analysis: AnalysisResult) -> ResourceRequirements:
        """Calculate resource requirements based on analysis."""
        # Base requirements
        cpu = 1
        memory = 512
        storage = 10
        
        # Adjust based on language/framework
        heavy_frameworks = ["django", "spring", "rails", "phoenix"]
        if analysis.framework.value in heavy_frameworks:
            cpu = 2
            memory = 1024
        
        # Adjust for database
        if analysis.database.requires_provisioning:
            memory += 512
            storage += 10
        
        # Adjust for Docker
        if analysis.docker.has_dockerfile:
            memory += 256
        
        return ResourceRequirements(
            cpu_cores=cpu,
            memory_mb=memory,
            storage_gb=storage,
        )
    
    def _get_install_script(self, language: str, use_docker: bool) -> str:
        """Get the install script for the language."""
        if use_docker:
            return """
apt-get update
apt-get install -y docker.io
systemctl start docker
systemctl enable docker
"""
        
        return INSTALL_SCRIPTS.get(language, "")
    
    def _get_start_command(self, language: str, framework: str) -> str:
        """Get the start command for the language/framework."""
        lang_commands = START_COMMANDS.get(language, {"default": "echo 'Unknown'"})
        return lang_commands.get(framework, lang_commands.get("default", ""))
    
    def _estimate_cost(self, provider: CloudProvider, instance_type: str) -> float:
        """Estimate hourly cost."""
        # Approximate costs (USD/hour)
        costs = {
            # AWS
            "t3.micro": 0.0104,
            "t3.small": 0.0208,
            "t3.medium": 0.0416,
            "t3.large": 0.0832,
            # GCP (planned)
            "e2-micro": 0.0084,
            "e2-small": 0.0168,
            "e2-medium": 0.0336,
            # Azure (planned)
            "Standard_B1s": 0.0104,
            "Standard_B1ms": 0.0207,
        }
        
        return costs.get(instance_type, 0.02)
    
    def _estimate_deploy_time(self, deployment_type: DeploymentType, use_docker: bool) -> int:
        """Estimate deployment time in minutes."""
        base_time = {
            DeploymentType.VM: 5,
            DeploymentType.KUBERNETES: 15,
            DeploymentType.SERVERLESS: 3,
            DeploymentType.CONTAINER: 8,
        }
        
        time = base_time.get(deployment_type, 10)
        
        if use_docker:
            time += 3
        
        return time

