#!/bin/bash

# This script automates the setup and startup of the Portfolio Generator server.
# It ensures the virtual environment and dependencies are ready.

# --- Step 1: Navigate to the script's directory ---
# This ensures that all paths are relative to the project folder,
# no matter where you run the script from.
cd "$(dirname "$0")"

# --- Step 2: Check for the Virtual Environment ---
# We check if the .venv directory exists. If not, we need to create it.
if [ ! -d ".venv" ]; then
    echo "Virtual environment not found. Creating one now..."
    # Create the virtual environment
    python3 -m venv .venv
    
    echo "Installing dependencies (Pillow)..."
    # Install the required Pillow library into the new environment
    .venv/bin/pip install Pillow
else
    echo "Virtual environment found."
fi

# --- Step 3: Run the server ---
# We use the Python interpreter from our virtual environment to run the server.
echo "Starting the Portfolio Generator server..."
.venv/bin/python3 server.py
