"""
LLM-based deployment script generator with self-healing capabilities.

The LLM:
1. Reads the project and generates a deployment script
2. If deployment fails, receives the error
3. Fixes its own script based on the error
4. Repeats until successful

No hardcoded versions, packages, or assumptions - the LLM figures it out.
"""

import json
from pathlib import Path
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field

from openai import OpenAI

from autodeploy.config import config
from autodeploy.models.analysis import AnalysisResult


@dataclass
class DeploymentScript:
    """Generated deployment script for a specific project."""
    cloud_init_script: str  # The actual bash script
    working_directory: str
    start_command: str
    exposed_port: int
    health_check_path: str
    reasoning: str


class LLMDeploymentScriptGenerator:
    """
    Uses LLM to generate and self-correct deployment scripts.
    
    The LLM has full control - it decides what packages to install,
    what commands to run, and how to fix errors.
    """
    
    def __init__(self):
        self.client = OpenAI(api_key=config.llm.api_key) if config.llm.api_key else None
        self.conversation_history: List[Dict] = []
    
    def generate(
        self,
        repo_path: Path,
        analysis: AnalysisResult,
        user_description: str = "",
        repo_url: str = ""
    ) -> DeploymentScript:
        """
        Generate deployment script by having LLM analyze the project.
        """
        if not self.client:
            return self._create_basic_fallback(analysis, repo_url)
        
        # Gather project context
        context = self._gather_project_context(repo_path)
        
        # Reset conversation for new deployment
        self.conversation_history = []
        
        try:
            return self._generate_script(context, analysis, user_description, repo_url)
        except Exception as e:
            print(f"LLM script generation failed: {e}")
            return self._create_basic_fallback(analysis, repo_url)
    
    def fix_script(
        self,
        error_message: str,
        error_logs: str,
        previous_script: str,
        repo_url: str
    ) -> DeploymentScript:
        """
        Fix a failed deployment script based on error feedback.
        
        This is the self-healing mechanism - the LLM sees what went wrong
        and generates a corrected script.
        """
        if not self.client:
            raise Exception("LLM not available for error correction")
        
        # Add the error to conversation history
        self.conversation_history.append({
            "role": "user",
            "content": f"""
The deployment FAILED with this error:

=== ERROR MESSAGE ===
{error_message}

=== ERROR LOGS ===
{error_logs[-5000:]}

=== PREVIOUS SCRIPT ===
{previous_script[-3000:]}

Please analyze what went wrong and generate a FIXED cloud-init script.
Common issues to check:
- Missing packages (install them)
- Wrong paths or directories
- Permission issues (use sudo where needed)
- Service not binding to 0.0.0.0 (fix the bind address)
- Missing dependencies
- Wrong commands for the OS

Return the corrected JSON with the fixed script.
"""
        })
        
        response = self.client.chat.completions.create(
            model=config.llm.model,
            messages=self.conversation_history,
            response_format={"type": "json_object"},
            temperature=0.1
        )
        
        result = json.loads(response.choices[0].message.content)
        self.conversation_history.append({
            "role": "assistant",
            "content": response.choices[0].message.content
        })
        
        return DeploymentScript(
            cloud_init_script=result.get("cloud_init_script", ""),
            working_directory=result.get("working_directory", ""),
            start_command=result.get("start_command", ""),
            exposed_port=int(result.get("exposed_port", 8000)),
            health_check_path=result.get("health_check_path", "/"),
            reasoning=result.get("reasoning", "Fixed based on error")
        )
    
    def _generate_script(
        self,
        context: Dict[str, Any],
        analysis: AnalysisResult,
        user_description: str,
        repo_url: str
    ) -> DeploymentScript:
        """Generate the initial deployment script."""
        
        system_prompt = self._get_system_prompt(repo_url)
        user_prompt = self._format_user_prompt(context, analysis, user_description)
        
        self.conversation_history = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        
        response = self.client.chat.completions.create(
            model=config.llm.model,
            messages=self.conversation_history,
            response_format={"type": "json_object"},
            temperature=0.1
        )
        
        result = json.loads(response.choices[0].message.content)
        self.conversation_history.append({
            "role": "assistant", 
            "content": response.choices[0].message.content
        })
        
        return DeploymentScript(
            cloud_init_script=result.get("cloud_init_script", ""),
            working_directory=result.get("working_directory", ""),
            start_command=result.get("start_command", ""),
            exposed_port=int(result.get("exposed_port", 8000)),
            health_check_path=result.get("health_check_path", "/"),
            reasoning=result.get("reasoning", "")
        )
    
    def _get_system_prompt(self, repo_url: str) -> str:
        """System prompt that gives LLM full control."""
        return f"""You are an expert DevOps engineer. Your job is to generate a complete cloud-init bash script that will deploy an application on a fresh Ubuntu EC2 instance.

The repository will be cloned from: {repo_url}
The repo will be cloned to: /app

CRITICAL - ANALYZE THE FILE STRUCTURE CAREFULLY:
- Look at the file tree provided to find where the ACTUAL application code lives
- Find where requirements.txt, package.json, or other dependency files are located
- The main app might be in a subdirectory like /app/app, /app/src, /app/backend, etc.
- ALWAYS cd to the EXACT directory containing the dependency file before installing
- Example: if requirements.txt is shown under "app/" in the tree, cd to /app/app first

REQUIREMENTS:
1. Start with #!/bin/bash and set -e for error handling
2. Log everything: exec > >(tee /var/log/autodeploy.log) 2>&1
3. Install system packages with apt-get
4. Clone the repo to /app
5. FIND the correct subdirectory containing the app (look at file structure!)
6. cd to that EXACT directory before installing dependencies
7. Install dependencies from the correct location
8. Fix any localhost/127.0.0.1 bindings to 0.0.0.0
9. Create systemd service with CORRECT WorkingDirectory and ExecStart paths
10. Start the service

EXAMPLE for a repo with structure:
```
├── README.md
├── app/
│   ├── app.py
│   ├── requirements.txt
```
The script MUST:
- cd /app/app (not /app!)
- pip install -r requirements.txt (from /app/app)
- WorkingDirectory=/app/app in systemd
- ExecStart with full path: /app/venv/bin/python /app/app/app.py

CRITICAL FOR HEREDOCS:
- NEVER use "EOF" - use 'SERVICEEOF' for systemd files
- Example:
  cat > /etc/systemd/system/app.service << 'SERVICEEOF'
  [Unit]
  Description=My App
  SERVICEEOF

Return a JSON object:
{{
    "cloud_init_script": "#!/bin/bash\\nset -e\\nexec > >(tee /var/log/autodeploy.log) 2>&1\\n...(full script with correct paths)...",
    "working_directory": "app",
    "start_command": "python app.py", 
    "exposed_port": 5000,
    "health_check_path": "/",
    "reasoning": "explanation including the exact paths used"
}}
"""

    def _format_user_prompt(
        self,
        context: Dict[str, Any],
        analysis: AnalysisResult,
        user_description: str
    ) -> str:
        """Format user prompt with all project context."""
        parts = []
        
        if user_description:
            parts.append(f"User request: {user_description}\n")
        
        parts.append(f"""
=== AUTO-DETECTED ===
Language: {analysis.language.value}
Framework: {analysis.framework.value}
Port: {analysis.port}
""")
        
        # Show file structure first - this is the most important
        parts.append(f"\n=== FILE STRUCTURE (CRITICAL - find where app code lives!) ===")
        parts.append(f"Repository root: /app")
        parts.append(f"{context.get('file_tree', '')}")
        
        # Highlight key file locations
        key_files = []
        for name in context.get("config_files", {}).keys():
            if name in ["requirements.txt", "package.json", "go.mod", "Cargo.toml", "pom.xml"]:
                key_files.append(f"  - {name} is at: /app/{name}")
        if key_files:
            parts.append(f"\n=== KEY FILE LOCATIONS ===")
            parts.extend(key_files)
        
        if context.get("readme"):
            parts.append(f"\n=== README ===\n{context['readme'][:2000]}")
        
        if context.get("config_files"):
            parts.append("\n=== CONFIG FILES (check paths!) ===")
            for name, content in context["config_files"].items():
                parts.append(f"\n--- /app/{name} ---\n{content[:1500]}")
        
        if context.get("main_files"):
            parts.append("\n=== MAIN APPLICATION FILES ===")
            for name, content in context["main_files"].items():
                parts.append(f"\n--- /app/{name} ---\n{content[:1500]}")
        
        if context.get("dockerfiles"):
            parts.append("\n=== DOCKERFILES (copy the approach!) ===")
            for name, content in context["dockerfiles"].items():
                parts.append(f"\n--- {name} ---\n{content}")
        
        parts.append("""
=== YOUR TASK ===
Generate a cloud-init script that:
1. Installs system packages
2. Clones repo to /app
3. cd to the CORRECT subdirectory (look at file structure above!)
4. Install dependencies from that directory
5. Create systemd service with correct paths
6. Ensure app binds to 0.0.0.0

IMPORTANT: If requirements.txt is in /app/app/, you MUST cd /app/app before pip install!
""")
        
        return "\n".join(parts)
    
    def _gather_project_context(self, repo_path: Path) -> Dict[str, Any]:
        """Gather all relevant information about the project."""
        return {
            "readme": self._read_file(repo_path, ["README.md", "README.rst", "README.txt", "readme.md"]),
            "file_tree": self._get_file_tree(repo_path),
            "config_files": self._read_config_files(repo_path),
            "main_files": self._find_main_files(repo_path),
            "dockerfiles": self._read_dockerfiles(repo_path),
        }
    
    def _read_file(self, repo_path: Path, names: List[str], max_size: int = 8000) -> str:
        """Read first matching file."""
        for name in names:
            file_path = repo_path / name
            if file_path.exists():
                try:
                    content = file_path.read_text(encoding='utf-8')
                    return content[:max_size]
                except Exception:
                    pass
        return ""
    
    def _get_file_tree(self, repo_path: Path, max_depth: int = 4) -> str:
        """Generate file tree."""
        tree_lines = []
        skip_dirs = {'.git', 'node_modules', '__pycache__', '.venv', 'venv', 
                    'dist', 'build', '.next', '.cache', 'vendor', 'target'}
        
        def walk(path: Path, prefix: str = "", depth: int = 0):
            if depth > max_depth:
                return
            try:
                items = sorted(path.iterdir(), key=lambda x: (x.is_file(), x.name))
            except:
                return
            
            for i, item in enumerate(items):
                if item.name.startswith('.') and item.name not in ['.env.example']:
                    continue
                if item.name in skip_dirs:
                    continue
                
                is_last = i == len(items) - 1
                tree_lines.append(f"{prefix}{'└── ' if is_last else '├── '}{item.name}")
                
                if item.is_dir():
                    walk(item, prefix + ("    " if is_last else "│   "), depth + 1)
        
        walk(repo_path)
        return "\n".join(tree_lines[:150])
    
    def _read_config_files(self, repo_path: Path) -> Dict[str, str]:
        """Read configuration files with their actual paths."""
        config_files = {}
        files = [
            "package.json", "requirements.txt", "Pipfile", "pyproject.toml",
            "Gemfile", "go.mod", "Cargo.toml", "pom.xml", "build.gradle",
            "docker-compose.yml", "Makefile", "Procfile", ".env.example"
        ]
        
        # Search recursively but not too deep
        for filename in files:
            for path in repo_path.rglob(filename):
                # Skip node_modules, venv, etc.
                path_str = str(path)
                if any(skip in path_str for skip in ['node_modules', 'venv', '.venv', '__pycache__', '.git']):
                    continue
                try:
                    rel_path = path.relative_to(repo_path)
                    content = path.read_text(encoding='utf-8')
                    config_files[str(rel_path)] = content[:2500]
                except:
                    pass
        
        return config_files
    
    def _find_main_files(self, repo_path: Path) -> Dict[str, str]:
        """Find main application files."""
        main_files = {}
        patterns = [
            "app.py", "main.py", "server.py", "run.py", "wsgi.py", "manage.py",
            "index.js", "server.js", "app.js", "index.ts", "app.ts",
            "main.go", "main.rs", "Application.java"
        ]
        
        def find(dir_path: Path, depth: int = 0):
            if depth > 3:
                return
            try:
                for item in dir_path.iterdir():
                    if item.is_file() and item.name in patterns:
                        rel = item.relative_to(repo_path)
                        try:
                            main_files[str(rel)] = item.read_text(encoding='utf-8')[:2000]
                        except:
                            pass
                    elif item.is_dir() and item.name not in {'.git', 'node_modules', '__pycache__', 'venv'}:
                        find(item, depth + 1)
            except:
                pass
        
        find(repo_path)
        return main_files
    
    def _read_dockerfiles(self, repo_path: Path) -> Dict[str, str]:
        """Read Dockerfiles."""
        dockerfiles = {}
        for df in repo_path.rglob("Dockerfile*"):
            if '.git' not in str(df):
                try:
                    dockerfiles[str(df.relative_to(repo_path))] = df.read_text(encoding='utf-8')
                except:
                    pass
        return dockerfiles
    
    def _create_basic_fallback(self, analysis: AnalysisResult, repo_url: str) -> DeploymentScript:
        """Create a basic fallback script when LLM is unavailable."""
        language = analysis.language.value
        port = analysis.port
        
        if language == "python":
            script = f"""#!/bin/bash
set -e
exec > >(tee /var/log/autodeploy.log) 2>&1

apt-get update
apt-get install -y python3 python3-pip python3-venv git

git clone {repo_url} /app
cd /app

# Find requirements.txt
if [ -f "requirements.txt" ]; then
    pip3 install -r requirements.txt
elif [ -f "app/requirements.txt" ]; then
    cd app
    pip3 install -r requirements.txt
fi

# Find and fix main file
for f in app.py main.py server.py; do
    if [ -f "$f" ]; then
        sed -i 's/127.0.0.1/0.0.0.0/g' "$f"
        sed -i 's/localhost/0.0.0.0/g' "$f"
        MAIN_FILE="$f"
        break
    fi
done

cat > /etc/systemd/system/app.service << 'SERVICEEOF'
[Unit]
Description=App
After=network.target

[Service]
WorkingDirectory=/app
ExecStart=/usr/bin/python3 app.py
Restart=always
Environment=PORT={port}

[Install]
WantedBy=multi-user.target
SERVICEEOF

systemctl daemon-reload
systemctl enable app
systemctl start app
"""
        elif language in ["javascript", "typescript"]:
            script = f"""#!/bin/bash
set -e
exec > >(tee /var/log/autodeploy.log) 2>&1

apt-get update
apt-get install -y git curl
curl -fsSL https://deb.nodesource.com/setup_20.x | bash -
apt-get install -y nodejs

git clone {repo_url} /app
cd /app

npm install

cat > /etc/systemd/system/app.service << 'SERVICEEOF'
[Unit]
Description=App
After=network.target

[Service]
WorkingDirectory=/app
ExecStart=/usr/bin/npm start
Restart=always
Environment=PORT={port}
Environment=NODE_ENV=production

[Install]
WantedBy=multi-user.target
SERVICEEOF

systemctl daemon-reload
systemctl enable app
systemctl start app
"""
        else:
            script = f"""#!/bin/bash
set -e
echo "Unsupported language: {language}"
exit 1
"""
        
        return DeploymentScript(
            cloud_init_script=script,
            working_directory="",
            start_command="",
            exposed_port=port,
            health_check_path="/",
            reasoning="Fallback script - LLM unavailable"
        )
    
    # Legacy method for compatibility
    def generate_cloud_init_script(self, script: DeploymentScript, repo_url: str) -> str:
        """Return the cloud-init script (for compatibility with existing code)."""
        return script.cloud_init_script
