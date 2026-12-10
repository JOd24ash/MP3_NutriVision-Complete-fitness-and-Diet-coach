"""
Health check and system status endpoints for monitoring and load balancers.
"""

from datetime import datetime
from typing import Dict, Any
import os

from sqlalchemy.orm import Session
from sqlalchemy import text

from .db.session import SessionLocal


def check_database() -> Dict[str, Any]:
    """Check database connectivity."""
    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
        db.close()
        return {"status": "healthy", "message": "Database connection successful"}
    except Exception as e:
        return {"status": "unhealthy", "message": f"Database error: {str(e)}"}


def check_vision_model() -> Dict[str, Any]:
    """Check if YOLO checkpoint is available."""
    checkpoint_path = os.environ.get("YOLO_CHECKPOINT_PATH", "")
    if not checkpoint_path:
        return {"status": "warning", "message": "No YOLO checkpoint configured"}
    
    from pathlib import Path
    full_path = Path(__file__).parent.parent / checkpoint_path
    if full_path.exists():
        return {"status": "healthy", "message": f"Checkpoint found at {checkpoint_path}"}
    return {"status": "unhealthy", "message": f"Checkpoint not found at {checkpoint_path}"}


def check_groq_api() -> Dict[str, Any]:
    """Check if Groq API key is configured."""
    api_key = os.environ.get("GROQ_API_KEY")
    if api_key:
        return {"status": "healthy", "message": "Groq API key configured"}
    return {"status": "warning", "message": "Groq API key not set - chat may use fallback"}


def get_health_status() -> Dict[str, Any]:
    """Comprehensive health check for all system components."""
    checks = {
        "database": check_database(),
        "vision_model": check_vision_model(),
        "groq_api": check_groq_api(),
    }
    
    # Overall status is unhealthy if any check is unhealthy
    overall_healthy = all(check["status"] != "unhealthy" for check in checks.values())
    
    return {
        "status": "healthy" if overall_healthy else "unhealthy",
        "timestamp": datetime.utcnow().isoformat(),
        "environment": os.environ.get("ENV", "development"),
        "checks": checks,
    }
