"""Main deployment orchestrator."""

import asyncio
import uuid
from pathlib import Path
from typing import Optional, Callable
from datetime import datetime

from autodeploy.config import config
from autodeploy.input.git_handler import GitHandler
from autodeploy.input.zip_handler import ZipHandler
from autodeploy.analyzer.repo_analyzer import RepoAnalyzer
from autodeploy.planner.deployment_planner import DeploymentPlanner
from autodeploy.terraform.generator import TerraformGenerator
from autodeploy.deployer.executor import Deployer
from autodeploy.deployer.health_checker import HealthChecker
from autodeploy.deployer.kubernetes_deployer import KubernetesDeployer
from autodeploy.containerizer.dockerfile_generator import DockerfileGenerator
from autodeploy.containerizer.compose_generator import ComposeGenerator
from autodeploy.utils.logger import logger
from autodeploy.utils.cleanup import DeploymentRollback
from autodeploy.models.result import DeploymentResult
from autodeploy.models.plan import DeploymentType, OrchestrationMode
from autodeploy.exceptions import AutodeployError


class DeploymentOrchestrator:
    """Main orchestrator for the deployment pipeline."""
    
    def __init__(self):
        self.git_handler = GitHandler()
        self.zip_handler = ZipHandler()
        self.analyzer = RepoAnalyzer()
        self.planner = DeploymentPlanner()
        self.generator = TerraformGenerator()
        self.health_checker = HealthChecker()
        self.dockerfile_generator = DockerfileGenerator()
        self.compose_generator = ComposeGenerator()
    
    def deploy(
        self,
        description: str,
        repo_url: Optional[str] = None,
        zip_data: Optional[str] = None,
        zip_path: Optional[str] = None,
        on_log: Optional[Callable[[str], None]] = None,
        dry_run: bool = False
    ) -> DeploymentResult:
        """
        Execute the full deployment pipeline.
        
        Args:
            description: Natural language deployment description
            repo_url: GitHub repository URL
            zip_data: Base64 encoded zip file
            zip_path: Path to local zip file
            on_log: Callback for log messages
            dry_run: If True, only plan without applying
            
        Returns:
            DeploymentResult with deployment information
        """
        deployment_id = f"deploy_{uuid.uuid4().hex[:8]}"
        logger.set_deployment_id(deployment_id)
        started_at = datetime.now()
        
        def log(message: str):
            logger.info(message)
            if on_log:
                on_log(message)
        
        # Setup work directory
        work_dir = config.deployment.work_dir / deployment_id
        work_dir.mkdir(parents=True, exist_ok=True)
        
        rollback = DeploymentRollback(work_dir)
        
        try:
            # Phase 1: Get repository
            with logger.phase_context("input"):
                log("Fetching repository...")
                
                if repo_url:
                    # Check if repo_url is a local path
                    local_path = Path(repo_url)
                    if local_path.exists() and local_path.is_dir():
                        # Use local directory directly (copy to work dir for consistency)
                        import shutil
                        dest_path = work_dir / "repo"
                        shutil.copytree(str(local_path), str(dest_path), dirs_exist_ok=True)
                        repo_path = dest_path
                        log(f"Using local directory: {repo_url}")
                    else:
                        # Assume it's a git URL
                        repo_path = self.git_handler.clone(repo_url, work_dir / "repo")
                elif zip_data:
                    repo_path = self.zip_handler.extract(zip_data, work_dir / "repo")
                elif zip_path:
                    repo_path = self.zip_handler.extract_from_file(
                        Path(zip_path), work_dir / "repo"
                    )
                else:
                    raise ValueError("No repository provided. Specify repo_url, zip_data, or zip_path.")
                
                rollback.save_checkpoint("repo_cloned", {"repo_path": str(repo_path)})
                log(f"Repository ready at {repo_path}")
            
            # Phase 2: Analyze repository
            with logger.phase_context("analysis"):
                log("Analyzing repository...")
                analysis = self.analyzer.analyze(str(repo_path))
                log(f"Detected: {analysis.language.value} / {analysis.framework.value}")
                log(f"Port: {analysis.port}")
                
                if analysis.start_command:
                    log(f"Start command: {analysis.start_command}")
                
                if analysis.is_multi_service:
                    log(f"Multi-service repository detected with {len(analysis.services)} services:")
                    for service in analysis.services:
                        log(f"  - {service.name}: {service.language.value}/{service.framework.value} (port {service.port})")
                
                if analysis.docker.has_dockerfile:
                    log("Found Dockerfile")
                
                if analysis.docker.has_compose:
                    log("Found docker-compose.yml")
                
                if analysis.kubernetes.has_k8s:
                    log(f"Found Kubernetes config with {len(analysis.kubernetes.manifests)} manifests")
                
                for warning in analysis.warnings:
                    log(f"Warning: {warning}")
            
            # Phase 2.5: Auto-containerization for multi-service apps
            if analysis.is_multi_service and not analysis.docker.has_compose:
                with logger.phase_context("containerization"):
                    log("Auto-generating container configurations...")
                    
                    # Generate Dockerfiles for services without them
                    generated_dockerfiles = self.dockerfile_generator.generate_for_services(
                        analysis.services, repo_path
                    )
                    
                    if generated_dockerfiles:
                        log(f"Generated Dockerfiles for: {', '.join(generated_dockerfiles.keys())}")
                    
                    # Generate docker-compose.yml
                    compose_content = self.compose_generator.generate(
                        analysis.services,
                        repo_path=repo_path
                    )
                    log("Generated docker-compose.yml with service linking")
                    
                    # Update analysis to reflect new configs
                    analysis.docker.has_compose = True
                    analysis.docker.compose_path = str(repo_path / "docker-compose.yml")
            
            # Phase 3: Create deployment plan
            with logger.phase_context("planning"):
                log("Creating deployment plan...")
                plan = self.planner.plan(description, analysis)
                log(f"Strategy: {plan.deployment_type.value} on {plan.cloud_provider.value}")
                log(f"Instance: {plan.instance_type}")
                log(f"Region: {plan.region}")
                
                if plan.is_multi_service:
                    log(f"Orchestration: {plan.orchestration_mode.value}")
                    log(f"Services ports: {plan.service_ports}")
                
                log(f"Reasoning: {plan.reasoning}")
            
            # Phase 4: Generate Terraform
            with logger.phase_context("terraform_generation"):
                log("Generating infrastructure code...")
                tf_dir = work_dir / "terraform"
                self.generator.generate(plan, analysis, tf_dir)
                log(f"Terraform files generated in {tf_dir}")
            
            # Dry run - stop here
            if dry_run:
                log("Dry run complete - no infrastructure provisioned")
                return DeploymentResult(
                    deployment_id=deployment_id,
                    status="dry_run",
                    port=analysis.port,
                    cloud_provider=plan.cloud_provider.value,
                    region=plan.region,
                    started_at=started_at,
                    completed_at=datetime.now(),
                    duration_seconds=(datetime.now() - started_at).total_seconds(),
                )
            
            # Phase 5: Deploy infrastructure
            with logger.phase_context("deployment"):
                log("Provisioning infrastructure...")
                deployer = Deployer(tf_dir)
                
                result = deployer.deploy(repo_url or "", on_log=log)
                
                rollback.save_checkpoint("terraform_applied", {"work_dir": str(tf_dir)})
                
                public_ip = result.get("public_ip")
                app_url = result.get("app_url")
                
                log(f"Infrastructure ready! Public IP: {public_ip}")
            
            # Phase 6: Deploy to Kubernetes (if applicable)
            if plan.deployment_type == DeploymentType.KUBERNETES and plan.use_existing_k8s:
                with logger.phase_context("kubernetes_deployment"):
                    log("Deploying to Kubernetes cluster...")
                    
                    # Get cluster name from Terraform output
                    cluster_name = result.get("outputs", {}).get("cluster_name", {}).get("value")
                    
                    if cluster_name:
                        k8s_deployer = KubernetesDeployer(
                            cluster_name=cluster_name,
                            region=plan.region,
                            provider=plan.cloud_provider.value
                        )
                        
                        if analysis.kubernetes.has_helm:
                            log("Deploying Helm chart...")
                            k8s_deployer.deploy_helm(
                                analysis.kubernetes.helm_path,
                                analysis.repo_name
                            )
                        else:
                            log("Applying Kubernetes manifests...")
                            k8s_deployer.deploy_manifests(
                                analysis.kubernetes.k8s_path,
                                analysis.kubernetes.manifests
                            )
                        
                        # Get service URL
                        service_url = k8s_deployer.get_service_url()
                        if service_url:
                            app_url = f"http://{service_url}"
                            log(f"Kubernetes service URL: {app_url}")
            
            # Phase 7: Health check
            with logger.phase_context("health_check"):
                if public_ip:
                    url = app_url or f"http://{public_ip}:{analysis.port}"
                    log(f"Waiting for application to be healthy at {url}...")
                    
                    try:
                        self.health_checker.wait_for_healthy_sync(
                            url,
                            health_path=plan.health_check_path
                        )
                        log("Application is healthy!")
                    except Exception as e:
                        log(f"Health check warning: {e}")
                        log("Application may still be starting up...")
            
            # Success!
            completed_at = datetime.now()
            final_url = app_url or (f"http://{public_ip}:{analysis.port}" if public_ip else None)
            
            logger.deployment_complete(public_ip or "", final_url or "")
            log(f"Deployment complete! Access your app at: {final_url}")
            
            return DeploymentResult(
                deployment_id=deployment_id,
                status="success",
                public_ip=public_ip,
                url=final_url,
                port=analysis.port,
                cloud_provider=plan.cloud_provider.value,
                region=plan.region,
                instance_id=result.get("instance_id"),
                terraform_output=result.get("outputs", {}),
                started_at=started_at,
                completed_at=completed_at,
                duration_seconds=(completed_at - started_at).total_seconds(),
            )
            
        except AutodeployError as e:
            logger.error(f"Deployment failed: {e.message}", details=e.details)
            
            if config.deployment.cleanup_on_failure:
                log("Cleaning up failed deployment...")
                rollback.rollback_all()
            
            return DeploymentResult(
                deployment_id=deployment_id,
                status="failed",
                error_message=e.message,
                started_at=started_at,
                completed_at=datetime.now(),
                duration_seconds=(datetime.now() - started_at).total_seconds(),
            )
            
        except Exception as e:
            logger.error(f"Unexpected error: {e}")
            
            if config.deployment.cleanup_on_failure:
                rollback.rollback_all()
            
            return DeploymentResult(
                deployment_id=deployment_id,
                status="failed",
                error_message=str(e),
                started_at=started_at,
                completed_at=datetime.now(),
                duration_seconds=(datetime.now() - started_at).total_seconds(),
            )

