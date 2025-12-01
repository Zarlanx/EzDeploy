# Autodeploy

**Deploy any application to the cloud with natural language.**

Autodeploy uses an **LLM to analyze your repository**, understand your project structure, and generate a custom deployment script—all from a single command.

```bash
make deploy DESC="Deploy my Flask app" REPO=https://github.com/user/repo
```

## Features

- **LLM-Powered Script Generation** — GPT-4o reads your README, analyzes file structure, and generates deployment scripts tailored to your project
- **Self-Healing Deployments** — If deployment fails, the LLM analyzes errors and generates fixes automatically
- **Automatic Analysis** — Detects languages, frameworks, ports, dependencies, and multi-service architectures
- **Auto-Containerization** — Generates Dockerfiles and docker-compose.yml when needed
- **Multiple Deployment Types** — VM (EC2), Lambda (serverless), EKS (Kubernetes)
- **Infrastructure as Code** — Generates Terraform configurations from Jinja2 templates
- **Comprehensive Cleanup** — One command to terminate instances and clean all resources

## Quick Start

```bash
# Install uv (if not already installed)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Clone and setup
cd autodeployer
make install

# 2. Configure credentials
cp env.example .env
# Edit .env with your AWS and OpenAI credentials

# 3. Deploy!
make deploy DESC="Deploy my app" REPO=https://github.com/user/repo
```

## Installation

### Prerequisites

