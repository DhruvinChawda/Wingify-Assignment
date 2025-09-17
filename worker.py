"""
Celery Worker for Background Financial Document Processing

This module provides async task processing capabilities using Celery and Redis
for handling concurrent financial document analysis requests.

Usage:
    # Start Redis server
    redis-server
    
    # Start Celery worker
    celery -A worker worker --loglevel=info
    
    # Start Celery flower for monitoring (optional)
    celery -A worker flower
"""

import os
from celery import Celery
from celery.result import AsyncResult
from typing import Dict, Any
import uuid

from agents import financial_analyst
from task import analyze_financial_document as financial_analysis_task
from crewai import Crew, Process

# Redis connection configuration
REDIS_URL = os.getenv('REDIS_URL', 'redis://localhost:6379/0')

# Initialize Celery app
celery_app = Celery(
    'financial_document_analyzer',
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=['worker']
)

# Celery configuration
celery_app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='UTC',
    enable_utc=True,
    task_track_started=True,
    task_time_limit=300,  # 5 minutes timeout
    worker_prefetch_multiplier=1,
    result_expires=3600,  # Results expire in 1 hour
)


@celery_app.task(bind=True, name='analyze_document')
def analyze_document_task(self, query: str, file_path: str) -> Dict[str, Any]:
    """
    Background task to analyze financial documents using CrewAI.
    
    Args:
        query: User's analysis query
        file_path: Path to the uploaded PDF file
        
    Returns:
        Dict containing analysis results
    """
    try:
        # Update task state to indicate processing started
        self.update_state(
            state='PROCESSING',
            meta={'current': 0, 'total': 1, 'status': 'Starting financial analysis...'}
        )
        
        # Create CrewAI crew for analysis
        financial_crew = Crew(
            agents=[financial_analyst],
            tasks=[financial_analysis_task],
            process=Process.sequential,
        )
        
        # Update progress
        self.update_state(
            state='PROCESSING',
            meta={'current': 0.5, 'total': 1, 'status': 'Running CrewAI analysis...'}
        )
        
        # Execute the analysis
        result = financial_crew.kickoff({'query': query, 'file_path': file_path})
        
        # Update progress to completion
        self.update_state(
            state='PROCESSING',
            meta={'current': 1, 'total': 1, 'status': 'Analysis complete'}
        )
        
        return {
            'status': 'success',
            'query': query,
            'analysis': str(result),
            'task_id': self.request.id
        }
        
    except Exception as e:
        # Handle any errors during processing
        self.update_state(
            state='FAILURE',
            meta={'error': str(e), 'status': 'Analysis failed'}
        )
        raise


def submit_analysis_task(query: str, file_path: str) -> str:
    """
    Submit a financial document analysis task to the queue.
    
    Args:
        query: User's analysis query
        file_path: Path to the uploaded PDF file
        
    Returns:
        Task ID for tracking progress
    """
    task = analyze_document_task.delay(query, file_path)
    return task.id


def get_task_status(task_id: str) -> Dict[str, Any]:
    """
    Get the status and result of a background task.
    
    Args:
        task_id: The ID of the task to check
        
    Returns:
        Dict containing task status and results
    """
    try:
        result = AsyncResult(task_id, app=celery_app)
        
        if result.state == 'PENDING':
            response = {
                'state': result.state,
                'status': 'Task is waiting in queue...',
                'current': 0,
                'total': 1
            }
        elif result.state == 'PROCESSING':
            response = {
                'state': result.state,
                'current': result.info.get('current', 0),
                'total': result.info.get('total', 1),
                'status': result.info.get('status', 'Processing...')
            }
        elif result.state == 'SUCCESS':
            response = {
                'state': result.state,
                'current': 1,
                'total': 1,
                'status': 'Analysis completed successfully',
                'result': result.result
            }
        else:  # FAILURE or other states
            response = {
                'state': result.state,
                'current': 1,
                'total': 1,
                'status': 'Analysis failed',
                'error': str(result.info.get('error', 'Unknown error'))
            }
            
        return response
        
    except Exception as e:
        return {
            'state': 'ERROR',
            'status': f'Failed to get task status: {str(e)}'
        }


if __name__ == '__main__':
    # For development - start worker directly
    celery_app.start()
