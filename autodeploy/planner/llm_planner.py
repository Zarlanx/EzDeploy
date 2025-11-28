"""LLM-based deployment planner."""

import json
from typing import Dict, Any

from openai import OpenAI

from autodeploy.models.analysis import AnalysisResult
from autodeploy.config import config
from autodeploy.exceptions import LLMError


class LLMPlanner:
    """Use LLM to create deployment plans."""
    
    def __init__(self):
        if config.llm.api_key:
            self.client = OpenAI(api_key=config.llm.api_key)
        else:
            self.client = None
    
    def plan(self, user_request: str, analysis: AnalysisResult) -> Dict[str, Any]:
        """
        Use LLM to create a deployment plan.
        
        Args:
            user_request: Natural language deployment description
            analysis: Repository analysis result
            
        Returns:
            Dictionary with deployment configuration
        """
        if not self.client:
            raise LLMError("OpenAI API key not configured")
        
        prompt = self._build_prompt(user_request, analysis)
        
        try:
            response = self.client.chat.completions.create(
                model=config.llm.model,
                messages=[
                    {
                        "role": "system",
                        "content": """You are an expert DevOps engineer. Analyze deployment requirements 
                        and return a JSON object with the optimal deployment strategy. Be practical and 
                        cost-effective. Consider the repository analysis carefully."""
                    },
                    {"role": "user", "content": prompt}
                ],
                response_format={"type": "json_object"},
                temperature=config.llm.temperature,
                max_tokens=config.llm.max_tokens,
            )
            
            content = response.choices[0].message.content
            return json.loads(content)
            
        except Exception as e:
            raise LLMError(f"LLM request failed: {str(e)}")
    
    def plan_multi_service(self, user_request: str, analysis: AnalysisResult) -> Dict[str, Any]:
        """
        Use LLM to create a deployment plan for multi-service apps.
        
        Args:
            user_request: Natural language deployment description
            analysis: Repository analysis result with multiple services
            
        Returns:
            Dictionary with deployment configuration
        """
        if not self.client:
            raise LLMError("OpenAI API key not configured")
        
        prompt = self._build_multi_service_prompt(user_request, analysis)
        
        try:
            response = self.client.chat.completions.create(
                model=config.llm.model,
                messages=[
                    {
                        "role": "system",
                        "content": """You are an expert DevOps engineer specializing in multi-service 
                        and microservice deployments. Analyze the multi-service repository and recommend 
                        the optimal orchestration strategy. Consider service dependencies, resource needs,
                        and operational complexity."""
                    },
                    {"role": "user", "content": prompt}
                ],
                response_format={"type": "json_object"},
                temperature=config.llm.temperature,
                max_tokens=config.llm.max_tokens,
            )
            
            content = response.choices[0].message.content
            return json.loads(content)
            
        except Exception as e:
            raise LLMError(f"LLM request failed: {str(e)}")
    
    def _build_prompt(self, user_request: str, analysis: AnalysisResult) -> str:
        """Build the prompt for the LLM."""
        return f"""
User deployment request: {user_request}

Repository analysis:
- App name: {analysis.repo_name}
- Language: {analysis.language.value}
- Framework: {analysis.framework.value}
- Port: {analysis.port}
- Start command: {analysis.start_command}
- Has Dockerfile: {analysis.docker.has_dockerfile}
- Has Docker Compose: {analysis.docker.has_compose}
- Has Kubernetes config: {analysis.kubernetes.has_k8s}
- Has Helm chart: {analysis.kubernetes.has_helm}
- K8s manifests: {len(analysis.kubernetes.manifests)} files
- Database type: {analysis.database.type.value}
- Database requires provisioning: {analysis.database.requires_provisioning}
- Confidence score: {analysis.confidence}
- Warnings: {analysis.warnings}

IMPORTANT RULES:
1. If the repo has Kubernetes configs (has_k8s=True), prefer kubernetes deployment type
2. If the repo has a Dockerfile, prefer using Docker
3. For simple apps without Docker/K8s, use VM deployment with cloud-init
4. Choose cost-effective instance types for small apps
5. Match the cloud provider mentioned in the user request if specified

Return a JSON object with these exact fields:
{{
    "cloud_provider": "aws" | "gcp" | "azure",
    "deployment_type": "vm" | "kubernetes" | "serverless" | "container",
    "region": "region code (e.g., us-east-1)",
    "instance_type": "instance type (e.g., t3.micro for AWS)",
    "use_docker": true | false,
    "use_existing_k8s": true | false,
    "health_check_path": "/" | "/health" | "/api/health",
    "reasoning": "brief explanation of why this strategy was chosen"
}}
"""
    
    def _build_multi_service_prompt(self, user_request: str, analysis: AnalysisResult) -> str:
        """Build the prompt for multi-service deployment planning."""
        # Build service descriptions
        service_descriptions = []
        for service in analysis.services:
            desc = f"  - {service.name}: {service.language.value}/{service.framework.value} on port {service.port}"
            if service.depends_on:
                desc += f" (depends on: {', '.join(service.depends_on)})"
            if service.database.type.value != "none":
                desc += f" [uses {service.database.type.value}]"
            service_descriptions.append(desc)
        
        services_text = "\n".join(service_descriptions)
        
        return f"""
User deployment request: {user_request}

MULTI-SERVICE REPOSITORY DETECTED

Repository: {analysis.repo_name}
Number of services: {len(analysis.services)}

Services detected:
{services_text}

Existing configurations:
- Has Docker Compose: {analysis.docker.has_compose}
- Has Kubernetes config: {analysis.kubernetes.has_k8s}
- Has Helm chart: {analysis.kubernetes.has_helm}

DECISION GUIDELINES:
1. For 2-3 simple services without state: prefer "docker-compose" (single VM, lower cost)
2. For 4+ services or complex dependencies: prefer "kubernetes" (better scaling)
3. For services with multiple databases: prefer "kubernetes" (better for stateful workloads)
4. If existing K8s configs exist: prefer "kubernetes"
5. Match cloud provider from user request if specified

Return a JSON object with these exact fields:
{{
    "cloud_provider": "aws" | "gcp" | "azure",
    "region": "region code (e.g., us-east-1)",
    "orchestration": "docker-compose" | "kubernetes",
    "instance_type": "instance type (larger for multi-service, e.g., t3.medium for AWS)",
    "reasoning": "explanation of orchestration choice and why"
}}
"""

