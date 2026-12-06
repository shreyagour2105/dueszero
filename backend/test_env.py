#!/usr/bin/env python3

import sys
import os

print("Python executable:", sys.executable)
print("Python version:", sys.version)
print("Current directory:", os.getcwd())

# Try importing basic modules
try:
    import fastapi
    print("FastAPI imported successfully")
except ImportError as e:
    print("FastAPI import error:", e)

try:
    import uvicorn
    print("Uvicorn imported successfully")
except ImportError as e:
    print("Uvicorn import error:", e)