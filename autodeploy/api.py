"""FastAPI server for autodeploy."""

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import Optional, List
from enum import Enum
import asyncio
import uuid

from autodeploy.core.orchestrator import DeploymentOrchestrator
from autodeploy.utils.logger import logger

app = FastAPI(
    title="Autodeploy API",
    description="Automated application deployment from natural language",
    version="0.1.0"
)


class CloudProvider(str, Enum):
    aws = "aws"
    gcp = "gcp"      # Planned
    azure = "azure"  # Planned


class DeploymentRequest(BaseModel):
    """Request to deploy an application."""
    description: str = Field(
        ...,
        description="Natural language description of deployment requirements",
        example="Deploy this Flask app on AWS with a small instance"
    )
    repo_url: Optional[str] = Field(
        None,
        description="GitHub repository URL",
        example="https://github.com/user/repo"
    )
    zip_file_base64: Optional[str] = Field(
        None,
        description="Base64 encoded zip file of the repository"
    )
    cloud_provider: Optional[CloudProvider] = Field(
        None,
        description="Preferred cloud provider (detected from description if not provided)"
    )
    dry_run: bool = Field(
        False,
        description="Only analyze and plan without provisioning"
    )


class DeploymentStatus(str, Enum):
    pending = "pending"
    analyzing = "analyzing"
    planning = "planning"
    provisioning = "provisioning"
    deploying = "deploying"
    health_checking = "health_checking"
    completed = "completed"
    failed = "failed"


class DeploymentResponse(BaseModel):
    """Response with deployment status."""
    deployment_id: str
    status: DeploymentStatus
    message: str
    public_url: Optional[str] = None
    public_ip: Optional[str] = None
    logs: List[str] = []


# In-memory storage for deployments
deployments = {}


@app.post("/deploy", response_model=DeploymentResponse)
async def create_deployment(
    request: DeploymentRequest,
    background_tasks: BackgroundTasks
):
    """
    Start a new deployment.
    
    Accepts a natural language description and repository URL or zip file.
    Returns a deployment ID that can be used to track progress.
    """
    if not request.repo_url and not request.zip_file_base64:
        raise HTTPException(
            status_code=400,
            detail="Either repo_url or zip_file_base64 must be provided"
        )
    
    deployment_id = f"dep_{uuid.uuid4().hex[:12]}"
    
    deployments[deployment_id] = {
        "status": DeploymentStatus.pending,
        "message": "Deployment queued",
        "logs": [],
        "public_url": None,
        "public_ip": None,
    }
    
    # Run deployment in background
    background_tasks.add_task(
        run_deployment,
        deployment_id,
        request
    )
    
    return DeploymentResponse(
        deployment_id=deployment_id,
        status=DeploymentStatus.pending,
        message="Deployment started"
    )


@app.get("/deploy/{deployment_id}", response_model=DeploymentResponse)
async def get_deployment(deployment_id: str):
    """
    Get the status of a deployment.
    
    Returns the current status, logs, and result URL if completed.
    """
    if deployment_id not in deployments:
        raise HTTPException(status_code=404, detail="Deployment not found")
    
    dep = deployments[deployment_id]
    return DeploymentResponse(
        deployment_id=deployment_id,
        status=dep["status"],
        message=dep["message"],
        public_url=dep.get("public_url"),
        public_ip=dep.get("public_ip"),
        logs=dep.get("logs", []),
    )


@app.get("/deploy/{deployment_id}/logs")
async def stream_logs(deployment_id: str):
    """
    Stream deployment logs in real-time.
    
    Returns a Server-Sent Events stream of log messages.
    """
    if deployment_id not in deployments:
        raise HTTPException(status_code=404, detail="Deployment not found")
    
    async def log_generator():
        last_idx = 0
        while True:
            dep = deployments.get(deployment_id, {})
            logs = dep.get("logs", [])
            
            # Send new logs
            for log in logs[last_idx:]:
                yield f"data: {log}\n\n"
            last_idx = len(logs)
            
            # Check if done
            status = dep.get("status")
            if status in [DeploymentStatus.completed, DeploymentStatus.failed]:
                yield f"data: [END] Status: {status}\n\n"
                break
            
            await asyncio.sleep(1)
    
    return StreamingResponse(
        log_generator(),
        media_type="text/event-stream"
    )


@app.delete("/deploy/{deployment_id}")
async def destroy_deployment(deployment_id: str):
    """
    Destroy a deployment and clean up resources.
    
    This will run terraform destroy to remove all provisioned infrastructure.
    """
    if deployment_id not in deployments:
        raise HTTPException(status_code=404, detail="Deployment not found")
    
    from autodeploy.config import config
    from autodeploy.deployer.terraform_runner import TerraformRunner
    
    work_dir = config.deployment.work_dir / deployment_id / "terraform"
    
    if work_dir.exists():
        try:
            tf = TerraformRunner(work_dir)
            tf.destroy()
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to destroy: {e}")
    
    deployments[deployment_id]["status"] = DeploymentStatus.failed
    deployments[deployment_id]["message"] = "Destroyed"
    
    return {"message": "Deployment destroyed"}


async def run_deployment(deployment_id: str, request: DeploymentRequest):
    """Background task to run the deployment."""
    def update_status(status: DeploymentStatus, message: str):
        deployments[deployment_id]["status"] = status
        deployments[deployment_id]["message"] = message
    
    def add_log(message: str):
        deployments[deployment_id]["logs"].append(message)
    
    try:
        orchestrator = DeploymentOrchestrator()
        
        update_status(DeploymentStatus.analyzing, "Analyzing repository")
        add_log("Starting deployment...")
        
        result = orchestrator.deploy(
            description=request.description,
            repo_url=request.repo_url,
            zip_data=request.zip_file_base64,
            on_log=add_log,
            dry_run=request.dry_run,
        )
        
        if result.status == "success":
            update_status(DeploymentStatus.completed, "Deployment successful")
            deployments[deployment_id]["public_ip"] = result.public_ip
            deployments[deployment_id]["public_url"] = result.url
        else:
            update_status(DeploymentStatus.failed, result.error_message or "Deployment failed")
        
    except Exception as e:
        update_status(DeploymentStatus.failed, str(e))
        add_log(f"Error: {e}")


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}


@app.get("/")
async def root():
    """Root endpoint with API info."""
    return {
        "name": "Autodeploy API",
        "version": "0.1.0",
        "docs": "/docs",
    }

