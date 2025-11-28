"""Framework detection for repositories."""

import json
import re
from pathlib import Path
from typing import Optional, List

from autodeploy.models.analysis import Language, Framework
from autodeploy.constants import LANGUAGE_INDICATORS


class FrameworkDetector:
    """Detect web framework from repository."""
    
    def detect(self, repo_path: str, language: Language) -> Framework:
        """
        Detect the web framework used in a repository.
        
        Args:
            repo_path: Path to the repository
            language: Detected programming language
            
        Returns:
            Detected framework
        """
        path = Path(repo_path)
        
        # Language-specific detection
        detection_methods = {
            Language.PYTHON: self._detect_python_framework,
            Language.JAVASCRIPT: self._detect_js_framework,
            Language.TYPESCRIPT: self._detect_js_framework,
            Language.GO: self._detect_go_framework,
            Language.RUST: self._detect_rust_framework,
            Language.JAVA: self._detect_java_framework,
            Language.KOTLIN: self._detect_kotlin_framework,
            Language.RUBY: self._detect_ruby_framework,
            Language.PHP: self._detect_php_framework,
            Language.ELIXIR: self._detect_elixir_framework,
            Language.SWIFT: self._detect_swift_framework,
        }
        
        method = detection_methods.get(language)
        if method:
            framework = method(path)
            if framework:
                return framework
        
        return Framework.NONE
    
    def _detect_python_framework(self, path: Path) -> Optional[Framework]:
        """Detect Python framework."""
        # Check requirements.txt
        requirements = path / "requirements.txt"
        if requirements.exists():
            content = requirements.read_text().lower()
            
            if "fastapi" in content or "uvicorn" in content:
                return Framework.FASTAPI
            if "django" in content:
                return Framework.DJANGO
            if "flask" in content:
                return Framework.FLASK
        
        # Check pyproject.toml
        pyproject = path / "pyproject.toml"
        if pyproject.exists():
            content = pyproject.read_text().lower()
            
            if "fastapi" in content:
                return Framework.FASTAPI
            if "django" in content:
                return Framework.DJANGO
            if "flask" in content:
                return Framework.FLASK
        
        # Check for Django project structure
        if (path / "manage.py").exists():
            return Framework.DJANGO
        
        # Check imports in main files
        for main_file in ["app.py", "main.py", "server.py"]:
            file_path = path / main_file
            if file_path.exists():
                content = file_path.read_text()
                
                if "from fastapi" in content or "import fastapi" in content:
                    return Framework.FASTAPI
                if "from flask" in content or "import flask" in content:
                    return Framework.FLASK
                if "from django" in content:
                    return Framework.DJANGO
        
        return None
    
    def _detect_js_framework(self, path: Path) -> Optional[Framework]:
        """Detect JavaScript/TypeScript framework."""
        package_json = path / "package.json"
        if not package_json.exists():
            return None
        
        try:
            pkg = json.loads(package_json.read_text())
            deps = pkg.get("dependencies", {})
            dev_deps = pkg.get("devDependencies", {})
            all_deps = {**deps, **dev_deps}
            
            # Check for Next.js
            if "next" in all_deps:
                return Framework.NEXTJS
            
            # Check for Nuxt
            if "nuxt" in all_deps:
                return Framework.NUXT
            
            # Check for NestJS
            if "@nestjs/core" in all_deps:
                return Framework.NESTJS
            
            # Check for Express
            if "express" in all_deps:
                return Framework.EXPRESS
            
        except json.JSONDecodeError:
            pass
        
        # Check for Next.js config
        if (path / "next.config.js").exists() or (path / "next.config.mjs").exists():
            return Framework.NEXTJS
        
        # Check for Nuxt config
        if (path / "nuxt.config.js").exists() or (path / "nuxt.config.ts").exists():
            return Framework.NUXT
        
        return None
    
    def _detect_go_framework(self, path: Path) -> Optional[Framework]:
        """Detect Go framework."""
        go_mod = path / "go.mod"
        if not go_mod.exists():
            return None
        
        content = go_mod.read_text()
        
        if "github.com/gin-gonic/gin" in content:
            return Framework.GIN
        if "github.com/gofiber/fiber" in content:
            return Framework.FIBER
        if "github.com/labstack/echo" in content:
            return Framework.ECHO
        
        return None
    
    def _detect_rust_framework(self, path: Path) -> Optional[Framework]:
        """Detect Rust framework."""
        cargo_toml = path / "Cargo.toml"
        if not cargo_toml.exists():
            return None
        
        content = cargo_toml.read_text()
        
        if "actix-web" in content:
            return Framework.ACTIX
        if "rocket" in content:
            return Framework.ROCKET
        if "axum" in content:
            return Framework.AXUM
        
        return None
    
    def _detect_java_framework(self, path: Path) -> Optional[Framework]:
        """Detect Java framework."""
        # Check pom.xml
        pom = path / "pom.xml"
        if pom.exists():
            content = pom.read_text()
            
            if "spring-boot" in content or "org.springframework" in content:
                return Framework.SPRING
            if "quarkus" in content:
                return Framework.QUARKUS
        
        # Check build.gradle
        gradle = path / "build.gradle"
        if gradle.exists():
            content = gradle.read_text()
            
            if "spring-boot" in content or "org.springframework" in content:
                return Framework.SPRING
            if "quarkus" in content:
                return Framework.QUARKUS
        
        return None
    
    def _detect_kotlin_framework(self, path: Path) -> Optional[Framework]:
        """Detect Kotlin framework."""
        gradle = path / "build.gradle.kts"
        if gradle.exists():
            content = gradle.read_text()
            
            if "io.ktor" in content:
                return Framework.KTOR
            if "spring-boot" in content:
                return Framework.SPRING
        
        return None
    
    def _detect_ruby_framework(self, path: Path) -> Optional[Framework]:
        """Detect Ruby framework."""
        gemfile = path / "Gemfile"
        if not gemfile.exists():
            return None
        
        content = gemfile.read_text()
        
        if "rails" in content.lower():
            return Framework.RAILS
        if "sinatra" in content.lower():
            return Framework.SINATRA
        
        # Check for Rails structure
        if (path / "config" / "routes.rb").exists():
            return Framework.RAILS
        
        return None
    
    def _detect_php_framework(self, path: Path) -> Optional[Framework]:
        """Detect PHP framework."""
        composer_json = path / "composer.json"
        if not composer_json.exists():
            return None
        
        try:
            composer = json.loads(composer_json.read_text())
            require = composer.get("require", {})
            
            if "laravel/framework" in require:
                return Framework.LARAVEL
            if "symfony/framework-bundle" in require:
                return Framework.SYMFONY
            
        except json.JSONDecodeError:
            pass
        
        # Check for Laravel artisan
        if (path / "artisan").exists():
            return Framework.LARAVEL
        
        return None
    
    def _detect_elixir_framework(self, path: Path) -> Optional[Framework]:
        """Detect Elixir framework."""
        mix_exs = path / "mix.exs"
        if not mix_exs.exists():
            return None
        
        content = mix_exs.read_text()
        
        if "phoenix" in content.lower():
            return Framework.PHOENIX
        
        # Check for Phoenix web directory
        lib_dir = path / "lib"
        if lib_dir.exists():
            for item in lib_dir.iterdir():
                if item.is_dir() and item.name.endswith("_web"):
                    return Framework.PHOENIX
        
        return None
    
    def _detect_swift_framework(self, path: Path) -> Optional[Framework]:
        """Detect Swift framework."""
        package_swift = path / "Package.swift"
        if not package_swift.exists():
            return None
        
        content = package_swift.read_text()
        
        if "vapor" in content.lower():
            return Framework.VAPOR
        
        return None

