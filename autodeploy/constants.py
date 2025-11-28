"""Constants and defaults for autodeploy."""

# Default ports by language/framework
DEFAULT_PORTS = {
    "python": {"flask": 5000, "django": 8000, "fastapi": 8000, "default": 8000},
    "javascript": {"nextjs": 3000, "nuxt": 3000, "nestjs": 3000, "express": 3000, "default": 3000},
    "typescript": {"nextjs": 3000, "nuxt": 3000, "nestjs": 3000, "express": 3000, "default": 3000},
    "deno": {"default": 8000},
    "bun": {"default": 3000},
    "go": {"gin": 8080, "fiber": 8080, "echo": 8080, "default": 8080},
    "rust": {"actix": 8080, "rocket": 8080, "axum": 8080, "default": 8080},
    "java": {"spring": 8080, "quarkus": 8080, "default": 8080},
    "kotlin": {"ktor": 8080, "default": 8080},
    "csharp": {"aspnet": 5000, "default": 5000},
    "php": {"laravel": 8000, "symfony": 8000, "default": 8000},
    "ruby": {"rails": 3000, "sinatra": 4567, "default": 3000},
    "elixir": {"phoenix": 4000, "default": 4000},
    "scala": {"play": 9000, "default": 9000},
    "swift": {"vapor": 8080, "default": 8080},
    "dart": {"default": 8080},
}

# Start commands by language/framework
START_COMMANDS = {
    "python": {
        "flask": "flask run --host=0.0.0.0 --port=5000",
        "django": "python manage.py runserver 0.0.0.0:8000",
        "fastapi": "uvicorn main:app --host 0.0.0.0 --port 8000",
        "default": "python main.py",
    },
    "javascript": {
        "nextjs": "npm run build && npm start",
        "nuxt": "npm run build && npm start",
        "nestjs": "npm run start:prod",
        "express": "npm start",
        "default": "npm start",
    },
    "typescript": {
        "nextjs": "npm run build && npm start",
        "nuxt": "npm run build && npm start",
        "nestjs": "npm run start:prod",
        "default": "npm start",
    },
    "deno": {"default": "deno run --allow-net --allow-read main.ts"},
    "bun": {"default": "bun run start"},
    "go": {"default": "go build -o app && ./app"},
    "rust": {"default": "cargo build --release && ./target/release/app"},
    "java": {
        "spring": "mvn package -DskipTests && java -jar target/*.jar",
        "default": "mvn package && java -jar target/*.jar",
    },
    "kotlin": {"default": "./gradlew build && java -jar build/libs/*.jar"},
    "csharp": {"default": "dotnet publish -c Release -o out && dotnet out/*.dll"},
    "php": {
        "laravel": "composer install && php artisan serve --host=0.0.0.0 --port=8000",
        "symfony": "composer install && php bin/console server:run 0.0.0.0:8000",
        "default": "composer install && php -S 0.0.0.0:8000 -t public",
    },
    "ruby": {
        "rails": "bundle install && rails server -b 0.0.0.0 -p 3000",
        "sinatra": "bundle install && ruby app.rb -o 0.0.0.0",
        "default": "bundle install && ruby app.rb",
    },
    "elixir": {
        "phoenix": "mix deps.get && mix phx.server",
        "default": "mix deps.get && mix run --no-halt",
    },
    "scala": {"default": "sbt run"},
    "swift": {"default": "swift build -c release && .build/release/Run"},
    "dart": {"default": "dart pub get && dart run"},
    "cpp": {"default": "cmake -B build && cmake --build build && ./build/app"},
}

