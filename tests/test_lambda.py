"""Tests for Lambda/serverless deployment."""

import pytest
from pathlib import Path
import tempfile
import shutil

from autodeploy.analyzer.repo_analyzer import RepoAnalyzer
from autodeploy.planner.heuristic_planner import HeuristicPlanner
from autodeploy.planner.deployment_planner import DeploymentPlanner
from autodeploy.terraform.generator import TerraformGenerator
from autodeploy.models.analysis import Language, Framework
from autodeploy.models.plan import CloudProvider, DeploymentType


class TestLambdaDetection:
    """Test serverless deployment detection."""
    
    @pytest.fixture
    def lambda_app(self, tmp_path):
        """Create a simple Lambda-compatible Python app."""
        # Create main.py with Lambda handler
        main_py = tmp_path / "main.py"
        main_py.write_text('''
import json

def handler(event, context):
    """Lambda handler function."""
    return {
        "statusCode": 200,
        "body": json.dumps({"message": "Hello from Lambda!"})
    }
''')
        
        # Create requirements.txt
        reqs = tmp_path / "requirements.txt"
        reqs.write_text("# No external dependencies\n")
        
        return tmp_path
    
    @pytest.fixture
    def fastapi_app(self, tmp_path):
        """Create a FastAPI app (good Lambda candidate)."""
        main_py = tmp_path / "main.py"
        main_py.write_text('''
from fastapi import FastAPI

app = FastAPI()

@app.get("/")
def read_root():
    return {"message": "Hello World"}
''')
        
        reqs = tmp_path / "requirements.txt"
        reqs.write_text("fastapi\nuvicorn\nmangum\n")
        
        return tmp_path
    
    @pytest.fixture
    def django_app(self, tmp_path):
        """Create a Django app (not good for Lambda)."""
        # Create manage.py (Django indicator)
        manage_py = tmp_path / "manage.py"
        manage_py.write_text('#!/usr/bin/env python\nimport sys\n')
        
        reqs = tmp_path / "requirements.txt"
        reqs.write_text("django\npsycopg2\n")
        
        return tmp_path
    
    def test_lambda_request_detection(self):
        """Test that Lambda is chosen when explicitly requested."""
        planner = HeuristicPlanner()
        
        # Test various Lambda request phrases
        lambda_requests = [
            "deploy as lambda",
            "deploy to AWS Lambda",
            "serverless deployment",
            "deploy as a function",
        ]
        
        for request in lambda_requests:
            result = planner._detect_deployment_type_from_request(request)
            assert result == "serverless", f"Failed for: {request}"
    
    def test_kubernetes_request_detection(self):
        """Test that Kubernetes is chosen when explicitly requested."""
        planner = HeuristicPlanner()
        
        k8s_requests = [
            "deploy to kubernetes",
            "deploy on EKS",
            "deploy to k8s cluster",
        ]
        
        for request in k8s_requests:
            result = planner._detect_deployment_type_from_request(request)
            assert result == "kubernetes", f"Failed for: {request}"
    
    def test_fastapi_is_serverless_candidate(self, fastapi_app):
        """Test that FastAPI apps are identified as serverless candidates."""
        analyzer = RepoAnalyzer()
        planner = HeuristicPlanner()
        
        analysis = analyzer.analyze(str(fastapi_app))
        
        assert analysis.language == Language.PYTHON
        assert analysis.framework == Framework.FASTAPI
        assert planner._is_serverless_candidate(analysis) == True
    
    def test_django_not_serverless_candidate(self, django_app):
        """Test that Django apps are NOT identified as serverless candidates."""
        analyzer = RepoAnalyzer()
        planner = HeuristicPlanner()
        
        analysis = analyzer.analyze(str(django_app))
        
        assert analysis.language == Language.PYTHON
        assert analysis.framework == Framework.DJANGO
        assert planner._is_serverless_candidate(analysis) == False


class TestLambdaTemplateGeneration:
    """Test Lambda Terraform template generation."""
    
    @pytest.fixture
    def lambda_app(self, tmp_path):
        """Create a simple Lambda app."""
        main_py = tmp_path / "main.py"
        main_py.write_text('''
import json

def handler(event, context):
    return {"statusCode": 200, "body": "Hello"}
''')
        
        reqs = tmp_path / "requirements.txt"
        reqs.write_text("")
        
        return tmp_path
    
    def test_lambda_template_selection(self):
        """Test that Lambda template is selected for serverless."""
        generator = TerraformGenerator()
        
        template = generator._get_template_name(
            CloudProvider.AWS,
            DeploymentType.SERVERLESS
        )
        
        assert template == "aws/lambda.tf.j2"
    
    def test_lambda_terraform_generation(self, lambda_app):
        """Test that Lambda Terraform is generated correctly."""
        analyzer = RepoAnalyzer()
        planner = DeploymentPlanner()
        generator = TerraformGenerator()
        
        # Analyze
        analysis = analyzer.analyze(str(lambda_app))
        
        # Plan with Lambda request
        plan = planner.plan("deploy as lambda on AWS", analysis)
        
        assert plan.deployment_type == DeploymentType.SERVERLESS
        assert plan.cloud_provider == CloudProvider.AWS
        
        # Generate
        output_dir = lambda_app / "terraform"
        generator.generate(plan, analysis, output_dir, repo_path=lambda_app)
        
        # Verify files
        main_tf = output_dir / "main.tf"
        assert main_tf.exists()
        
        content = main_tf.read_text()
        assert "aws_lambda_function" in content
        assert "aws_lambda_function_url" in content
        assert "aws_iam_role" in content
        assert "python3.11" in content  # Runtime


