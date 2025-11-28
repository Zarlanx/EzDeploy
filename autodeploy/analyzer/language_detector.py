"""Language detection for repositories."""

import os
import glob as glob_module
from pathlib import Path
from typing import Dict, Optional, Any

from autodeploy.models.analysis import Language
from autodeploy.constants import LANGUAGE_INDICATORS


class LanguageDetector:
    """Detect programming language from repository."""
    
    def detect(self, repo_path: str) -> Dict[str, Any]:
        """
        Detect the programming language of a repository.
        
        Args:
            repo_path: Path to the repository
            
        Returns:
            Dictionary with language, version, and confidence
        """
        path = Path(repo_path)
        
        # Check special cases first (Deno, Bun)
        if self._is_deno(path):
            return {"language": Language.DENO, "version": None}
        
        if self._is_bun(path):
            return {"language": Language.BUN, "version": None}
        
        # Check TypeScript before JavaScript
        if self._is_typescript(path):
            return {"language": Language.TYPESCRIPT, "version": self._get_node_version(path)}
        
        # Check for standard indicators
        for lang_name, config in LANGUAGE_INDICATORS.items():
            if self._check_language_files(path, config):
                language = Language(lang_name)
                version = self._get_language_version(path, language)
                return {"language": language, "version": version}
        
        # Fallback: check file extensions
        language = self._detect_by_extension(path)
        return {"language": language, "version": None}
    
    def _check_language_files(self, path: Path, config: dict) -> bool:
        """Check if language indicator files exist."""
        files = config.get("files", [])
        
        for file_pattern in files:
            if "*" in file_pattern:
                # Glob pattern
                matches = list(path.glob(file_pattern))
                if matches:
                    return True
            else:
                # Exact file
                if (path / file_pattern).exists():
                    return True
        
        return False
    
    def _is_deno(self, path: Path) -> bool:
        """Check if this is a Deno project."""
        deno_files = ["deno.json", "deno.jsonc", "deno.lock"]
        return any((path / f).exists() for f in deno_files)
    
    def _is_bun(self, path: Path) -> bool:
        """Check if this is a Bun project."""
        bun_files = ["bun.lockb", "bunfig.toml"]
        return any((path / f).exists() for f in bun_files)
    
    def _is_typescript(self, path: Path) -> bool:
        """Check if this is a TypeScript project."""
        # Check for tsconfig.json
        if (path / "tsconfig.json").exists():
            return True
        
        # Check for .ts files
        ts_files = list(path.glob("**/*.ts"))
        tsx_files = list(path.glob("**/*.tsx"))
        
        # Exclude node_modules
        ts_files = [f for f in ts_files if "node_modules" not in str(f)]
        tsx_files = [f for f in tsx_files if "node_modules" not in str(f)]
        
        return len(ts_files) + len(tsx_files) > 0
    
    def _detect_by_extension(self, path: Path) -> Language:
        """Detect language by file extensions."""
        extension_map = {
            ".py": Language.PYTHON,
            ".js": Language.JAVASCRIPT,
            ".ts": Language.TYPESCRIPT,
            ".go": Language.GO,
            ".rs": Language.RUST,
            ".java": Language.JAVA,
            ".kt": Language.KOTLIN,
            ".cs": Language.CSHARP,
            ".php": Language.PHP,
            ".rb": Language.RUBY,
            ".ex": Language.ELIXIR,
            ".scala": Language.SCALA,
            ".swift": Language.SWIFT,
            ".dart": Language.DART,
            ".cpp": Language.CPP,
            ".c": Language.CPP,
        }
        
        # Count files by extension
        extension_counts = {}
        for ext, lang in extension_map.items():
            count = len(list(path.glob(f"**/*{ext}")))
            if count > 0:
                extension_counts[lang] = count
        
        if extension_counts:
            # Return the most common language
            return max(extension_counts, key=extension_counts.get)
        
        return Language.UNKNOWN
    
    def _get_language_version(self, path: Path, language: Language) -> Optional[str]:
        """Get the version of the detected language."""
        version_methods = {
            Language.PYTHON: self._get_python_version,
            Language.JAVASCRIPT: self._get_node_version,
            Language.TYPESCRIPT: self._get_node_version,
            Language.GO: self._get_go_version,
            Language.RUST: self._get_rust_version,
            Language.JAVA: self._get_java_version,
        }
        
        method = version_methods.get(language)
        if method:
            return method(path)
        
        return None
    
    def _get_python_version(self, path: Path) -> Optional[str]:
        """Get Python version from configuration files."""
        # Check pyproject.toml
        pyproject = path / "pyproject.toml"
        if pyproject.exists():
            content = pyproject.read_text()
            import re
            match = re.search(r'python\s*=\s*["\']([^"\']+)["\']', content)
            if match:
                return match.group(1)
        
        # Check .python-version
        python_version = path / ".python-version"
        if python_version.exists():
            return python_version.read_text().strip()
        
        # Check runtime.txt (Heroku style)
        runtime = path / "runtime.txt"
        if runtime.exists():
            content = runtime.read_text().strip()
            if content.startswith("python-"):
                return content.replace("python-", "")
        
        return None
    
    def _get_node_version(self, path: Path) -> Optional[str]:
        """Get Node.js version from configuration files."""
        # Check .nvmrc
        nvmrc = path / ".nvmrc"
        if nvmrc.exists():
            return nvmrc.read_text().strip()
        
        # Check .node-version
        node_version = path / ".node-version"
        if node_version.exists():
            return node_version.read_text().strip()
        
        # Check package.json engines
        package_json = path / "package.json"
        if package_json.exists():
            import json
            try:
                pkg = json.loads(package_json.read_text())
                engines = pkg.get("engines", {})
                return engines.get("node")
            except json.JSONDecodeError:
                pass
        
        return None
    
    def _get_go_version(self, path: Path) -> Optional[str]:
        """Get Go version from go.mod."""
        go_mod = path / "go.mod"
        if go_mod.exists():
            import re
            content = go_mod.read_text()
            match = re.search(r'^go\s+(\d+\.\d+)', content, re.MULTILINE)
            if match:
                return match.group(1)
        
        return None
    
    def _get_rust_version(self, path: Path) -> Optional[str]:
        """Get Rust version from rust-toolchain."""
        rust_toolchain = path / "rust-toolchain"
        if rust_toolchain.exists():
            return rust_toolchain.read_text().strip()
        
        rust_toolchain_toml = path / "rust-toolchain.toml"
        if rust_toolchain_toml.exists():
            import re
            content = rust_toolchain_toml.read_text()
            match = re.search(r'channel\s*=\s*["\']([^"\']+)["\']', content)
            if match:
                return match.group(1)
        
        return None
    
    def _get_java_version(self, path: Path) -> Optional[str]:
        """Get Java version from pom.xml or build.gradle."""
        # Check pom.xml
        pom = path / "pom.xml"
        if pom.exists():
            import re
            content = pom.read_text()
            match = re.search(r'<java\.version>(\d+)</java\.version>', content)
            if match:
                return match.group(1)
        
        # Check build.gradle
        gradle = path / "build.gradle"
        if gradle.exists():
            import re
            content = gradle.read_text()
            match = re.search(r'sourceCompatibility\s*=\s*["\']?(\d+)', content)
            if match:
                return match.group(1)
        
        return None