# Install scripts by language
INSTALL_SCRIPTS = {
    "python": """
apt-get install -y python3 python3-pip python3-venv
cd /app && python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
""",
    "javascript": """
curl -fsSL https://deb.nodesource.com/setup_20.x | bash -
apt-get install -y nodejs
cd /app && npm ci --production
""",
    "typescript": """
curl -fsSL https://deb.nodesource.com/setup_20.x | bash -
apt-get install -y nodejs
cd /app && npm ci --production
""",
    "deno": """
curl -fsSL https://deno.land/install.sh | sh
export DENO_INSTALL="/root/.deno"
export PATH="$DENO_INSTALL/bin:$PATH"
""",
    "bun": """
curl -fsSL https://bun.sh/install | bash
export PATH="$HOME/.bun/bin:$PATH"
cd /app && bun install
""",
    "go": """
wget https://go.dev/dl/go1.21.5.linux-amd64.tar.gz
tar -C /usr/local -xzf go1.21.5.linux-amd64.tar.gz
export PATH=$PATH:/usr/local/go/bin
cd /app && go mod download
""",
    "rust": """
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y
source $HOME/.cargo/env
cd /app && cargo build --release
""",
    "java": """
apt-get install -y openjdk-17-jdk maven
cd /app && mvn package -DskipTests
""",
    "kotlin": """
apt-get install -y openjdk-17-jdk
cd /app && ./gradlew build
""",
    "csharp": """
wget https://dot.net/v1/dotnet-install.sh
chmod +x dotnet-install.sh
./dotnet-install.sh --channel 8.0
export PATH="$HOME/.dotnet:$PATH"
cd /app && dotnet restore && dotnet publish -c Release
""",
    "php": """
apt-get install -y php php-cli php-mbstring php-xml php-curl composer
cd /app && composer install --no-dev
""",
    "ruby": """
apt-get install -y ruby ruby-dev build-essential
gem install bundler
cd /app && bundle install --deployment
""",
    "elixir": """
wget https://packages.erlang-solutions.com/erlang-solutions_2.0_all.deb
dpkg -i erlang-solutions_2.0_all.deb
apt-get update && apt-get install -y esl-erlang elixir
cd /app && mix deps.get && mix compile
""",
    "scala": """
apt-get install -y openjdk-17-jdk
echo "deb https://repo.scala-sbt.org/scalasbt/debian all main" | tee /etc/apt/sources.list.d/sbt.list
apt-get update && apt-get install -y sbt
cd /app && sbt compile
""",
    "swift": """
apt-get install -y clang libicu-dev
wget https://download.swift.org/swift-5.9.2-release/ubuntu2204/swift-5.9.2-RELEASE/swift-5.9.2-RELEASE-ubuntu22.04.tar.gz
tar xzf swift-5.9.2-RELEASE-ubuntu22.04.tar.gz -C /usr/local
export PATH=/usr/local/swift-5.9.2-RELEASE-ubuntu22.04/usr/bin:$PATH
cd /app && swift build -c release
""",
    "dart": """
apt-get install -y apt-transport-https
wget -qO- https://dl-ssl.google.com/linux/linux_signing_key.pub | gpg --dearmor -o /usr/share/keyrings/dart.gpg
echo 'deb [signed-by=/usr/share/keyrings/dart.gpg] https://storage.googleapis.com/download.dartlang.org/linux/debian stable main' | tee /etc/apt/sources.list.d/dart_stable.list
apt-get update && apt-get install -y dart
cd /app && dart pub get
""",
    "cpp": """
apt-get install -y build-essential cmake
cd /app && cmake -B build && cmake --build build
""",
}

