"""Tests for multi-service detection and auto-containerization."""

import pytest
from pathlib import Path

from autodeploy.analyzer.multi_service_detector import MultiServiceDetector
from autodeploy.analyzer.repo_analyzer import RepoAnalyzer
from autodeploy.containerizer.dockerfile_generator import DockerfileGenerator
from autodeploy.containerizer.compose_generator import ComposeGenerator
from autodeploy.planner.deployment_planner import DeploymentPlanner
from autodeploy.models.analysis import Language, Framework, ServiceType, ServiceInfo


@pytest.fixture
def multi_service_app(temp_dir):
    """Create a multi-service app with Spring Boot backend and Next.js frontend."""
    app_dir = temp_dir / "fullstack_app"
    app_dir.mkdir()
    
    # Backend - Spring Boot
    backend_dir = app_dir / "backend"
    backend_dir.mkdir()
    
    (backend_dir / "pom.xml").write_text('''<?xml version="1.0" encoding="UTF-8"?>
<project>
    <modelVersion>4.0.0</modelVersion>
    <groupId>com.example</groupId>
    <artifactId>api</artifactId>
    <version>1.0.0</version>
    <dependencies>
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-web</artifactId>
        </dependency>
    </dependencies>
</project>
''')
    
    (backend_dir / "src").mkdir()
    (backend_dir / "src" / "Main.java").write_text('''
package com.example;
import org.springframework.boot.SpringApplication;
public class Main {
    public static void main(String[] args) {
        SpringApplication.run(Main.class, args);
    }
}
''')
    
    # Frontend - Next.js
    frontend_dir = app_dir / "frontend"
    frontend_dir.mkdir()
    
    (frontend_dir / "package.json").write_text('''{
  "name": "frontend",
  "version": "1.0.0",
  "scripts": {
    "start": "next start",
    "build": "next build",
    "dev": "next dev"
  },
  "dependencies": {
    "next": "^14.0.0",
    "react": "^18.0.0"
  }
}''')
    
    (frontend_dir / "next.config.js").write_text('module.exports = {}')
    
    return app_dir


@pytest.fixture
def three_service_app(temp_dir):
    """Create a three-service microservices app."""
    app_dir = temp_dir / "microservices"
    app_dir.mkdir()
    
    # API Gateway - Python FastAPI
    api_dir = app_dir / "api"
    api_dir.mkdir()
    (api_dir / "requirements.txt").write_text("fastapi\nuvicorn\n")
    (api_dir / "main.py").write_text('''
from fastapi import FastAPI
app = FastAPI()
@app.get("/")
def root():
    return {"status": "ok"}
''')
    
    # Backend - Go
    backend_dir = app_dir / "backend"
    backend_dir.mkdir()
    (backend_dir / "go.mod").write_text('''module example.com/backend

go 1.21
require github.com/gin-gonic/gin v1.9.1
''')
    (backend_dir / "main.go").write_text('''
package main
import "github.com/gin-gonic/gin"
func main() {
    r := gin.Default()
    r.GET("/", func(c *gin.Context) { c.JSON(200, gin.H{"status": "ok"}) })
    r.Run(":8080")
}
''')
    
    # Frontend - React/Next.js
    frontend_dir = app_dir / "frontend"
    frontend_dir.mkdir()
    (frontend_dir / "package.json").write_text('''{
  "name": "frontend",
  "scripts": { "start": "next start", "build": "next build" },
  "dependencies": { "next": "^14.0.0", "react": "^18.0.0" }
}''')
    
    return app_dir


class TestMultiServiceDetector:
    """Tests for multi-service detection."""
    
    def test_detect_two_services(self, multi_service_app):
        """Test detection of two-service app (backend + frontend)."""
        detector = MultiServiceDetector()
        services = detector.detect(multi_service_app)
        
        assert len(services) == 2
        
        service_names = {s.name for s in services}
        assert "backend" in service_names
        assert "frontend" in service_names
    
    def test_detect_three_services(self, three_service_app):
        """Test detection of three-service microservices app."""
        detector = MultiServiceDetector()
        services = detector.detect(three_service_app)
        
        assert len(services) == 3
        
        service_names = {s.name for s in services}
        assert "api" in service_names
        assert "backend" in service_names
        assert "frontend" in service_names
    
    def test_service_languages_detected(self, multi_service_app):
        """Test that service languages are correctly detected."""
        detector = MultiServiceDetector()
        services = detector.detect(multi_service_app)
        
        backend = next(s for s in services if s.name == "backend")
        frontend = next(s for s in services if s.name == "frontend")
        
        assert backend.language == Language.JAVA
        assert frontend.language in {Language.JAVASCRIPT, Language.TYPESCRIPT}
    
    def test_service_dependencies_inferred(self, multi_service_app):
        """Test that frontend depends_on backend."""
        detector = MultiServiceDetector()
        services = detector.detect(multi_service_app)
        
        frontend = next(s for s in services if s.name == "frontend")
        
        assert "backend" in frontend.depends_on
    
    def test_single_service_not_multi(self, flask_app_fixture):
        """Test that single-service app is not detected as multi-service."""
        detector = MultiServiceDetector()
        services = detector.detect(flask_app_fixture)
        
        # Should return empty or single service
        assert len(services) <= 1


