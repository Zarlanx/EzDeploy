"""Kubernetes deployment handler."""

import subprocess
from pathlib import Path
from typing import List, Optional

from autodeploy.exceptions import DeploymentError


class KubernetesDeployer:
    """Deploy applications to Kubernetes."""
    
    def __init__(self, cluster_name: str, region: str, provider: str = "aws"):
        """
        Initialize the Kubernetes deployer.
        
        Args:
            cluster_name: Name of the Kubernetes cluster
            region: Cloud region
            provider: Cloud provider (aws, gcp, azure)
        """
        self.cluster_name = cluster_name
        self.region = region
        self.provider = provider
    
    def configure_kubectl(self):
        """Configure kubectl to use the cluster."""
        if self.provider == "aws":
            cmd = [
                "aws", "eks", "update-kubeconfig",
                "--name", self.cluster_name,
                "--region", self.region
            ]
        elif self.provider == "gcp":
            cmd = [
                "gcloud", "container", "clusters", "get-credentials",
                self.cluster_name,
                "--region", self.region
            ]
        elif self.provider == "azure":
            cmd = [
                "az", "aks", "get-credentials",
                "--name", self.cluster_name,
                "--resource-group", f"autodeploy-{self.cluster_name}-rg"
            ]
        else:
            raise DeploymentError(f"Unsupported provider: {self.provider}")
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode != 0:
            raise DeploymentError(
                "Failed to configure kubectl",
                details={"stderr": result.stderr}
            )
    
    def deploy_manifests(self, k8s_path: str, manifests: List[str] = None):
        """
        Apply Kubernetes manifests from repo.
        
        Args:
            k8s_path: Path to Kubernetes manifests directory
            manifests: Optional list of specific manifest files
        """
        self.configure_kubectl()
        
        if manifests:
            # Apply specific manifests
            for manifest in manifests:
                self._apply_manifest(manifest)
        elif k8s_path:
            # Apply entire directory
            self._apply_manifest(k8s_path)
    
    def deploy_helm(self, helm_path: str, release_name: str, values_file: Optional[str] = None):
        """
        Deploy using Helm chart.
        
        Args:
            helm_path: Path to Helm chart
            release_name: Helm release name
            values_file: Optional custom values file
        """
        self.configure_kubectl()
        
        cmd = [
            "helm", "upgrade", "--install",
            release_name, helm_path,
            "--wait", "--timeout", "5m"
        ]
        
        if values_file:
            cmd.extend(["-f", values_file])
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode != 0:
            raise DeploymentError(
                "Helm deployment failed",
                details={"stderr": result.stderr}
            )
    
    def get_service_url(self, service_name: str = "app", namespace: str = "default") -> str:
        """
        Get the LoadBalancer URL for a service.
        
        Args:
            service_name: Name of the Kubernetes service
            namespace: Kubernetes namespace
            
        Returns:
            Service URL or IP
        """
        cmd = [
            "kubectl", "get", "svc", service_name,
            "-n", namespace,
            "-o", "jsonpath={.status.loadBalancer.ingress[0].hostname}"
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        hostname = result.stdout.strip()
        if hostname:
            return hostname
        
        # Try IP instead of hostname
        cmd[-1] = "{.status.loadBalancer.ingress[0].ip}"
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        return result.stdout.strip()
    
    def get_pods_status(self, label_selector: str = None, namespace: str = "default") -> List[dict]:
        """
        Get status of pods.
        
        Args:
            label_selector: Label selector for filtering pods
            namespace: Kubernetes namespace
            
        Returns:
            List of pod statuses
        """
        cmd = ["kubectl", "get", "pods", "-n", namespace, "-o", "json"]
        
        if label_selector:
            cmd.extend(["-l", label_selector])
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode != 0:
            return []
        
        import json
        try:
            data = json.loads(result.stdout)
            return [
                {
                    "name": item["metadata"]["name"],
                    "status": item["status"]["phase"],
                    "ready": all(
                        c.get("ready", False)
                        for c in item["status"].get("containerStatuses", [])
                    )
                }
                for item in data.get("items", [])
            ]
        except (json.JSONDecodeError, KeyError):
            return []
    
    def _apply_manifest(self, path: str):
        """Apply a single manifest or directory."""
        cmd = ["kubectl", "apply", "-f", path]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode != 0:
            raise DeploymentError(
                f"Failed to apply manifest: {path}",
                details={"stderr": result.stderr}
            )