# Language indicators for detection
LANGUAGE_INDICATORS = {
    "python": {
        "files": ["requirements.txt", "pyproject.toml", "setup.py", "Pipfile"],
        "extensions": [".py"],
        "frameworks": {
            "flask": ["flask"],
            "django": ["django"],
            "fastapi": ["fastapi", "uvicorn"],
        }
    },
    "javascript": {
        "files": ["package.json"],
        "extensions": [".js", ".jsx"],
        "frameworks": {
            "nextjs": ["next"],
            "nuxt": ["nuxt"],
            "express": ["express"],
            "nestjs": ["@nestjs/core"],
        }
    },
    "typescript": {
        "files": ["package.json", "tsconfig.json"],
        "extensions": [".ts", ".tsx"],
        "frameworks": {
            "nextjs": ["next"],
            "nuxt": ["nuxt"],
            "nestjs": ["@nestjs/core"],
        }
    },
    "deno": {
        "files": ["deno.json", "deno.jsonc", "deno.lock"],
        "extensions": [".ts"],
    },
    "bun": {
        "files": ["bun.lockb", "bunfig.toml"],
        "extensions": [".ts", ".js"],
    },
    "go": {
        "files": ["go.mod", "go.sum"],
        "extensions": [".go"],
        "frameworks": {
            "gin": ["github.com/gin-gonic/gin"],
            "fiber": ["github.com/gofiber/fiber"],
            "echo": ["github.com/labstack/echo"],
        }
    },
    "rust": {
        "files": ["Cargo.toml", "Cargo.lock"],
        "extensions": [".rs"],
        "frameworks": {
            "actix": ["actix-web"],
            "rocket": ["rocket"],
            "axum": ["axum"],
        }
    },
    "java": {
        "files": ["pom.xml", "build.gradle", "build.gradle.kts"],
        "extensions": [".java"],
        "frameworks": {
            "spring": ["spring-boot", "org.springframework"],
            "quarkus": ["quarkus"],
        }
    },
    "kotlin": {
        "files": ["build.gradle.kts"],
        "extensions": [".kt", ".kts"],
        "frameworks": {
            "ktor": ["io.ktor"],
            "spring": ["spring-boot"],
        }
    },
    "csharp": {
        "files": ["*.csproj", "*.sln"],
        "extensions": [".cs"],
        "frameworks": {
            "aspnet": ["Microsoft.AspNetCore"],
        }
    },
    "php": {
        "files": ["composer.json", "composer.lock"],
        "extensions": [".php"],
        "frameworks": {
            "laravel": ["laravel/framework"],
            "symfony": ["symfony/framework-bundle"],
        }
    },
    "ruby": {
        "files": ["Gemfile", "Gemfile.lock"],
        "extensions": [".rb"],
        "frameworks": {
            "rails": ["rails"],
            "sinatra": ["sinatra"],
        }
    },
    "elixir": {
        "files": ["mix.exs", "mix.lock"],
        "extensions": [".ex", ".exs"],
        "frameworks": {
            "phoenix": ["phoenix"],
        }
    },
    "scala": {
        "files": ["build.sbt"],
        "extensions": [".scala"],
    },
    "swift": {
        "files": ["Package.swift"],
        "extensions": [".swift"],
        "frameworks": {
            "vapor": ["vapor"],
        }
    },
    "dart": {
        "files": ["pubspec.yaml"],
        "extensions": [".dart"],
    },
    "cpp": {
        "files": ["CMakeLists.txt", "Makefile"],
        "extensions": [".c", ".cpp", ".cc", ".h", ".hpp"],
    },
}

# Kubernetes indicators
K8S_INDICATORS = {
    "directories": ["k8s", "kubernetes", "deploy", "manifests", ".k8s"],
    "files": ["deployment.yaml", "deployment.yml", "k8s.yaml", "k8s.yml"],
    "patterns": ["*-deployment.yaml", "*-service.yaml", "*.k8s.yaml"],
    "helm": ["Chart.yaml", "values.yaml"],
}

# Database indicators
DATABASE_INDICATORS = {
    "postgres": [
        "psycopg2", "psycopg2-binary", "asyncpg",  # Python
        "pg", "postgres", "node-postgres",          # Node.js
        "github.com/lib/pq", "pgx",                 # Go
    ],
    "mysql": [
        "mysql-connector-python", "pymysql", "mysqlclient",  # Python
        "mysql", "mysql2",                                    # Node.js
        "github.com/go-sql-driver/mysql",                    # Go
    ],
    "mongodb": [
        "pymongo", "motor",           # Python
        "mongodb", "mongoose",        # Node.js
        "go.mongodb.org/mongo-driver",# Go
    ],
    "redis": [
        "redis", "aioredis",          # Python
        "redis", "ioredis",           # Node.js
        "github.com/go-redis/redis",  # Go
    ],
    "sqlite": [
        "sqlite3",                    # Python
        "better-sqlite3",             # Node.js
        "github.com/mattn/go-sqlite3",# Go
    ],
}

# AWS AMI IDs by region (Ubuntu 22.04 LTS)
AWS_AMIS = {
    "us-east-1": "ami-0c7217cdde317cfec",
    "us-east-2": "ami-05fb0b8c1424f266b",
    "us-west-1": "ami-0ce2cb35386fc22e9",
    "us-west-2": "ami-008fe2fc65df48dac",
    "eu-west-1": "ami-0905a3c97561e0b69",
    "eu-central-1": "ami-0faab6bdbac9486fb",
    "ap-southeast-1": "ami-078c1149d8ad719a7",
    "ap-northeast-1": "ami-0d52744d6551d851e",
}

