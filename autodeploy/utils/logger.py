"""Structured logging for autodeploy."""

import logging
import json
import sys
from datetime import datetime
from typing import Any, Dict, Optional
from pathlib import Path
from contextlib import contextmanager
import time


class JSONFormatter(logging.Formatter):
    """JSON log formatter for structured logging."""
    
    def format(self, record: logging.LogRecord) -> str:
        log_entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }
        
        # Add extra fields
        if hasattr(record, "extra"):
            log_entry.update(record.extra)
        
        # Add exception info if present
        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)
        
        return json.dumps(log_entry)


class TextFormatter(logging.Formatter):
    """Human-readable text formatter."""
    
    def format(self, record: logging.LogRecord) -> str:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        level = record.levelname
        message = record.getMessage()
        
        # Add extra context if present
        extra = ""
        if hasattr(record, "extra") and record.extra:
            extra = " | " + " ".join(f"{k}={v}" for k, v in record.extra.items())
        
        return f"[{timestamp}] {level:8} {message}{extra}"


class DeploymentLogger:
    """Structured logger for deployment operations."""
    
    def __init__(self, name: str = "autodeploy", level: str = "INFO", use_json: bool = False):
        self.logger = logging.getLogger(name)
        self.logger.setLevel(getattr(logging, level.upper()))
        
        # Clear existing handlers
        self.logger.handlers = []
        
        # Console handler
        handler = logging.StreamHandler(sys.stdout)
        
        if use_json:
            handler.setFormatter(JSONFormatter())
        else:
            handler.setFormatter(TextFormatter())
        
        self.logger.addHandler(handler)
        
        # Deployment context
        self.deployment_id: Optional[str] = None
        self.phase: Optional[str] = None
    
    def set_deployment_id(self, deployment_id: str):
        """Set current deployment ID for correlation."""
        self.deployment_id = deployment_id
    
    def set_phase(self, phase: str):
        """Set current deployment phase."""
        self.phase = phase
    
    def _log(self, level: str, message: str, **kwargs):
        """Internal logging method."""
        extra = {
            "deployment_id": self.deployment_id,
            "phase": self.phase,
            **kwargs
        }
        # Remove None values
        extra = {k: v for k, v in extra.items() if v is not None}
        
        record = self.logger.makeRecord(
            self.logger.name,
            getattr(logging, level.upper()),
            "",
            0,
            message,
            (),
            None
        )
        record.extra = extra
        self.logger.handle(record)
    
    def info(self, message: str, **kwargs):
        """Log info message."""
        self._log("info", message, **kwargs)
    
    def warning(self, message: str, **kwargs):
        """Log warning message."""
        self._log("warning", message, **kwargs)
    
    def error(self, message: str, **kwargs):
        """Log error message."""
        self._log("error", message, **kwargs)
    
    def debug(self, message: str, **kwargs):
        """Log debug message."""
        self._log("debug", message, **kwargs)
    
    def success(self, message: str, **kwargs):
        """Log success message (info level with success context)."""
        self._log("info", f"✓ {message}", **kwargs)
    
    @contextmanager
    def phase_context(self, phase: str):
        """Context manager for logging phases."""
        previous_phase = self.phase
        self.phase = phase
        start_time = time.time()
        
        self.info(f"Starting: {phase}")
        
        try:
            yield
            duration = time.time() - start_time
            self.success(f"Completed: {phase}", duration_seconds=round(duration, 2))
        except Exception as e:
            duration = time.time() - start_time
            self.error(
                f"Failed: {phase}",
                error=str(e),
                duration_seconds=round(duration, 2)
            )
            raise
        finally:
            self.phase = previous_phase
    
    def deployment_started(self, repo_url: str, description: str):
        """Log deployment start."""
        self.info(
            "Deployment started",
            repo_url=repo_url,
            description=description
        )
    
    def analysis_complete(self, result: Dict[str, Any]):
        """Log analysis completion."""
        self.info(
            "Repository analysis complete",
            language=result.get("language"),
            framework=result.get("framework"),
            confidence=result.get("confidence")
        )
    
    def terraform_output(self, command: str, return_code: int):
        """Log Terraform command output."""
        self.info(
            f"Terraform {command} completed",
            return_code=return_code
        )
    
    def deployment_complete(self, public_ip: str, url: str):
        """Log deployment completion."""
        self.success(
            "Deployment complete",
            public_ip=public_ip,
            url=url
        )


# Global logger instance
logger = DeploymentLogger()