- Python 3.11+
- [uv](https://github.com/astral-sh/uv) (fast Python package manager)
- [Terraform](https://www.terraform.io/downloads)
- AWS CLI (for cleanup commands)

### Install

```bash
make install      # Production dependencies
make dev          # With dev dependencies
```

## Configuration

```bash
cp env.example .env
```

### Required

```env
# AWS Credentials
AWS_ACCESS_KEY_ID=your-access-key
AWS_SECRET_ACCESS_KEY=your-secret-key

# OpenAI API Key (for LLM-powered deployments)
OPENAI_API_KEY=your-openai-key
```

### Optional

```env
CLOUD_REGION=us-east-1
LLM_MODEL=gpt-4o
LOG_LEVEL=INFO
```

## Usage

### Deployment Commands

```bash
# Standard VM deployment (LLM generates cloud-init script)
make deploy DESC="Deploy this app" REPO=https://github.com/user/repo

# Deploy using Docker containers
make docker REPO=/path/to/app

# Run linter
uv run ruff check .

# Deploy to Kubernetes (EKS)
make eks REPO=/path/to/app

# Dry run (analyze and plan only, no infrastructure)
make deploy-dry DESC="Deploy on AWS" REPO=/path/to/app
```

### Cleanup Commands

```bash
make terminate-all      # Terminate all running autodeploy instances
make cleanup-sg         # Delete autodeploy security groups
make cleanup-keys       # Delete autodeploy SSH key pairs
make cleanup-lambda     # Delete autodeploy Lambda functions
make cleanup            # Clean orphaned VPCs and Elastic IPs
make nuke               # FULL cleanup (all of the above)
```

### Diagnostics

```bash
make diagnose IP=1.2.3.4           # Run health checks
make logs IP=1.2.3.4               # View container logs
make ssh IP=1.2.3.4                # SSH into instance
make containers IP=1.2.3.4         # List running containers
make restart IP=1.2.3.4            # Restart containers
```

## Included Examples

The repo includes tested example projects in `examples/`:

```bash
# Deploy the Lambda function example
make deploy DESC="Deploy this Lambda function" REPO=examples/test-lambda

# Deploy the fullstack container example  
make deploy DESC="Deploy this container app" REPO=examples/test-fullstack
```

| Example | Description | Deploy Command |
|---------|-------------|----------------|
| `test-lambda` | Simple Python Lambda function | `make deploy DESC="Deploy this Lambda function" REPO=examples/test-lambda` |
| `test-fullstack` | FastAPI + Next.js multi-service | `make deploy DESC="Deploy this container app" REPO=examples/test-fullstack` |

## How It Works

### The Agentic Approach

Unlike traditional deployment tools with static templates, Autodeploy uses an **LLM to understand your specific project**, with fallback to heuristics instead of failure:

1. **Reads your README** — Understands how to build and run your app
2. **Analyzes file structure** — Finds where code, configs, and dependencies live
3. **Generates custom script** — Creates a deployment script specific to your project
4. **Self-heals on failure** — If something fails, feeds errors back to LLM for fixes

### Example LLM Output

For a Flask app in `app/` subdirectory:

```
LLM reasoning: The application code resides in /app/app directory, 
as indicated by the presence of app.py and requirements.txt in that 
subdirectory. Therefore, the script navigates to /app/app before 
installing dependencies. The Flask app is modified to bind to 0.0.0.0 
for external access.
```

Generated script:
```bash
#!/bin/bash
cd /app/app                           # Correct path from file analysis
pip install -r requirements.txt       # Install from correct location
sed -i 's/127.0.0.1/0.0.0.0/' app.py  # Fix binding for external access
# ... systemd service with correct paths ...
```

### Deployment Pipeline

```
┌─────────────┐    ┌──────────────┐    ┌─────────────────┐    ┌──────────┐
│   Input     │───▶│   Analyze    │───▶│  LLM Planning   │───▶│ Generate │
│  (Git/Zip)  │    │  (Language,  │    │  (Cloud, Type,  │    │Terraform │
│             │    │   Framework) │    │   Instance)     │    │          │
└─────────────┘    └──────────────┘    └─────────────────┘    └──────────┘
                                              │
                                              ▼
┌─────────────┐    ┌──────────────┐    ┌─────────────────┐
│  Success!   │◀───│ Health Check │◀───│  LLM Script     │
│             │    │              │    │  Generation     │
│             │    │ (Self-heal   │    │  (Reads README, │
│             │    │  on failure) │    │   file tree)    │
└─────────────┘    └──────────────┘    └─────────────────┘
```

## Supported Technologies (Easily scalable)

### Languages & Frameworks

| Language | Frameworks | Auto-Detection |
|----------|-----------|----------------|
| Python | Flask, FastAPI, Django | ✅ |
| JavaScript | Express, Next.js, React | ✅ |
| TypeScript | NestJS, Express | ✅ |
| Go | Gin, Echo | ✅ |
| Java | Spring Boot | ✅ |
| Ruby | Rails | ✅ |

### Deployment Types

| Type | Template | Use Case |
|------|----------|----------|
| **VM** | `vm-dynamic.tf.j2` | Default, LLM-generated cloud-init |
| **Docker** | `vm-compose.tf.j2` | Multi-service apps, Docker Compose |
| **Lambda** | `lambda.tf.j2` | Simple APIs, serverless |
| **EKS** | `eks.tf.j2` | Kubernetes, scalable workloads |

### Cloud Support

| Provider | Status | Deployment Types |
|----------|--------|-----------------|
| **AWS** | Production Ready | VM, Docker, Lambda, EKS |
| GCP | Planned (Infrastructure is ready, missing heuristics) | VM, GKE, Cloud Run |
| Azure | Planned (Infrastructure is ready, missing heuristics) | VM, AKS, Functions |

## 📁 Project Structure

```
autodeploy/
├── analyzer/                 # Repository analysis
│   ├── language_detector.py
│   ├── framework_detector.py
│   ├── port_detector.py
│   └── multi_service_detector.py
├── planner/                  # Deployment planning
│   ├── llm_planner.py                    # GPT-4o deployment decisions
│   ├── llm_deployment_script_generator.py # LLM script generation
│   ├── heuristic_planner.py              # Fallback rules
│   └── deployment_planner.py
├── containerizer/            # Docker generation
│   ├── dockerfile_generator.py
│   └── compose_generator.py
├── terraform/               
│   ├── generator.py
│   └── templates/aws/
│       ├── vm-dynamic.tf.j2   # LLM-generated cloud-init
│       ├── vm-compose.tf.j2   # Docker Compose deployment
│       ├── lambda.tf.j2       # Serverless
│       └── eks.tf.j2          # Kubernetes
├── deployer/
│   ├── terraform_runner.py
│   └── executor.py
├── utils/
│   ├── aws_cleanup.py
│   └── diagnostics.py
├── core/
│   └── orchestrator.py       # Main pipeline + self-healing
└── main.py                   # CLI
```

## Troubleshooting

### Deployment Failed

```bash
# Full cleanup and retry
make nuke && make deploy DESC="..." REPO=...
```

### Resource Limits Exceeded

```bash
# Clean up orphaned resources
make nuke
```

### Health Check Timeout

The LLM might have generated incorrect paths. Check the generated script:
```bash
cat /tmp/autodeploy/<deployment_id>/terraform/main.tf
```

### Lambda Not Working

Make sure your code has a proper handler:
```python
# main.py
def handler(event, context):
    return {"statusCode": 200, "body": "Hello!"}
```

## All Makefile Commands

```bash
# Setup
make install              # Install dependencies
make dev                  # Install with dev dependencies

# Deployment
make deploy DESC="..." REPO=<path>    # VM deployment
make docker REPO=<path>               # Docker deployment
make lambda REPO=<path>               # Lambda deployment
make eks REPO=<path>                  # EKS deployment
make deploy-dry DESC="..." REPO=<path> # Dry run

# Cleanup
make terminate-all        # Terminate instances
make cleanup-sg           # Clean security groups
make cleanup-keys         # Clean SSH keys
make cleanup-lambda       # Clean Lambda functions
make cleanup              # Clean VPCs/EIPs
make nuke                 # Full cleanup

# Diagnostics
make diagnose IP=<ip>     # Health check
make logs IP=<ip>         # Container logs
make ssh IP=<ip>          # SSH access
make containers IP=<ip>   # List containers
make restart IP=<ip>      # Restart containers

# Development
make test                 # Run tests
make lint                 # Run linter
make format               # Format code
```



