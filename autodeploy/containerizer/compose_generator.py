"""Generate docker-compose.yml for multi-service applications."""

from pathlib import Path
from typing import List, Dict, Optional
import yaml

from autodeploy.models.analysis import ServiceInfo, ServiceType, DatabaseType


class ComposeGenerator:
    """Generate docker-compose.yml for multi-service applications."""
    
    # Database service configurations
    DATABASE_SERVICES: Dict[DatabaseType, Dict] = {
        DatabaseType.POSTGRES: {
            "image": "postgres:16-alpine",
            "environment": {
                "POSTGRES_USER": "app",
                "POSTGRES_PASSWORD": "app",
                "POSTGRES_DB": "app",
            },
            "volumes": ["postgres_data:/var/lib/postgresql/data"],
            "healthcheck": {
                "test": ["CMD-SHELL", "pg_isready -U app"],
                "interval": "10s",
                "timeout": "5s",
                "retries": 5,
            },
        },
        DatabaseType.MYSQL: {
            "image": "mysql:8",
            "environment": {
                "MYSQL_ROOT_PASSWORD": "root",
                "MYSQL_DATABASE": "app",
                "MYSQL_USER": "app",
                "MYSQL_PASSWORD": "app",
            },
            "volumes": ["mysql_data:/var/lib/mysql"],
            "healthcheck": {
                "test": ["CMD", "mysqladmin", "ping", "-h", "localhost"],
                "interval": "10s",
                "timeout": "5s",
                "retries": 5,
            },
        },
        DatabaseType.MONGODB: {
            "image": "mongo:7",
            "environment": {
                "MONGO_INITDB_ROOT_USERNAME": "app",
                "MONGO_INITDB_ROOT_PASSWORD": "app",
            },
            "volumes": ["mongo_data:/data/db"],
        },
        DatabaseType.REDIS: {
            "image": "redis:7-alpine",
            "volumes": ["redis_data:/data"],
            "healthcheck": {
                "test": ["CMD", "redis-cli", "ping"],
                "interval": "10s",
                "timeout": "5s",
                "retries": 5,
            },
        },
    }
    
    # Database connection string templates
    DB_CONNECTION_TEMPLATES: Dict[DatabaseType, str] = {
        DatabaseType.POSTGRES: "postgresql://app:app@db:5432/app",
        DatabaseType.MYSQL: "mysql://app:app@db:3306/app",
        DatabaseType.MONGODB: "mongodb://app:app@db:27017/app",
        DatabaseType.REDIS: "redis://db:6379",
    }
    
    def generate(
        self,
        services: List[ServiceInfo],
        repo_path: Optional[Path] = None,
        output_path: Optional[Path] = None,
    ) -> str:
        """
        Generate docker-compose.yml for multiple services.
        
        Args:
            services: List of ServiceInfo objects
            repo_path: Root path of the repository
            output_path: Optional path to write the docker-compose.yml
            
        Returns:
            Generated docker-compose.yml content
        """
        compose = {
            "version": "3.8",
            "services": {},
            "networks": {
                "app-network": {
                    "driver": "bridge",
                },
            },
            "volumes": {},
        }
        
        # Track required databases
        required_databases = set()
        
        # Generate service configurations
        for service in services:
            service_config = self._generate_service_config(service, services)
            compose["services"][service.name] = service_config
            
            # Track database requirements
            if service.database.type != DatabaseType.NONE:
                required_databases.add(service.database.type)
        
        # Add database services
        for db_type in required_databases:
            db_name = self._get_db_service_name(db_type)
            compose["services"][db_name] = self._generate_db_service(db_type)
            
            # Add volume
            volume_name = f"{db_type.value}_data"
            compose["volumes"][volume_name] = None
        
        # Convert to YAML
        yaml_content = yaml.dump(compose, default_flow_style=False, sort_keys=False)
        
        # Write to file if path provided
        if output_path:
            output_path.write_text(yaml_content)
        elif repo_path:
            compose_path = repo_path / "docker-compose.yml"
            compose_path.write_text(yaml_content)
        
        return yaml_content
    
    def _generate_service_config(self, service: ServiceInfo, all_services: List[ServiceInfo]) -> Dict:
        """Generate docker-compose service configuration."""
        config = {
            "build": {
                "context": f"./{service.path}",
                "dockerfile": "Dockerfile",
            },
            "ports": [f"{service.port}:{service.port}"],
            "environment": self._generate_environment(service, all_services),
            "networks": ["app-network"],
            "restart": "unless-stopped",
        }
        
        # Add depends_on
        if service.depends_on:
            depends_on = {}
            for dep in service.depends_on:
                depends_on[dep] = {"condition": "service_started"}
            
            # Add database dependency
            if service.database.type != DatabaseType.NONE:
                db_name = self._get_db_service_name(service.database.type)
                depends_on[db_name] = {"condition": "service_healthy"}
            
            if depends_on:
                config["depends_on"] = depends_on
        elif service.database.type != DatabaseType.NONE:
            db_name = self._get_db_service_name(service.database.type)
            config["depends_on"] = {db_name: {"condition": "service_healthy"}}
        
        # Add healthcheck for backend services
        if service.service_type in {ServiceType.BACKEND, ServiceType.API}:
            config["healthcheck"] = {
                "test": ["CMD", "curl", "-f", f"http://localhost:{service.port}/health"],
                "interval": "30s",
                "timeout": "10s",
                "retries": 3,
                "start_period": "40s",
            }
        
        return config
    
    def _generate_environment(self, service: ServiceInfo, all_services: List[ServiceInfo]) -> List[str]:
        """Generate environment variables for a service."""
        env_vars = []
        
        # Add NODE_ENV or equivalent
        if service.language.value in {"javascript", "typescript"}:
            env_vars.append("NODE_ENV=production")
        elif service.language.value == "python":
            env_vars.append("PYTHONUNBUFFERED=1")
        elif service.language.value == "go":
            env_vars.append("GIN_MODE=release")
        
        # Add database connection string
        if service.database.type != DatabaseType.NONE:
            conn_template = self.DB_CONNECTION_TEMPLATES.get(service.database.type, "")
            env_name = service.database.connection_string_env or "DATABASE_URL"
            env_vars.append(f"{env_name}={conn_template}")
        
        # Add service discovery URLs for frontends
        if service.service_type == ServiceType.FRONTEND:
            for other in all_services:
                if other.name in service.depends_on:
                    # Internal Docker DNS URL
                    env_vars.append(f"API_URL=http://{other.name}:{other.port}")
                    env_vars.append(f"{other.name.upper()}_URL=http://{other.name}:{other.port}")
        
        # Add PORT variable
        env_vars.append(f"PORT={service.port}")
        
        # Add custom env vars from service
        for env_var in service.env_vars:
            if env_var.default:
                env_vars.append(f"{env_var.name}={env_var.default}")
            elif not env_var.is_secret:
                env_vars.append(f"{env_var.name}=")
        
        return env_vars
    
    def _generate_db_service(self, db_type: DatabaseType) -> Dict:
        """Generate database service configuration."""
        if db_type not in self.DATABASE_SERVICES:
            return {}
        
        config = self.DATABASE_SERVICES[db_type].copy()
        config["networks"] = ["app-network"]
        config["restart"] = "unless-stopped"
        
        return config
    
    def _get_db_service_name(self, db_type: DatabaseType) -> str:
        """Get the service name for a database type."""
        return "db"  # Use simple name for single DB, could expand for multiple
    
    def generate_with_nginx(
        self,
        services: List[ServiceInfo],
        repo_path: Optional[Path] = None,
    ) -> str:
        """
        Generate docker-compose.yml with nginx reverse proxy.
        
        Args:
            services: List of ServiceInfo objects
            repo_path: Root path of the repository
            
        Returns:
            Generated docker-compose.yml content
        """
        # Generate base compose
        yaml_content = self.generate(services, repo_path)
        compose = yaml.safe_load(yaml_content)
        
        # Find frontend and backend services
        frontend = None
        backends = []
        
        for service in services:
            if service.service_type == ServiceType.FRONTEND:
                frontend = service
            elif service.service_type in {ServiceType.BACKEND, ServiceType.API}:
                backends.append(service)
        
        # Add nginx service
        nginx_config = {
            "image": "nginx:alpine",
            "ports": ["80:80", "443:443"],
            "volumes": [
                "./nginx.conf:/etc/nginx/nginx.conf:ro",
            ],
            "depends_on": [],
            "networks": ["app-network"],
            "restart": "unless-stopped",
        }
        
        # Add dependencies
        if frontend:
            nginx_config["depends_on"].append(frontend.name)
        for backend in backends:
            nginx_config["depends_on"].append(backend.name)
        
        compose["services"]["nginx"] = nginx_config
        
        # Generate nginx.conf
        if repo_path:
            nginx_conf = self._generate_nginx_config(frontend, backends)
            (repo_path / "nginx.conf").write_text(nginx_conf)
        
        return yaml.dump(compose, default_flow_style=False, sort_keys=False)
    
    def _generate_nginx_config(self, frontend: Optional[ServiceInfo], backends: List[ServiceInfo]) -> str:
        """Generate nginx.conf for reverse proxy."""
        upstream_blocks = []
        location_blocks = []
        
        # Add backend upstreams
        for backend in backends:
            upstream_blocks.append(f"""
    upstream {backend.name} {{
        server {backend.name}:{backend.port};
    }}""")
            
            location_blocks.append(f"""
        location /api/ {{
            proxy_pass http://{backend.name}/;
            proxy_http_version 1.1;
            proxy_set_header Upgrade $http_upgrade;
            proxy_set_header Connection 'upgrade';
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
            proxy_cache_bypass $http_upgrade;
        }}""")
        
        # Add frontend location
        if frontend:
            location_blocks.append(f"""
        location / {{
            proxy_pass http://{frontend.name}:{frontend.port};
            proxy_http_version 1.1;
            proxy_set_header Upgrade $http_upgrade;
            proxy_set_header Connection 'upgrade';
            proxy_set_header Host $host;
            proxy_cache_bypass $http_upgrade;
        }}""")
        
        return f"""events {{
    worker_connections 1024;
}}

http {{
    {"".join(upstream_blocks)}

    server {{
        listen 80;
        server_name localhost;

        {"".join(location_blocks)}
    }}
}}
"""

