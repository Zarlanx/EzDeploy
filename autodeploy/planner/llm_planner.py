"""LLM-based deployment planner with tool calling for dynamic documentation lookup."""

import json
import os
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional

from openai import OpenAI

from autodeploy.models.analysis import AnalysisResult
from autodeploy.config import config
from autodeploy.exceptions import LLMError


# Single generic tool for documentation lookup
AVAILABLE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "lookup_docs",
            "description": """Search up-to-date technical documentation for AWS, 
            frameworks, or technologies. Use this to verify current information about:
            - AWS EC2 instance types, pricing, free tier eligibility
            - Docker, Kubernetes best practices
            - Framework deployment requirements
            - Any technical specification you're unsure about
            
            Always use this tool before making recommendations to ensure accuracy.""",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Natural language search query (e.g., 'AWS EC2 free tier eligible instance types us-east-1', 'Docker Compose networking best practices')"
                    }
                },
                "required": ["query"]
            }
        }
    }
]


def _execute_tool(tool_name: str, arguments: Dict[str, Any]) -> str:
    """Execute a tool call and return the result as a string."""
    if tool_name != "lookup_docs":
        return json.dumps({"error": f"Unknown tool: {tool_name}"})
    
    query = arguments.get("query", "")
    if not query:
        return json.dumps({"error": "No query provided"})
    
    # Try multiple documentation sources in order of preference
    result = None
    
    # 1. Try Context7 MCP if available
    result = _query_context7(query)
    if result and "error" not in result:
        return json.dumps(result)
    
    # 2. Try AWS CLI for AWS-specific queries
    if any(kw in query.lower() for kw in ["aws", "ec2", "instance", "free tier"]):
        result = _query_aws_cli(query)
        if result and "error" not in result:
            return json.dumps(result)
    
    # 3. Return a helpful fallback with common knowledge
    return json.dumps(_get_fallback_knowledge(query))


def _query_context7(query: str) -> Optional[Dict]:
    """Query Context7 MCP for documentation."""
    try:
        # Check if context7 CLI is available
        result = subprocess.run(
            ["npx", "-y", "@anthropic/context7-cli", "search", query],
            capture_output=True,
            text=True,
            timeout=30,
            env={**os.environ, "NO_COLOR": "1"}
        )
        
        if result.returncode == 0 and result.stdout.strip():
            return {
                "source": "context7",
                "query": query,
                "result": result.stdout.strip()[:2000]  # Limit response size
            }
    except (subprocess.TimeoutExpired, FileNotFoundError, Exception):
        pass
    
    return None


def _query_aws_cli(query: str) -> Optional[Dict]:
    """Query AWS CLI for instance/resource information."""
    try:
        import boto3
        
        # Detect region from query or use default
        region = "us-east-2"
        for r in ["us-east-1", "us-east-2", "us-west-1", "us-west-2", "eu-west-1"]:
            if r in query.lower():
                region = r
                break
        
        # Handle free tier queries
        if "free tier" in query.lower() and ("instance" in query.lower() or "ec2" in query.lower()):
            ec2 = boto3.client("ec2", region_name=region)
            
            response = ec2.describe_instance_types(
                Filters=[{"Name": "free-tier-eligible", "Values": ["true"]}],
                MaxResults=20
            )
            
            instances = []
            for it in response.get("InstanceTypes", []):
                instances.append({
                    "type": it["InstanceType"],
                    "vcpus": it.get("VCpuInfo", {}).get("DefaultVCpus", 0),
                    "memory_mb": it.get("MemoryInfo", {}).get("SizeInMiB", 0),
                })
            
            instances.sort(key=lambda x: x["memory_mb"])
            
            return {
                "source": "aws_api",
                "query": query,
                "region": region,
                "free_tier_instances": instances,
                "recommended": instances[0]["type"] if instances else "t3.micro",
                "note": f"Queried AWS EC2 API for free-tier eligible instances in {region}"
            }
        
        # Handle general instance type queries
        if "instance type" in query.lower():
            ec2 = boto3.client("ec2", region_name=region)
            
            # Try to extract specific instance type from query
            import re
            match = re.search(r't[234]\.\w+|m[456]\.\w+|c[567]\.\w+', query.lower())
            
            if match:
                instance_type = match.group()
                response = ec2.describe_instance_types(InstanceTypes=[instance_type])
                
                if response.get("InstanceTypes"):
                    it = response["InstanceTypes"][0]
                    return {
                        "source": "aws_api",
                        "query": query,
                        "instance_type": it["InstanceType"],
                        "vcpus": it.get("VCpuInfo", {}).get("DefaultVCpus", 0),
                        "memory_mb": it.get("MemoryInfo", {}).get("SizeInMiB", 0),
                        "free_tier_eligible": it.get("FreeTierEligible", False),
                    }
    
    except Exception as e:
        return {"error": str(e), "source": "aws_api_error"}
    
    return None


