#!/usr/bin/env python3
"""
Setup script for Financial Document Analyzer

This script helps with initial setup and configuration of the project.

Usage:
    python setup.py --basic          # Basic setup (core functionality only)
    python setup.py --full           # Full setup (includes queue and database)
    python setup.py --check          # Check system requirements
    python setup.py --env            # Setup environment file
"""

import os
import sys
import argparse
import subprocess
from pathlib import Path

def check_python_version():
    """Check if Python version is compatible."""
    if sys.version_info < (3, 8):
        print("❌ Error: Python 3.8 or higher is required")
        print(f"Current version: {sys.version}")
        return False
    print(f"✅ Python version: {sys.version}")
    return True

def check_pip():
    """Check if pip is available."""
    try:
        subprocess.run([sys.executable, "-m", "pip", "--version"], 
                      capture_output=True, check=True)
        print("✅ pip is available")
        return True
    except subprocess.CalledProcessError:
        print("❌ Error: pip is not available")
        return False

def install_requirements(full_setup=False):
    """Install Python requirements."""
    print("📦 Installing Python dependencies...")
    
    try:
        # Install core requirements
        subprocess.run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"], 
                      check=True)
        print("✅ Core dependencies installed successfully")
        
        if full_setup:
            print("📦 Installing optional dependencies...")
            # Optional dependencies are already in requirements.txt
            print("✅ Optional dependencies included in requirements.txt")
            
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Error installing dependencies: {e}")
        return False

def create_env_file():
    """Create .env file with template configuration."""
    env_path = Path(".env")
    
    if env_path.exists():
        response = input("📝 .env file already exists. Overwrite? (y/N): ")
        if response.lower() != 'y':
            print("⏭️  Skipping .env file creation")
            return True
    
    env_template = """# OpenAI API Configuration
OPENAI_API_KEY=your_openai_api_key_here

# Optional: Serper API for web search
SERPER_API_KEY=your_serper_api_key_here

# Optional: Redis configuration for queue system
REDIS_URL=redis://localhost:6379/0

# Optional: Database configuration
DATABASE_URL=sqlite:///./financial_analyzer.db
# For PostgreSQL: postgresql://user:password@localhost/dbname

# Optional: Celery flower monitoring
FLOWER_PORT=5555

# Application settings
API_HOST=0.0.0.0
API_PORT=8000
DEBUG=True
"""
    
    with open(env_path, 'w') as f:
        f.write(env_template)
    
    print("✅ Created .env file template")
    print("📝 Please edit .env file and add your API keys")
    return True

def create_directories():
    """Create necessary directories."""
    directories = ['data', 'logs']
    
    for dir_name in directories:
        dir_path = Path(dir_name)
        if not dir_path.exists():
            dir_path.mkdir()
            print(f"✅ Created directory: {dir_name}")
        else:
            print(f"📁 Directory already exists: {dir_name}")
    
    return True

def check_redis():
    """Check if Redis is available (for full setup)."""
    try:
        subprocess.run(["redis-server", "--version"], 
                      capture_output=True, check=True)
        print("✅ Redis server is installed")
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("⚠️  Redis server not found")
        print("   For queue functionality, install Redis:")
        print("   - Windows: https://redis.io/download")
        print("   - macOS: brew install redis")
        print("   - Ubuntu: sudo apt-get install redis-server")
        return False

def initialize_database():
    """Initialize the database."""
    try:
        from database import init_database
        init_database()
        print("✅ Database initialized successfully")
        return True
    except ImportError:
        print("⚠️  Database module not available (missing dependencies)")
        return False
    except Exception as e:
        print(f"❌ Error initializing database: {e}")
        return False

def run_basic_test():
    """Run a basic test to verify installation."""
    print("🧪 Running basic tests...")
    
    try:
        # Test imports
        import fastapi
        import crewai
        from agents import financial_analyst
        from tools import read_data_tool
        print("✅ All core imports successful")
        
        # Test API startup (without actually starting server)
        from main import app
        print("✅ FastAPI app creation successful")
        
        return True
    except Exception as e:
        print(f"❌ Basic test failed: {e}")
        return False

def print_setup_complete(full_setup=False):
    """Print completion message with next steps."""
    print("\n🎉 Setup completed successfully!")
    print("\n📋 Next steps:")
    print("1. Edit .env file and add your OpenAI API key")
    print("2. Start the application:")
    print("   python main.py")
    print("3. Open your browser to: http://localhost:8000")
    print("4. Check API documentation: http://localhost:8000/docs")
    
    if full_setup:
        print("\n🔄 For queue functionality:")
        print("1. Start Redis server: redis-server")
        print("2. Start Celery worker: celery -A worker worker --loglevel=info")
        print("3. Use async API: python main_async.py (runs on port 8001)")
        print("4. Optional monitoring: celery -A worker flower")

def main():
    parser = argparse.ArgumentParser(description="Setup Financial Document Analyzer")
    parser.add_argument("--basic", action="store_true", help="Basic setup only")
    parser.add_argument("--full", action="store_true", help="Full setup with all features")
    parser.add_argument("--check", action="store_true", help="Check system requirements")
    parser.add_argument("--env", action="store_true", help="Setup environment file only")
    
    args = parser.parse_args()
    
    if not any([args.basic, args.full, args.check, args.env]):
        # No arguments provided, ask user
        print("🚀 Financial Document Analyzer Setup")
        print("1. Basic setup (core functionality)")
        print("2. Full setup (includes queue and database)")
        print("3. Check requirements only")
        print("4. Setup .env file only")
        
        choice = input("Choose setup type (1-4): ").strip()
        if choice == "1":
            args.basic = True
        elif choice == "2":
            args.full = True
        elif choice == "3":
            args.check = True
        elif choice == "4":
            args.env = True
        else:
            print("Invalid choice. Using basic setup.")
            args.basic = True
    
    print(f"\n🔧 Starting setup...")
    
    # Check system requirements
    if not check_python_version():
        return 1
    
    if not check_pip():
        return 1
    
    if args.check:
        print("✅ System requirements check completed")
        return 0
    
    # Environment file setup
    if args.env:
        create_env_file()
        return 0
    
    # Full setup process
    success = True
    
    success &= create_directories()
    success &= create_env_file()
    success &= install_requirements(full_setup=args.full)
    
    if args.full:
        check_redis()  # Non-blocking check
        success &= initialize_database()
    
    success &= run_basic_test()
    
    if success:
        print_setup_complete(full_setup=args.full)
        return 0
    else:
        print("\n❌ Setup completed with errors")
        print("Please check the error messages above and resolve any issues.")
        return 1

if __name__ == "__main__":
    sys.exit(main())
