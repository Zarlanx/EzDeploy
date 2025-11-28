"""Exception classes for autodeploy."""


class AutodeployError(Exception):
    """Base exception for all autodeploy errors."""
    def __init__(self, message: str, details: dict = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class AnalysisError(AutodeployError):
    """Error during repository analysis."""
    pass


class UnsupportedLanguageError(AnalysisError):
    """Language not supported."""
    pass


class MissingDependencyFileError(AnalysisError):
    """No dependency file found."""
    pass


class PlanningError(AutodeployError):
    """Error during deployment planning."""
    pass


class InsufficientInfoError(PlanningError):
    """Not enough information to create plan."""
    pass


class LLMError(PlanningError):
    """Error communicating with LLM."""
    pass


class TerraformError(AutodeployError):
    """Error during Terraform operations."""
    pass


class TerraformInitError(TerraformError):
    """Terraform init failed."""
    pass


class TerraformPlanError(TerraformError):
    """Terraform plan failed."""
    pass


class TerraformApplyError(TerraformError):
    """Terraform apply failed."""
    pass


class DeploymentError(AutodeployError):
    """Error during deployment."""
    pass


class HealthCheckError(DeploymentError):
    """Application health check failed."""
    pass


class TimeoutError(DeploymentError):
    """Operation timed out."""
    pass


class CleanupError(AutodeployError):
    """Error during cleanup."""
    pass


class InputError(AutodeployError):
    """Error with input (repo URL, zip file, etc.)."""
    pass


class GitCloneError(InputError):
    """Error cloning git repository."""
    pass

