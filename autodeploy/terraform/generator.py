"""Terraform configuration generator."""

import os
from pathlib import Path
from typing import Optional

from jinja2 import Environment, FileSystemLoader, select_autoescape

from autodeploy.models.analysis import AnalysisResult
from autodeploy.models.plan import DeploymentPlan, CloudProvider, DeploymentType, OrchestrationMode
from autodeploy.constants import AWS_AMIS


class TerraformGenerator:
    """Generate Terraform configurations from templates."""
    
    def __init__(self):
        # Get the templates directory path
        self.templates_dir = Path(__file__).parent / "templates"
        
        # Set up Jinja2 environment
        self.env = Environment(
            loader=FileSystemLoader(str(self.templates_dir)),
            autoescape=select_autoescape(['html', 'xml']),
            trim_blocks=True,
            lstrip_blocks=True,
        )
    
    def generate(
        self,
        plan: DeploymentPlan,
        analysis: AnalysisResult,
        output_dir: Path
    ) -> Path:
        """
        Generate Terraform configuration files.
        
        Args:
            plan: Deployment plan
            analysis: Repository analysis
            output_dir: Directory to write Terraform files
            
        Returns:
            Path to the generated main.tf file
        """
        # Ensure output directory exists
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Select template based on provider, deployment type, and orchestration mode
        template_name = self._get_template_name(
            plan.cloud_provider,
            plan.deployment_type,
            plan.orchestration_mode
        )
        
        # Prepare template variables
        variables = self._prepare_variables(plan, analysis)
        
        # Render main.tf
        template = self.env.get_template(template_name)
        tf_content = template.render(**variables)
        
        main_tf_path = output_dir / "main.tf"
        main_tf_path.write_text(tf_content)
        
        # Generate variables.tf
        self._generate_variables_tf(output_dir, variables)
        
        # Generate terraform.tfvars
        self._generate_tfvars(output_dir, variables)
        
        return main_tf_path
    
    def _get_template_name(
        self,
        provider: CloudProvider,
        deployment_type: DeploymentType,
        orchestration_mode: OrchestrationMode = OrchestrationMode.NONE
    ) -> str:
        """Get the template filename based on provider, type, and orchestration mode."""
        # Use Docker Compose template for multi-service deployments
        if orchestration_mode == OrchestrationMode.DOCKER_COMPOSE:
            compose_templates = {
                CloudProvider.AWS: "aws/vm-compose.tf.j2",
                CloudProvider.GCP: "gcp/vm.tf.j2",  # Use standard VM, Docker Compose handled separately
                CloudProvider.AZURE: "azure/vm.tf.j2",
            }
            return compose_templates.get(provider, "aws/vm-compose.tf.j2")
        
        template_map = {
            (CloudProvider.AWS, DeploymentType.VM): "aws/vm.tf.j2",
            (CloudProvider.AWS, DeploymentType.KUBERNETES): "aws/eks.tf.j2",
            (CloudProvider.GCP, DeploymentType.VM): "gcp/vm.tf.j2",
            (CloudProvider.GCP, DeploymentType.KUBERNETES): "gcp/gke.tf.j2",
            (CloudProvider.AZURE, DeploymentType.VM): "azure/vm.tf.j2",
        }
        
        # Default to AWS VM
        return template_map.get((provider, deployment_type), "aws/vm.tf.j2")
    
    def _prepare_variables(self, plan: DeploymentPlan, analysis: AnalysisResult) -> dict:
        """Prepare variables for template rendering."""
        # Get AMI for the region
        ami_id = AWS_AMIS.get(plan.region, AWS_AMIS["us-east-1"])
        
        # Sanitize app name for resource naming
        app_name = self._sanitize_name(analysis.repo_name)
        
        # Prepare service info for multi-service deployments
        services = []
        if analysis.is_multi_service:
            for service in analysis.services:
                services.append({
                    "name": service.name,
                    "port": service.port,
                    "language": service.language.value,
                    "framework": service.framework.value,
                })
        
        return {
            # App info
            "app_name": app_name,
            "repo_url": "",  # Will be set during deployment
            "repo_name": analysis.repo_name,
            
            # Cloud config
            "region": plan.region,
            "instance_type": plan.instance_type,
            "ami_id": ami_id,
            "machine_type": plan.instance_type,  # GCP
            "image": "ubuntu-os-cloud/ubuntu-2204-lts",  # GCP
            "vm_size": plan.instance_type,  # Azure
            "disk_size_gb": plan.resources.storage_gb,
            "storage_gb": plan.resources.storage_gb,
            
            # Network
            "port": plan.network.expose_port,
            "expose_https": plan.network.allow_https,
            "allow_ssh": plan.network.allow_ssh,
            
            # Deployment
            "use_docker": plan.use_docker,
            "install_script": plan.install_script,
            "install_deps_command": analysis.install_command or "",
            "start_command": plan.start_command,
            
            # Language specific
            "language": analysis.language.value,
            "framework": analysis.framework.value,
            
            # Multi-service specific
            "is_multi_service": plan.is_multi_service,
            "orchestration_mode": plan.orchestration_mode.value,
            "service_ports": plan.service_ports,
            "services": services,
        }
    
    def _sanitize_name(self, name: str) -> str:
        """Sanitize name for use in cloud resource names."""
        import re
        # Replace non-alphanumeric with hyphen
        name = re.sub(r'[^a-zA-Z0-9]', '-', name)
        # Remove consecutive hyphens
        name = re.sub(r'-+', '-', name)
        # Remove leading/trailing hyphens
        name = name.strip('-')
        # Lowercase
        name = name.lower()
        # Limit length
        return name[:50]
    
    def _generate_variables_tf(self, output_dir: Path, variables: dict):
        """Generate variables.tf file."""
        variables_content = '''
variable "app_name" {
  description = "Application name"
  type        = string
  default     = "%(app_name)s"
}

variable "region" {
  description = "Cloud region"
  type        = string
  default     = "%(region)s"
}

variable "instance_type" {
  description = "Instance type"
  type        = string
  default     = "%(instance_type)s"
}

variable "port" {
  description = "Application port"
  type        = number
  default     = %(port)s
}

variable "repo_url" {
  description = "Repository URL to deploy"
  type        = string
  default     = ""
}
''' % variables
        
        (output_dir / "variables.tf").write_text(variables_content)
    
    def _generate_tfvars(self, output_dir: Path, variables: dict):
        """Generate terraform.tfvars file."""
        tfvars_content = f'''
app_name      = "{variables['app_name']}"
region        = "{variables['region']}"
instance_type = "{variables['instance_type']}"
port          = {variables['port']}
'''
        
        (output_dir / "terraform.tfvars").write_text(tfvars_content)