def _get_fallback_knowledge(query: str) -> Dict:
    """Return fallback knowledge when live queries fail."""
    query_lower = query.lower()
    
    # AWS free tier knowledge (as of 2024)
    if "free tier" in query_lower or "aws" in query_lower or "instance" in query_lower:
        return {
            "source": "fallback_knowledge",
            "query": query,
            "note": "Live API query failed, using cached knowledge",
            "free_tier_instances": [
                {"type": "t3.micro", "vcpus": 2, "memory_mb": 1024, "note": "Most commonly available free tier"},
                {"type": "t4g.micro", "vcpus": 2, "memory_mb": 1024, "note": "ARM-based, often free tier eligible"},
            ],
            "recommended": "t3.micro",
            "warning": "Verify current free tier eligibility in AWS console"
        }
    
    # Generic fallback
    return {
        "source": "fallback_knowledge",
        "query": query,
        "result": "Unable to fetch live documentation. Please verify information manually.",
        "suggestion": "Check official documentation for the latest information."
    }


class LLMPlanner:
    """Use LLM to create deployment plans with tool calling for dynamic documentation lookup."""
    
    def __init__(self):
        if config.llm.api_key:
            self.client = OpenAI(api_key=config.llm.api_key)
        else:
            self.client = None
    
    def plan(self, user_request: str, analysis: AnalysisResult, repo_path: Optional[Path] = None) -> Dict[str, Any]:
        """
        Use LLM to create a deployment plan.
        
        Args:
            user_request: Natural language deployment description
            analysis: Repository analysis result
            repo_path: Path to the repository (for reading README and structure)
            
        Returns:
            Dictionary with deployment configuration
        """
        if not self.client:
            raise LLMError("OpenAI API key not configured")
        
        # Gather project context (README, file structure) if repo_path provided
        project_context = self._gather_project_context(repo_path) if repo_path else {}
        
        prompt = self._build_prompt(user_request, analysis, project_context)
        
        try:
            return self._chat_with_tools(
                system_prompt="""You are an expert DevOps engineer. Analyze deployment requirements 
                and return a JSON object with the optimal deployment strategy.
                
                You have access to a documentation lookup tool (lookup_docs) that can search for 
                up-to-date technical information. USE THIS TOOL to verify:
                - Current free tier eligible instance types for the target cloud/region
                - Best practices for the detected framework
                - Any technical details you're unsure about
                
                ALWAYS call lookup_docs before recommending instance types to ensure you're using 
                currently valid free-tier instances.""",
                user_prompt=prompt
            )
            
        except Exception as e:
            raise LLMError(f"LLM request failed: {str(e)}")
    
    def plan_multi_service(self, user_request: str, analysis: AnalysisResult) -> Dict[str, Any]:
        """
        Use LLM to create a deployment plan for multi-service apps.
        """
        if not self.client:
            raise LLMError("OpenAI API key not configured")
        
        prompt = self._build_multi_service_prompt(user_request, analysis)
        
        try:
            return self._chat_with_tools(
                system_prompt="""You are an expert DevOps engineer specializing in multi-service 
                and microservice deployments.
                
                You have access to a documentation lookup tool (lookup_docs) that can search for 
                up-to-date technical information. USE THIS TOOL to verify:
                - Current free tier eligible instance types for the target cloud/region
                - Docker Compose vs Kubernetes trade-offs
                - Best practices for multi-service deployments
                
                ALWAYS call lookup_docs before recommending instance types to ensure accuracy.""",
                user_prompt=prompt
            )
            
        except Exception as e:
            raise LLMError(f"LLM request failed: {str(e)}")
    
    def _chat_with_tools(self, system_prompt: str, user_prompt: str, max_tool_calls: int = 5) -> Dict[str, Any]:
        """
        Chat with the LLM, handling tool calls in a loop.
        """
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        
        for _ in range(max_tool_calls):
            response = self.client.chat.completions.create(
                model=config.llm.model,
                messages=messages,
                tools=AVAILABLE_TOOLS,
                tool_choice="auto",
                temperature=config.llm.temperature,
                max_tokens=config.llm.max_tokens,
            )
            
            message = response.choices[0].message
            
            # Check if there are tool calls to process
            if message.tool_calls:
                # Add assistant message with tool calls
                messages.append(message)
                
                # Process each tool call
                for tool_call in message.tool_calls:
                    tool_name = tool_call.function.name
                    try:
                        arguments = json.loads(tool_call.function.arguments)
                    except json.JSONDecodeError:
                        arguments = {}
                    
                    # Execute the tool
                    tool_result = _execute_tool(tool_name, arguments)
                    
                    # Add tool result to messages
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": tool_result
                    })
            else:
                # No more tool calls, extract final response
                content = message.content
                if content:
                    try:
                        if "```json" in content:
                            content = content.split("```json")[1].split("```")[0]
                        elif "```" in content:
                            content = content.split("```")[1].split("```")[0]
                        return json.loads(content.strip())
                    except json.JSONDecodeError:
                        return {"raw_response": content, "error": "Response was not valid JSON"}
                
                return {"error": "No response from LLM"}
        
        # Max iterations reached
        response = self.client.chat.completions.create(
            model=config.llm.model,
            messages=messages,
            response_format={"type": "json_object"},
            temperature=config.llm.temperature,
            max_tokens=config.llm.max_tokens,
        )
        
        content = response.choices[0].message.content
        return json.loads(content) if content else {"error": "No response"}
    
    def _gather_project_context(self, repo_path: Path) -> Dict[str, str]:
        """Read README and get file structure from the repository."""
        context = {}
        
        # Read README
        for name in ["README.md", "README.rst", "README.txt", "README", "readme.md"]:
            readme_path = repo_path / name
            if readme_path.exists():
                try:
                    content = readme_path.read_text(encoding='utf-8')
                    # Limit to avoid token limits
                    context["readme"] = content[:6000] if len(content) > 6000 else content
                    break
                except Exception:
                    pass
        
        # Get file tree
        tree_lines = []
        skip_dirs = {'.git', 'node_modules', '__pycache__', '.venv', 'venv', 'dist', 'build', '.next'}
        
        def walk(path: Path, prefix: str = "", depth: int = 0):
            if depth > 3:
                return
            try:
                items = sorted(path.iterdir(), key=lambda x: (x.is_file(), x.name))
                for i, item in enumerate(items):
                    if item.name.startswith('.') and item.name not in ['.env.example']:
                        continue
                    if item.name in skip_dirs:
                        continue
                    is_last = i == len(items) - 1
                    tree_lines.append(f"{prefix}{'└── ' if is_last else '├── '}{item.name}")
                    if item.is_dir():
                        walk(item, prefix + ("    " if is_last else "│   "), depth + 1)
            except PermissionError:
                pass
        
        walk(repo_path)
        context["file_tree"] = "\n".join(tree_lines[:100])
        
        # Read key config files
        config_files = ["package.json", "requirements.txt", "Pipfile", "pyproject.toml", 
                       "Procfile", "docker-compose.yml", "Makefile"]
        configs = {}
        for filename in config_files:
            for subdir in ["", "app", "src", "backend", "server"]:
                file_path = repo_path / subdir / filename if subdir else repo_path / filename
                if file_path.exists():
                    try:
                        content = file_path.read_text(encoding='utf-8')[:2000]
                        key = f"{subdir}/{filename}" if subdir else filename
                        configs[key] = content
                    except Exception:
                        pass
        if configs:
            context["config_files"] = configs
        
        return context
    
    def _build_prompt(self, user_request: str, analysis: AnalysisResult, project_context: Dict = None) -> str:
        """Build the prompt for the LLM with full project context."""
        
        # Start with project context if available
        context_section = ""
        if project_context:
            if project_context.get("readme"):
                context_section += f"""
=== PROJECT README ===
{project_context['readme']}
"""
            
            if project_context.get("file_tree"):
                context_section += f"""
=== FILE STRUCTURE ===
{project_context['file_tree']}
"""
            
            if project_context.get("config_files"):
                context_section += "\n=== CONFIGURATION FILES ===\n"
                for name, content in project_context["config_files"].items():
                    context_section += f"\n--- {name} ---\n{content}\n"
        
        return f"""
User deployment request: {user_request}

{context_section}

=== AUTOMATED ANALYSIS ===
- App name: {analysis.repo_name}
- Language: {analysis.language.value}
- Framework: {analysis.framework.value}
- Port: {analysis.port}
- Start command: {analysis.start_command}
- Has Dockerfile: {analysis.docker.has_dockerfile}
- Has Docker Compose: {analysis.docker.has_compose}
- Has Kubernetes config: {analysis.kubernetes.has_k8s}
- Has Helm chart: {analysis.kubernetes.has_helm}
- Database type: {analysis.database.type.value}

IMPORTANT: READ THE README FIRST!
The README contains the project authors' instructions for running the app.
Follow those instructions when determining:
1. How to install dependencies
2. How to start the application
3. What port it runs on
4. Any special setup required

DECISION GUIDELINES:
- If the README says how to run it, follow those instructions
- If the app has a frontend (HTML, templates, static files), do NOT use serverless
- If the app has multiple components or services, use VM with proper setup
- Only use serverless for simple stateless API functions
- Use lookup_docs to find free-tier instance types if using VM

Return a JSON object with:
{{
    "cloud_provider": "aws",
    "deployment_type": "vm" | "kubernetes" | "serverless",
    "region": "us-east-1",
    "instance_type": "instance type or 'lambda'",
    "use_docker": true | false,
    "working_directory": "relative path to app directory (from README)",
    "install_commands": ["commands to install deps"],
    "start_command": "command to start the app (from README)",
    "port": port_number,
    "health_check_path": "/",
    "reasoning": "explanation based on README and structure"
}}
"""
    
    def _build_multi_service_prompt(self, user_request: str, analysis: AnalysisResult) -> str:
        """Build the prompt for multi-service deployment planning."""
        service_descriptions = []
        for service in analysis.services:
            desc = f"  - {service.name}: {service.language.value}/{service.framework.value} on port {service.port}"
            if service.depends_on:
                desc += f" (depends on: {', '.join(service.depends_on)})"
            if service.database.type.value != "none":
                desc += f" [uses {service.database.type.value}]"
            service_descriptions.append(desc)
        
        services_text = "\n".join(service_descriptions)
        
        return f"""
User deployment request: {user_request}

MULTI-SERVICE REPOSITORY DETECTED

Repository: {analysis.repo_name}
Number of services: {len(analysis.services)}

Services detected:
{services_text}

Existing configurations:
- Has Docker Compose: {analysis.docker.has_compose}
- Has Kubernetes config: {analysis.kubernetes.has_k8s}
- Has Helm chart: {analysis.kubernetes.has_helm}

INSTRUCTIONS:
1. Use lookup_docs to find current free-tier eligible instances for the cloud provider
2. For 2-3 simple services: prefer "docker-compose" (single VM, lower cost)
3. For 4+ services or complex dependencies: prefer "kubernetes"
4. Match cloud provider from user request if specified

Return a JSON object with these fields:
{{
    "cloud_provider": "aws",
    "region": "region code (e.g., us-east-1)",
    "orchestration": "docker-compose" | "kubernetes",
    "instance_type": "from lookup_docs results",
    "reasoning": "explanation of choices"
}}
"""