class TestDockerfileGenerator:
    """Tests for Dockerfile generation."""
    
    def test_generate_python_dockerfile(self):
        """Test generating Dockerfile for Python service."""
        generator = DockerfileGenerator()
        
        service = ServiceInfo(
            name="api",
            path="api",
            language=Language.PYTHON,
            framework=Framework.FASTAPI,
            port=8000,
            start_command="uvicorn main:app --host 0.0.0.0 --port 8000",
        )
        
        dockerfile = generator.generate(service)
        
        assert "FROM python:" in dockerfile
        assert "WORKDIR /app" in dockerfile
        assert "EXPOSE 8000" in dockerfile
        assert "uvicorn" in dockerfile
    
    def test_generate_node_dockerfile(self):
        """Test generating Dockerfile for Node.js service."""
        generator = DockerfileGenerator()
        
        service = ServiceInfo(
            name="frontend",
            path="frontend",
            language=Language.JAVASCRIPT,
            framework=Framework.NEXTJS,
            port=3000,
        )
        
        dockerfile = generator.generate(service)
        
        assert "FROM node:" in dockerfile
        assert "npm" in dockerfile
        assert "EXPOSE 3000" in dockerfile
    
    def test_generate_java_dockerfile(self):
        """Test generating Dockerfile for Java service."""
        generator = DockerfileGenerator()
        
        service = ServiceInfo(
            name="backend",
            path="backend",
            language=Language.JAVA,
            framework=Framework.SPRING,
            port=8080,
        )
        
        dockerfile = generator.generate(service)
        
        assert "eclipse-temurin" in dockerfile or "openjdk" in dockerfile
        assert "EXPOSE 8080" in dockerfile


class TestComposeGenerator:
    """Tests for docker-compose.yml generation."""
    
    def test_generate_compose_two_services(self):
        """Test generating compose file for two services."""
        generator = ComposeGenerator()
        
        services = [
            ServiceInfo(
                name="backend",
                path="backend",
                language=Language.PYTHON,
                framework=Framework.FASTAPI,
                port=8000,
                service_type=ServiceType.BACKEND,
            ),
            ServiceInfo(
                name="frontend",
                path="frontend",
                language=Language.JAVASCRIPT,
                framework=Framework.NEXTJS,
                port=3000,
                service_type=ServiceType.FRONTEND,
                depends_on=["backend"],
            ),
        ]
        
        compose_yaml = generator.generate(services)
        
        assert "backend:" in compose_yaml
        assert "frontend:" in compose_yaml
        assert "8000:8000" in compose_yaml
        assert "3000:3000" in compose_yaml
        assert "depends_on:" in compose_yaml
        assert "app-network" in compose_yaml
    
    def test_compose_includes_env_vars(self):
        """Test that compose file includes environment variables."""
        generator = ComposeGenerator()
        
        services = [
            ServiceInfo(
                name="api",
                path="api",
                language=Language.PYTHON,
                framework=Framework.FASTAPI,
                port=8000,
                service_type=ServiceType.API,
            ),
        ]
        
        compose_yaml = generator.generate(services)
        
        assert "environment:" in compose_yaml
        assert "PORT=" in compose_yaml


class TestRepoAnalyzerMultiService:
    """Tests for RepoAnalyzer multi-service integration."""
    
    def test_analyze_multi_service_repo(self, multi_service_app):
        """Test that analyzer detects multi-service repo."""
        analyzer = RepoAnalyzer()
        result = analyzer.analyze(str(multi_service_app))
        
        assert result.is_multi_service is True
        assert len(result.services) == 2
    
    def test_single_service_not_multi(self, flask_app_fixture):
        """Test that single-service repo is not marked as multi-service."""
        analyzer = RepoAnalyzer()
        result = analyzer.analyze(str(flask_app_fixture))
        
        assert result.is_multi_service is False
        assert len(result.services) == 0


class TestDeploymentPlannerMultiService:
    """Tests for multi-service deployment planning."""
    
    def test_plan_uses_docker_compose_for_small_apps(self, multi_service_app):
        """Test that small multi-service apps use Docker Compose."""
        analyzer = RepoAnalyzer()
        analysis = analyzer.analyze(str(multi_service_app))
        
        planner = DeploymentPlanner()
        plan = planner.plan("Deploy this app", analysis)
        
        assert plan.is_multi_service is True
        # 2 services should use Docker Compose, not K8s
        from autodeploy.models.plan import OrchestrationMode
        assert plan.orchestration_mode == OrchestrationMode.DOCKER_COMPOSE
    
    def test_plan_includes_all_ports(self, multi_service_app):
        """Test that plan includes all service ports."""
        analyzer = RepoAnalyzer()
        analysis = analyzer.analyze(str(multi_service_app))
        
        planner = DeploymentPlanner()
        plan = planner.plan("Deploy this app", analysis)
        
        assert len(plan.service_ports) == 2

