# Autodeploy Makefile
# Simplifies common commands for development and deployment

.PHONY: help install dev test lint deploy analyze diagnose cleanup destroy clean

# Default target
help:
	@echo "╭─────────────────────────────────────────────────────────────────╮"
	@echo "│                    Autodeploy Commands                          │"
	@echo "╰─────────────────────────────────────────────────────────────────╯"
	@echo ""
	@echo "  Setup:"
	@echo "    make install      Install dependencies with uv"
	@echo "    make dev          Install with dev dependencies"
	@echo ""
	@echo "  Development:"
	@echo "    make test         Run tests"
	@echo "    make lint         Run linter"
	@echo "    make clean        Remove temp files and caches"
	@echo ""
	@echo "  Deployment:"
	@echo "    make deploy DESC=\"...\" REPO=<path/url>   Deploy an app"
	@echo "    make deploy-dry DESC=\"...\" REPO=<path>   Dry run (no infra)"
	@echo "    make analyze REPO=<path>                  Analyze a repo"
	@echo ""
	@echo "  Diagnostics:"
	@echo "    make diagnose IP=<ip>                     Check deployment health"
	@echo "    make diagnose IP=<ip> PORTS=3000,8000     Check specific ports"
	@echo "    make logs IP=<ip>                         View container logs"
	@echo "    make ssh IP=<ip>                          SSH into instance"
	@echo ""
	@echo "  Cleanup:"
	@echo "    make terminate-all                        Terminate all running instances"
	@echo "    make cleanup-sg                           Clean up security groups"
	@echo "    make cleanup-keys                         Clean up SSH key pairs"
	@echo "    make cleanup-lambda                       Clean up Lambda functions"
	@echo "    make cleanup                              Remove orphaned VPCs/EIPs"
	@echo "    make nuke                                 FULL cleanup (all of the above)"
	@echo "    make destroy ID=<deployment_id>           Destroy a deployment"
	@echo ""
	@echo "  Shortcuts:"
	@echo "    make docker REPO=<path>                   Deploy using Docker containers"
	@echo "    make lambda REPO=<path>                   Deploy as Lambda (serverless)"
	@echo "    make eks REPO=<path>                      Deploy to EKS (Kubernetes)"
	@echo ""
	@echo "  Examples:"
	@echo "    make deploy DESC=\"Deploy on AWS\" REPO=/tmp/myapp"
	@echo "    make docker REPO=https://github.com/user/repo"
	@echo "    make terminate-all && make deploy DESC=\"Redeploy\" REPO=/tmp/app"
	@echo "    make diagnose IP=3.228.249.190"

# ============================================================================
# Setup
# ============================================================================

install:
	uv sync

dev:
	uv sync --all-extras

# ============================================================================
# Development
# ============================================================================

test:
	uv run pytest tests/ -v

test-lambda:
	uv run pytest tests/test_lambda.py -v

test-multi:
	uv run pytest tests/test_multi_service.py -v

lint:
	uv run ruff check autodeploy/
	uv run ruff format --check autodeploy/

format:
	uv run ruff format autodeploy/

clean:
	rm -rf __pycache__ .pytest_cache .ruff_cache .mypy_cache
	rm -rf autodeploy/__pycache__ autodeploy/**/__pycache__
	rm -rf .coverage htmlcov coverage.xml
	rm -rf dist build *.egg-info

# ============================================================================
# Deployment
# ============================================================================

# Required: DESC, REPO
# Optional: VERBOSE (add -v flag)
deploy:
ifndef DESC
	$(error DESC is required. Usage: make deploy DESC="Deploy my app" REPO=/path/to/repo)
endif
ifndef REPO
	$(error REPO is required. Usage: make deploy DESC="Deploy my app" REPO=/path/to/repo)
endif
	uv run autodeploy deploy --desc "$(DESC)" --repo "$(REPO)" $(if $(VERBOSE),-v)

# Dry run - analyze and plan without provisioning
deploy-dry:
ifndef DESC
	$(error DESC is required. Usage: make deploy-dry DESC="Deploy my app" REPO=/path/to/repo)
endif
ifndef REPO
	$(error REPO is required. Usage: make deploy-dry DESC="Deploy my app" REPO=/path/to/repo)
endif
	uv run autodeploy deploy --desc "$(DESC)" --repo "$(REPO)" --dry-run -v

# Analyze a repository without deploying
analyze:
ifndef REPO
	$(error REPO is required. Usage: make analyze REPO=/path/to/repo)
endif
	uv run autodeploy analyze "$(REPO)"

# ============================================================================
# Diagnostics
# ============================================================================

# Default ports if not specified
PORTS ?= 3000,8000
KEY ?= ~/.ssh/id_rsa

diagnose:
ifndef IP
	$(error IP is required. Usage: make diagnose IP=1.2.3.4)
endif
	uv run autodeploy diagnose $(IP) --ports $(PORTS) --key $(KEY)

# Quick SSH into instance
ssh:
ifndef IP
	$(error IP is required. Usage: make ssh IP=1.2.3.4)
endif
	ssh -o StrictHostKeyChecking=no -i $(KEY) ubuntu@$(IP)

# View container logs on instance
logs:
ifndef IP
	$(error IP is required. Usage: make logs IP=1.2.3.4)
endif
	ssh -o StrictHostKeyChecking=no -i $(KEY) ubuntu@$(IP) "cd /opt/app && sudo docker compose logs --tail 50"

# Check containers on instance
containers:
ifndef IP
	$(error IP is required. Usage: make containers IP=1.2.3.4)
endif
	ssh -o StrictHostKeyChecking=no -i $(KEY) ubuntu@$(IP) "sudo docker ps -a"

