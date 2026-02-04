#!/bin/bash
#
# start.sh - Start script for Gnome Clipboard History Manager
#
# This script activates the virtual environment and starts the application.
#
# Usage:
#   ./start.sh

set -e

# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "ERROR: Virtual environment not found."
    echo "Please run ./install.sh first to set up the environment."
    exit 1
fi

# Activate virtual environment
source venv/bin/activate

# Start the application
python main.py
