"""Generate Dockerfiles for services based on detected language/framework."""

from pathlib import Path
from typing import Dict, Optional

from autodeploy.models.analysis import Language, Framework, ServiceInfo


class DockerfileGenerator:
    """Generate Dockerfiles for services that don't have them."""
    
    # Dockerfile templates by language
    TEMPLATES: Dict[Language, str] = {
        Language.PYTHON: '''FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt* pyproject.toml* ./
RUN pip install --no-cache-dir -r requirements.txt 2>/dev/null || pip install --no-cache-dir .

# Copy application
COPY . .

EXPOSE {port}

CMD {cmd}
''',
        Language.JAVASCRIPT: '''FROM node:20-alpine

WORKDIR /app

# Install dependencies
COPY package*.json ./
RUN npm ci --only=production

# Copy application
COPY . .

EXPOSE {port}

CMD {cmd}
''',
        Language.TYPESCRIPT: '''FROM node:20-alpine AS builder

WORKDIR /app

# Install dependencies
COPY package*.json ./
RUN npm ci

# Copy and build
COPY . .
RUN npm run build

# Production image
FROM node:20-alpine

WORKDIR /app

COPY package*.json ./
RUN npm ci --only=production

COPY --from=builder /app/dist ./dist
COPY --from=builder /app/build ./build 2>/dev/null || true

EXPOSE {port}

CMD {cmd}
''',
        Language.GO: '''FROM golang:1.21-alpine AS builder

WORKDIR /app

# Download dependencies
COPY go.mod go.sum ./
RUN go mod download

# Build
COPY . .
RUN CGO_ENABLED=0 GOOS=linux go build -o /app/main .

# Production image
FROM alpine:3.19

WORKDIR /app

COPY --from=builder /app/main .

EXPOSE {port}

CMD ["./main"]
''',
        Language.JAVA: '''FROM eclipse-temurin:17-jdk AS builder

WORKDIR /app

# Copy build files
COPY pom.xml mvnw* ./
COPY .mvn .mvn 2>/dev/null || true
COPY gradlew* build.gradle* settings.gradle* ./
COPY gradle gradle 2>/dev/null || true

# Download dependencies
RUN if [ -f "mvnw" ]; then ./mvnw dependency:go-offline; elif [ -f "pom.xml" ]; then mvn dependency:go-offline; elif [ -f "gradlew" ]; then ./gradlew dependencies; fi

# Copy source and build
COPY src src
RUN if [ -f "mvnw" ]; then ./mvnw package -DskipTests; elif [ -f "pom.xml" ]; then mvn package -DskipTests; elif [ -f "gradlew" ]; then ./gradlew build -x test; fi

# Production image
FROM eclipse-temurin:17-jre

WORKDIR /app

COPY --from=builder /app/target/*.jar app.jar 2>/dev/null || true
COPY --from=builder /app/build/libs/*.jar app.jar 2>/dev/null || true

EXPOSE {port}

CMD ["java", "-jar", "app.jar"]
''',
        Language.RUST: '''FROM rust:1.74 AS builder

WORKDIR /app

# Create dummy main to cache dependencies
COPY Cargo.toml Cargo.lock ./
RUN mkdir src && echo "fn main() {}" > src/main.rs
RUN cargo build --release
RUN rm -rf src

# Build actual application
COPY . .
RUN touch src/main.rs && cargo build --release

# Production image
FROM debian:bookworm-slim

WORKDIR /app

RUN apt-get update && apt-get install -y ca-certificates && rm -rf /var/lib/apt/lists/*

COPY --from=builder /app/target/release/app* ./app

EXPOSE {port}

CMD ["./app"]
''',
        Language.RUBY: '''FROM ruby:3.2-slim

WORKDIR /app

# Install dependencies
RUN apt-get update && apt-get install -y build-essential libpq-dev && rm -rf /var/lib/apt/lists/*

COPY Gemfile Gemfile.lock ./
RUN bundle install --without development test

# Copy application
COPY . .

EXPOSE {port}

CMD {cmd}
''',
        Language.PHP: '''FROM php:8.2-fpm

WORKDIR /app

# Install extensions
RUN apt-get update && apt-get install -y \\
    libpng-dev libjpeg-dev libfreetype6-dev libzip-dev unzip \\
    && docker-php-ext-configure gd --with-freetype --with-jpeg \\
    && docker-php-ext-install gd pdo pdo_mysql zip

# Install Composer
COPY --from=composer:latest /usr/bin/composer /usr/bin/composer

# Install dependencies
COPY composer.json composer.lock ./
RUN composer install --no-dev --optimize-autoloader

# Copy application
COPY . .

EXPOSE {port}

CMD ["php", "-S", "0.0.0.0:{port}", "-t", "public"]
''',
        Language.ELIXIR: '''FROM elixir:1.15-alpine AS builder

WORKDIR /app

# Install hex and rebar
RUN mix local.hex --force && mix local.rebar --force

# Set build environment
ENV MIX_ENV=prod

# Install dependencies
COPY mix.exs mix.lock ./
COPY config config
RUN mix deps.get --only prod
RUN mix deps.compile

# Build release
COPY lib lib
COPY priv priv 2>/dev/null || true
RUN mix release

# Production image
FROM alpine:3.19

WORKDIR /app

RUN apk add --no-cache libstdc++ openssl ncurses-libs

COPY --from=builder /app/_build/prod/rel/app ./

EXPOSE {port}

CMD ["bin/app", "start"]
''',
        Language.KOTLIN: '''FROM gradle:8-jdk17 AS builder

WORKDIR /app

COPY build.gradle.kts settings.gradle.kts ./
COPY gradle gradle
COPY src src

RUN gradle build -x test

# Production image
FROM eclipse-temurin:17-jre

WORKDIR /app

COPY --from=builder /app/build/libs/*.jar app.jar

EXPOSE {port}

CMD ["java", "-jar", "app.jar"]
''',
    }
    
    # Framework-specific overrides
    FRAMEWORK_TEMPLATES: Dict[Framework, str] = {
        Framework.NEXTJS: '''FROM node:20-alpine AS builder

WORKDIR /app

COPY package*.json ./
RUN npm ci

COPY . .
RUN npm run build

# Production image
FROM node:20-alpine

WORKDIR /app

ENV NODE_ENV=production

COPY --from=builder /app/next.config.* ./
COPY --from=builder /app/public ./public
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static

EXPOSE {port}

CMD ["node", "server.js"]
''',
        Framework.DJANGO: '''FROM python:3.11-slim

WORKDIR /app

# Install dependencies
RUN apt-get update && apt-get install -y libpq-dev && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt gunicorn

# Copy application
COPY . .

# Collect static files
RUN python manage.py collectstatic --noinput 2>/dev/null || true

EXPOSE {port}

CMD ["gunicorn", "--bind", "0.0.0.0:{port}", "config.wsgi:application"]
''',
        Framework.FASTAPI: '''FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE {port}

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "{port}"]
''',
        Framework.FLASK: '''FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt gunicorn

COPY . .

EXPOSE {port}

CMD ["gunicorn", "--bind", "0.0.0.0:{port}", "app:app"]
''',
        Framework.SPRING: '''FROM eclipse-temurin:17-jdk AS builder

WORKDIR /app

COPY mvnw ./
COPY .mvn .mvn
COPY pom.xml ./

RUN ./mvnw dependency:go-offline

COPY src src

RUN ./mvnw package -DskipTests

FROM eclipse-temurin:17-jre

WORKDIR /app

COPY --from=builder /app/target/*.jar app.jar

EXPOSE {port}

CMD ["java", "-jar", "app.jar"]
''',
        Framework.RAILS: '''FROM ruby:3.2-slim

WORKDIR /app

RUN apt-get update && apt-get install -y build-essential libpq-dev nodejs && rm -rf /var/lib/apt/lists/*

COPY Gemfile Gemfile.lock ./
RUN bundle install --without development test

COPY . .

RUN bundle exec rake assets:precompile 2>/dev/null || true

EXPOSE {port}

CMD ["bundle", "exec", "rails", "server", "-b", "0.0.0.0", "-p", "{port}"]
''',
        Framework.EXPRESS: '''FROM node:20-alpine

WORKDIR /app

COPY package*.json ./
RUN npm ci --only=production

COPY . .

EXPOSE {port}

CMD ["node", "index.js"]
''',
        Framework.NESTJS: '''FROM node:20-alpine AS builder

WORKDIR /app

COPY package*.json ./
RUN npm ci

COPY . .
RUN npm run build

FROM node:20-alpine

WORKDIR /app

ENV NODE_ENV=production

COPY package*.json ./
RUN npm ci --only=production

COPY --from=builder /app/dist ./dist

EXPOSE {port}

CMD ["node", "dist/main.js"]
''',
    }
    
    # Default CMD by language
    DEFAULT_CMDS: Dict[Language, str] = {
        Language.PYTHON: '["python", "main.py"]',
        Language.JAVASCRIPT: '["npm", "start"]',
        Language.TYPESCRIPT: '["npm", "start"]',
        Language.GO: '["./main"]',
        Language.JAVA: '["java", "-jar", "app.jar"]',
        Language.RUST: '["./app"]',
        Language.RUBY: '["bundle", "exec", "ruby", "app.rb"]',
        Language.PHP: '["php", "-S", "0.0.0.0:8000", "-t", "public"]',
        Language.ELIXIR: '["bin/app", "start"]',
        Language.KOTLIN: '["java", "-jar", "app.jar"]',
    }
    
    def generate(self, service: ServiceInfo, output_path: Optional[Path] = None) -> str:
        """
        Generate a Dockerfile for a service.
        
        Args:
            service: ServiceInfo with language, framework, port info
            output_path: Optional path to write the Dockerfile
            
        Returns:
            Generated Dockerfile content
        """
        # Check for framework-specific template first
        if service.framework in self.FRAMEWORK_TEMPLATES:
            template = self.FRAMEWORK_TEMPLATES[service.framework]
        elif service.language in self.TEMPLATES:
            template = self.TEMPLATES[service.language]
        else:
            # Fallback generic template
            template = self._generic_template()
        
        # Get CMD
        cmd = self._get_cmd(service)
        
        # Format template
        dockerfile = template.format(
            port=service.port,
            cmd=cmd,
        )
        
        # Write to file if path provided
        if output_path:
            output_path.write_text(dockerfile)
        
        return dockerfile
    
    def _get_cmd(self, service: ServiceInfo) -> str:
        """Get the CMD instruction for a service."""
        if service.start_command:
            # Convert shell command to JSON array format
            parts = service.start_command.split()
            return str(parts).replace("'", '"')
        
        return self.DEFAULT_CMDS.get(service.language, '["echo", "No start command"]')
    
    def _generic_template(self) -> str:
        """Return a generic Dockerfile template."""
        return '''FROM ubuntu:22.04

WORKDIR /app

# Install common tools
RUN apt-get update && apt-get install -y curl wget git && rm -rf /var/lib/apt/lists/*

# Copy application
COPY . .

EXPOSE {port}

CMD {cmd}
'''
    
    def generate_for_services(self, services: list, repo_path: Path) -> Dict[str, str]:
        """
        Generate Dockerfiles for all services that don't have them.
        
        Args:
            services: List of ServiceInfo objects
            repo_path: Root path of the repository
            
        Returns:
            Dict mapping service path to generated Dockerfile content
        """
        generated = {}
        
        for service in services:
            if service.has_dockerfile:
                continue
            
            service_path = repo_path / service.path
            dockerfile_path = service_path / "Dockerfile"
            
            content = self.generate(service, dockerfile_path)
            generated[service.path] = content
        
        return generated