# Restart containers on instance
restart:
ifndef IP
	$(error IP is required. Usage: make restart IP=1.2.3.4)
endif
	ssh -o StrictHostKeyChecking=no -i $(KEY) ubuntu@$(IP) "cd /opt/app && sudo docker compose down && sudo docker compose up -d --build"

# ============================================================================
# Cleanup
# ============================================================================

# Default region
REGION ?= us-east-1

cleanup:
	uv run autodeploy cleanup --region $(REGION)

# Destroy specific deployment
destroy:
ifndef ID
	$(error ID is required. Usage: make destroy ID=deploy_abc123)
endif
	uv run autodeploy destroy $(ID) --force

# Full cleanup - all regions
cleanup-all:
	uv run autodeploy cleanup --region us-east-1
	uv run autodeploy cleanup --region us-east-2
	uv run autodeploy cleanup --region us-west-1
	uv run autodeploy cleanup --region us-west-2

# Load AWS credentials from .env
AWS_CREDS = set -a && source .env 2>/dev/null && set +a

# Terminate ALL running autodeploy EC2 instances
terminate-all:
	@echo "Terminating all autodeploy instances in $(REGION)..."
	@$(AWS_CREDS) && INSTANCES=$$(aws ec2 describe-instances --region $(REGION) \
		--filters "Name=tag:ManagedBy,Values=autodeploy" "Name=instance-state-name,Values=running" \
		--query "Reservations[].Instances[].InstanceId" --output text); \
	if [ -n "$$INSTANCES" ]; then \
		$(AWS_CREDS) && aws ec2 terminate-instances --region $(REGION) --instance-ids $$INSTANCES; \
		echo "Terminated: $$INSTANCES"; \
	else \
		echo "No running instances found"; \
	fi

# Clean up security groups created by autodeploy
cleanup-sg:
	@echo "Cleaning up autodeploy security groups in $(REGION)..."
	@$(AWS_CREDS) && for sg in $$(aws ec2 describe-security-groups --region $(REGION) \
		--query "SecurityGroups[?starts_with(GroupName, 'autodeploy-')].GroupId" --output text 2>/dev/null); do \
		aws ec2 delete-security-group --region $(REGION) --group-id $$sg 2>/dev/null && echo "Deleted SG: $$sg" || true; \
	done
	@echo "Security groups cleaned up"

# Clean up key pairs created by autodeploy
cleanup-keys:
	@echo "Cleaning up autodeploy key pairs in $(REGION)..."
	@$(AWS_CREDS) && for kp in $$(aws ec2 describe-key-pairs --region $(REGION) \
		--query "KeyPairs[?starts_with(KeyName, 'autodeploy-')].KeyName" --output text 2>/dev/null); do \
		aws ec2 delete-key-pair --region $(REGION) --key-name "$$kp" 2>/dev/null && echo "Deleted key: $$kp" || true; \
	done
	@echo "Key pairs cleaned up"

# Clean up Lambda functions created by autodeploy  
cleanup-lambda:
	@echo "Cleaning up autodeploy Lambda functions in $(REGION)..."
	@$(AWS_CREDS) && for fn in $$(aws lambda list-functions --region $(REGION) \
		--query "Functions[?starts_with(FunctionName, 'autodeploy-')].FunctionName" --output text 2>/dev/null); do \
		aws lambda delete-function --region $(REGION) --function-name "$$fn" 2>/dev/null && echo "Deleted Lambda: $$fn" || true; \
	done
	@echo "Lambda functions cleaned up"

# Full cleanup - terminate instances, wait, then clean all resources
nuke:
	@echo "=== FULL CLEANUP: Terminating all instances and resources ==="
	@make terminate-all REGION=$(REGION)
	@echo "Waiting for instances to terminate..."
	@sleep 30
	@make cleanup-sg REGION=$(REGION)
	@make cleanup-keys REGION=$(REGION)
	@make cleanup-lambda REGION=$(REGION)
	@make cleanup REGION=$(REGION)
	@echo "=== CLEANUP COMPLETE ==="

# ============================================================================
# Quick shortcuts
# ============================================================================

# Quick deploy to AWS with verbose output
aws:
ifndef DESC
	$(error DESC is required. Usage: make aws DESC="Deploy my app" REPO=/path)
endif
ifndef REPO
	$(error REPO is required. Usage: make aws DESC="Deploy my app" REPO=/path)
endif
	uv run autodeploy deploy --desc "$(DESC) on AWS" --repo "$(REPO)" -v

# Deploy using Docker containers
docker:
ifndef REPO
	$(error REPO is required. Usage: make docker DESC="..." REPO=/path/to/app)
endif
	uv run autodeploy deploy --desc "$(if $(DESC),$(DESC),Deploy this app)" --repo "$(REPO)" --docker -v

# Deploy to Lambda (serverless)
lambda:
ifndef REPO
	$(error REPO is required. Usage: make lambda REPO=/path/to/app)
endif
	uv run autodeploy deploy --desc "Deploy as serverless Lambda function on AWS" --repo "$(REPO)" -v

# Deploy to EKS (Kubernetes)
eks:
ifndef REPO
	$(error REPO is required. Usage: make eks REPO=/path/to/app)
endif
	uv run autodeploy deploy --desc "Deploy to Kubernetes EKS cluster on AWS" --repo "$(REPO)" -v

# Test fullstack deployment (uses /tmp/test-fullstack if exists)
test-deploy:
	@if [ -d "/tmp/test-fullstack" ]; then \
		uv run autodeploy deploy --desc "Deploy fullstack app on AWS" --repo /tmp/test-fullstack -v; \
	else \
		echo "Error: /tmp/test-fullstack not found. Create a test app first."; \
		exit 1; \
	fi

# Show version
version:
	uv run autodeploy version

