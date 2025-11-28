"""Tests for the repository analyzer."""

import pytest
from autodeploy.analyzer.repo_analyzer import RepoAnalyzer
from autodeploy.analyzer.language_detector import LanguageDetector
from autodeploy.analyzer.framework_detector import FrameworkDetector
from autodeploy.models.analysis import Language, Framework


class TestLanguageDetector:
    """Tests for language detection."""
    
    def test_detect_python_flask(self, flask_app_fixture):
        """Test detection of Python Flask app."""
        detector = LanguageDetector()
        result = detector.detect(str(flask_app_fixture))
        
        assert result["language"] == Language.PYTHON
    
    def test_detect_nodejs(self, node_app_fixture):
        """Test detection of Node.js app."""
        detector = LanguageDetector()
        result = detector.detect(str(node_app_fixture))
        
        assert result["language"] == Language.JAVASCRIPT
    
    def test_detect_unknown_language(self, temp_dir):
        """Test detection with empty directory."""
        detector = LanguageDetector()
        result = detector.detect(str(temp_dir))
        
        assert result["language"] == Language.UNKNOWN


class TestFrameworkDetector:
    """Tests for framework detection."""
    
    def test_detect_flask(self, flask_app_fixture):
        """Test detection of Flask framework."""
        detector = FrameworkDetector()
        result = detector.detect(str(flask_app_fixture), Language.PYTHON)
        
        assert result == Framework.FLASK
    
    def test_detect_express(self, node_app_fixture):
        """Test detection of Express framework."""
        detector = FrameworkDetector()
        result = detector.detect(str(node_app_fixture), Language.JAVASCRIPT)
        
        assert result == Framework.EXPRESS


class TestRepoAnalyzer:
    """Tests for the main repo analyzer."""
    
    def test_analyze_flask_app(self, flask_app_fixture):
        """Test full analysis of Flask app."""
        analyzer = RepoAnalyzer()
        result = analyzer.analyze(str(flask_app_fixture))
        
        assert result.language == Language.PYTHON
        assert result.framework == Framework.FLASK
        assert result.port == 5000
        assert result.repo_name == "flask_app"
    
    def test_analyze_node_app(self, node_app_fixture):
        """Test full analysis of Node.js app."""
        analyzer = RepoAnalyzer()
        result = analyzer.analyze(str(node_app_fixture))
        
        assert result.language == Language.JAVASCRIPT
        assert result.framework == Framework.EXPRESS
        assert result.port == 3000
    
    def test_analyze_k8s_app(self, k8s_app_fixture):
        """Test analysis of app with K8s config."""
        analyzer = RepoAnalyzer()
        result = analyzer.analyze(str(k8s_app_fixture))
        
        assert result.docker.has_dockerfile is True
        assert result.kubernetes.has_k8s is True
        assert len(result.kubernetes.manifests) == 2

