"""Pytest fixtures for autodeploy tests."""

import pytest
import tempfile
import shutil
from pathlib import Path


@pytest.fixture
def temp_dir():
    """Create a temporary directory for tests."""
    dir_path = tempfile.mkdtemp()
    yield Path(dir_path)
    shutil.rmtree(dir_path)


@pytest.fixture
def flask_app_fixture(temp_dir):
    """Create a minimal Flask app fixture."""
    app_dir = temp_dir / "flask_app"
    app_dir.mkdir()
    
    # requirements.txt
    (app_dir / "requirements.txt").write_text("flask==3.0.0\ngunicorn==21.2.0\n")
    
    # app.py
    (app_dir / "app.py").write_text('''
from flask import Flask
app = Flask(__name__)

@app.route("/")
def hello():
    return "Hello, World!"

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
''')
    
    return app_dir


@pytest.fixture
def node_app_fixture(temp_dir):
    """Create a minimal Node.js app fixture."""
    app_dir = temp_dir / "node_app"
    app_dir.mkdir()
    
    # package.json
    (app_dir / "package.json").write_text('''{
  "name": "test-app",
  "version": "1.0.0",
  "main": "index.js",
  "scripts": {
    "start": "node index.js"
  },
  "dependencies": {
    "express": "^4.18.2"
  }
}''')
    
    # index.js
    (app_dir / "index.js").write_text('''
const express = require('express');
const app = express();

app.get('/', (req, res) => {
  res.send('Hello, World!');
});

app.listen(3000, '0.0.0.0', () => {
  console.log('Server running on port 3000');
});
''')
    
    return app_dir


@pytest.fixture
def k8s_app_fixture(temp_dir):
    """Create an app with Kubernetes configs."""
    app_dir = temp_dir / "k8s_app"
    app_dir.mkdir()
    k8s_dir = app_dir / "k8s"
    k8s_dir.mkdir()
    
    # Basic app
    (app_dir / "requirements.txt").write_text("flask==3.0.0\n")
    (app_dir / "app.py").write_text('from flask import Flask; app = Flask(__name__)')
    
    # Dockerfile
    (app_dir / "Dockerfile").write_text('''
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
EXPOSE 5000
CMD ["python", "app.py"]
''')
    
    # K8s deployment
    (k8s_dir / "deployment.yaml").write_text('''
apiVersion: apps/v1
kind: Deployment
metadata:
  name: test-app
spec:
  replicas: 2
  selector:
    matchLabels:
      app: test-app
  template:
    metadata:
      labels:
        app: test-app
    spec:
      containers:
      - name: app
        image: test-app:latest
        ports:
        - containerPort: 5000
''')
    
    # K8s service
    (k8s_dir / "service.yaml").write_text('''
apiVersion: v1
kind: Service
metadata:
  name: test-app
spec:
  type: LoadBalancer
  ports:
  - port: 80
    targetPort: 5000
  selector:
    app: test-app
''')
    
    return app_dir

