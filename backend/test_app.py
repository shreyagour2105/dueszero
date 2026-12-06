#!/usr/bin/env python3

import sys
import os

# Add the backend directory to Python path
sys.path.insert(0, '/Users/shreya/dueszero/backend')

try:
    from app.main import app
    from app.api.v1.health import router

    print("Backend imports successful!")
    print("FastAPI app created successfully")
    print("Health endpoint available")

    # Test the health endpoint
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()