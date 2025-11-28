"""Kubernetes configuration detector."""

import glob as glob_module
from pathlib import Path
from typing import List

from autodeploy.models.analysis import KubernetesConfig
from autodeploy.constants import K8S_INDICATORS


class KubernetesDetector:
    """Detect Kubernetes configuration in repository."""
    
    def detect(self, repo_path: str) -> KubernetesConfig:
        """
        Detect Kubernetes configuration in a repository.
        
        Args:
            repo_path: Path to the repository
            
        Returns:
            KubernetesConfig with detected information
        """
        path = Path(repo_path)
        
        config = KubernetesConfig()
        
        # Check for k8s directories
        for dir_name in K8S_INDICATORS["directories"]:
            dir_path = path / dir_name
            if dir_path.is_dir():
                config.has_k8s = True
                config.k8s_path = str(dir_path)
                config.manifests = self._find_manifests(dir_path)
                break
        
        # Check for Helm chart
        if (path / "Chart.yaml").exists():
            config.has_helm = True
            config.helm_path = str(path)
        elif (path / "helm" / "Chart.yaml").exists():
            config.has_helm = True
            config.helm_path = str(path / "helm")
        elif (path / "charts").is_dir():
            # Check for charts subdirectory
            for chart_dir in (path / "charts").iterdir():
                if (chart_dir / "Chart.yaml").exists():
                    config.has_helm = True
                    config.helm_path = str(chart_dir)
                    break
        
        # Check for standalone k8s files in root
        if not config.has_k8s:
            root_manifests = []
            for file_pattern in K8S_INDICATORS["files"]:
                matching_files = list(path.glob(file_pattern))
                root_manifests.extend(str(f) for f in matching_files)
            
            if root_manifests:
                config.has_k8s = True
                config.manifests = root_manifests
        
        # Parse manifests to find services and deployments
        if config.manifests:
            config.services = self._find_services(config.manifests)
            config.deployments = self._find_deployments(config.manifests)
            config.ingress = self._find_ingress(config.manifests)
        
        return config
    
    def _find_manifests(self, k8s_dir: Path) -> List[str]:
        """Find all Kubernetes manifest files in a directory."""
        manifests = []
        
        for ext in ["*.yaml", "*.yml"]:
            for manifest in k8s_dir.glob(ext):
                manifests.append(str(manifest))
            # Also check subdirectories
            for manifest in k8s_dir.glob(f"**/{ext}"):
                if str(manifest) not in manifests:
                    manifests.append(str(manifest))
        
        return manifests
    
    def _find_services(self, manifests: List[str]) -> List[str]:
        """Find service names from manifest files."""
        services = []
        
        for manifest in manifests:
            try:
                content = Path(manifest).read_text()
                if "kind: Service" in content:
                    # Extract service name
                    import re
                    match = re.search(r'name:\s*([^\s\n]+)', content)
                    if match:
                        services.append(match.group(1))
            except (IOError, UnicodeDecodeError):
                continue
        
        return services
    
    def _find_deployments(self, manifests: List[str]) -> List[str]:
        """Find deployment names from manifest files."""
        deployments = []
        
        for manifest in manifests:
            try:
                content = Path(manifest).read_text()
                if "kind: Deployment" in content:
                    # Extract deployment name
                    import re
                    match = re.search(r'name:\s*([^\s\n]+)', content)
                    if match:
                        deployments.append(match.group(1))
            except (IOError, UnicodeDecodeError):
                continue
        
        return deployments
    
    def _find_ingress(self, manifests: List[str]) -> str:
        """Find ingress configuration from manifest files."""
        for manifest in manifests:
            try:
                content = Path(manifest).read_text()
                if "kind: Ingress" in content:
                    return manifest
            except (IOError, UnicodeDecodeError):
                continue
        
        return None

