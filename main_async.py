"""
Async version of the Financial Document Analyzer API with Redis/Celery queue support.

This version provides both synchronous and asynchronous endpoints:
- /analyze: Synchronous analysis (same as main.py)
- /analyze/async: Asynchronous analysis with task queuing
- /status/{task_id}: Check analysis progress and results

Requirements:
- Redis server running
- Celery worker running: celery -A worker worker --loglevel=info
"""

from fastapi import FastAPI, File, UploadFile, Form, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse
import os
import uuid
import asyncio
from typing import Optional

from crewai import Crew, Process
from agents import financial_analyst
from task import analyze_financial_document as financial_analysis_task

# Import queue functionality (optional)
try:
    from worker import submit_analysis_task, get_task_status
    QUEUE_AVAILABLE = True
except ImportError:
    QUEUE_AVAILABLE = False

app = FastAPI(
    title="Financial Document Analyzer (Async)",
    description="AI-powered financial document analysis with queue support",
    version="2.0.0"
)


def run_crew(query: str, file_path: str = "data/sample.pdf"):
    """Run the CrewAI financial analysis crew."""
    financial_crew = Crew(
        agents=[financial_analyst],
        tasks=[financial_analysis_task],
        process=Process.sequential,
    )
    
    result = financial_crew.kickoff({'query': query, 'file_path': file_path})
    return result


async def validate_and_save_file(file: UploadFile) -> tuple[str, bytes]:
    """Validate uploaded file and save it temporarily."""
    # Validate file type
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")
    
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")
    
    # Read and validate file content
    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large. Maximum size is 10MB")
    
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="File is empty")
    
    # Save file
    file_id = str(uuid.uuid4())
    file_path = f"data/financial_document_{file_id}.pdf"
    
    os.makedirs("data", exist_ok=True)
    with open(file_path, "wb") as f:
        f.write(content)
    
    # Verify file was saved
    if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
        raise HTTPException(status_code=500, detail="Failed to save uploaded file")
    
    return file_path, content


def cleanup_file(file_path: str):
    """Clean up temporary file."""
    if os.path.exists(file_path):
        try:
            os.remove(file_path)
        except Exception as e:
            print(f"Warning: Failed to cleanup file {file_path}: {e}")


@app.get("/")
async def root():
    """Health check endpoint."""
    return {
        "message": "Financial Document Analyzer API (Async) is running",
        "queue_support": QUEUE_AVAILABLE,
        "endpoints": {
            "sync_analysis": "/analyze",
            "async_analysis": "/analyze/async" if QUEUE_AVAILABLE else None,
            "status_check": "/status/{task_id}" if QUEUE_AVAILABLE else None
        }
    }


@app.post("/analyze")
async def analyze_financial_document_sync(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    query: str = Form(default="Analyze this financial document for investment insights")
):
    """Synchronous financial document analysis (same as original API)."""
    
    # Validate and sanitize query
    if not query or query.strip() == "":
        query = "Analyze this financial document for investment insights"
    query = query.strip()[:1000]
    
    try:
        # Validate and save file
        file_path, content = await validate_and_save_file(file)
        
        # Schedule cleanup for after response
        background_tasks.add_task(cleanup_file, file_path)
        
        # Run analysis synchronously
        response = run_crew(query=query, file_path=file_path)
        
        if not response:
            raise HTTPException(status_code=500, detail="Analysis returned empty result")
        
        return {
            "status": "success",
            "mode": "synchronous",
            "query": query,
            "analysis": str(response),
            "file_processed": file.filename,
            "file_size_bytes": len(content)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing financial document: {str(e)}")


@app.post("/analyze/async")
async def analyze_financial_document_async(
    file: UploadFile = File(...),
    query: str = Form(default="Analyze this financial document for investment insights"),
    persistent: bool = Form(default=False, description="Keep file for later analysis (use with caution)")
):
    """Asynchronous financial document analysis using Celery queue."""
    
    if not QUEUE_AVAILABLE:
        raise HTTPException(
            status_code=503, 
            detail="Queue system not available. Install Redis and Celery dependencies."
        )
    
    # Validate and sanitize query
    if not query or query.strip() == "":
        query = "Analyze this financial document for investment insights"
    query = query.strip()[:1000]
    
    try:
        # Validate and save file
        file_path, content = await validate_and_save_file(file)
        
        # Submit to queue
        task_id = submit_analysis_task(query, file_path)
        
        return {
            "status": "accepted",
            "mode": "asynchronous",
            "task_id": task_id,
            "query": query,
            "file_processed": file.filename,
            "file_size_bytes": len(content),
            "status_url": f"/status/{task_id}",
            "message": "Analysis started. Use the status_url to check progress.",
            "persistent_file": persistent
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error submitting analysis task: {str(e)}")


@app.get("/status/{task_id}")
async def get_analysis_status(task_id: str):
    """Get the status and results of an asynchronous analysis task."""
    
    if not QUEUE_AVAILABLE:
        raise HTTPException(
            status_code=503, 
            detail="Queue system not available. Install Redis and Celery dependencies."
        )
    
    try:
        status_info = get_task_status(task_id)
        
        # Add helpful information based on state
        if status_info['state'] == 'PENDING':
            status_info['estimated_wait'] = "1-3 minutes"
        elif status_info['state'] == 'PROCESSING':
            progress_percent = int((status_info.get('current', 0) / status_info.get('total', 1)) * 100)
            status_info['progress_percent'] = progress_percent
        elif status_info['state'] == 'SUCCESS':
            # Clean up any temporary files if analysis is complete
            pass  # Files are cleaned up by worker
        
        return status_info
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving task status: {str(e)}")


@app.get("/queue/info")
async def get_queue_info():
    """Get information about the queue system."""
    
    if not QUEUE_AVAILABLE:
        return {
            "queue_available": False,
            "message": "Queue system not installed. To enable:",
            "installation_steps": [
                "pip install redis celery",
                "Start Redis: redis-server",
                "Start worker: celery -A worker worker --loglevel=info",
                "Optional monitoring: celery -A worker flower"
            ]
        }
    
    try:
        # Try to get basic queue information
        from worker import celery_app
        
        # Get active tasks (this requires flower or direct celery inspection)
        i = celery_app.control.inspect()
        stats = i.stats()
        active = i.active()
        
        return {
            "queue_available": True,
            "redis_url": os.getenv('REDIS_URL', 'redis://localhost:6379/0'),
            "worker_stats": stats,
            "active_tasks": len(active.values()) if active else 0,
            "monitoring_url": "http://localhost:5555" if os.getenv('FLOWER_PORT') else None
        }
        
    except Exception as e:
        return {
            "queue_available": True,
            "status": "Queue system installed but may not be running",
            "error": str(e),
            "troubleshooting": [
                "Ensure Redis server is running: redis-server",
                "Ensure Celery worker is running: celery -A worker worker --loglevel=info"
            ]
        }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001, reload=True)
