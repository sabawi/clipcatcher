#!/bin/bash
#
# install.sh - Installation script for Gnome Clipboard History Manager
#
# This script sets up a Python virtual environment and installs all required
# dependencies for the clipboard manager application.
#
# Usage:
#   ./install.sh
#
# System Requirements (Debian/Ubuntu):
#   sudo apt-get install python3-gi gir1.2-gtk-3.0 python3-dev libcairo2-dev pkg-config

set -e  # Exit on error

echo "=========================================="
echo "Gnome Clipboard History Manager Installer"
echo "=========================================="
echo ""

# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Check Python version
PYTHON_VERSION=$(python3 --version 2>&1 | cut -d' ' -f2 | cut -d'.' -f1-2)
REQUIRED_VERSION="3.8"

if [ "$(printf '%s\n' "$REQUIRED_VERSION" "$PYTHON_VERSION" | sort -V | head -n1)" != "$REQUIRED_VERSION" ]; then
    echo "ERROR: Python $REQUIRED_VERSION or higher is required (found $PYTHON_VERSION)"
    exit 1
fi

echo "Python version: $PYTHON_VERSION"
echo ""

# Check for system dependencies
echo "Checking system dependencies..."
MISSING_DEPS=""

if ! dpkg -l | grep -q "python3-gi"; then
    MISSING_DEPS="$MISSING_DEPS python3-gi"
fi

if ! dpkg -l | grep -q "gir1.2-gtk-3.0"; then
    MISSING_DEPS="$MISSING_DEPS gir1.2-gtk-3.0"
fi

if ! dpkg -l | grep -q "libcairo2-dev"; then
    MISSING_DEPS="$MISSING_DEPS libcairo2-dev"
fi

if [ -n "$MISSING_DEPS" ]; then
    echo "WARNING: Missing system dependencies detected:$MISSING_DEPS"
    echo ""
    echo "To install system dependencies on Debian/Ubuntu, run:"
    echo "  sudo apt-get update"
    echo "  sudo apt-get install -y python3-gi gir1.2-gtk-3.0 python3-dev libcairo2-dev pkg-config"
    echo ""
    read -p "Continue anyway? (y/N) " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
else
    echo "System dependencies OK"
fi

echo ""

# Create virtual environment if it doesn't exist
if [ ! -d "venv" ]; then
    echo "Creating Python virtual environment..."
    python3 -m venv venv
    echo "Virtual environment created"
else
    echo "Virtual environment already exists"
fi

# Activate virtual environment
echo "Activating virtual environment..."
source venv/bin/activate

# Upgrade pip
echo "Upgrading pip..."
pip install --upgrade pip

# Install requirements
echo ""
echo "Installing Python dependencies..."
echo "This may take a few minutes..."
pip install -r requirements.txt

echo ""
echo "=========================================="
echo "Installation Complete!"
echo "=========================================="
echo ""
echo "To run the application:"
echo "  ./start.sh"
echo ""
echo "Or manually:"
echo "  source venv/bin/activate"
echo "  python main.py"
echo ""
