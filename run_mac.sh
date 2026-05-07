#!/bin/bash

cd "$(dirname "$0")"

if ! command -v python3 &> /dev/null
then
    echo "Python 3 is not installed or not available from Terminal."
    echo "Install Python 3 first, then run this launcher again."
    read -p "Press Enter to close..."
    exit 1
fi

if [ ! -d ".venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
fi

source .venv/bin/activate

echo "Upgrading pip..."
python -m pip install --upgrade pip setuptools wheel

echo "Installing requirements..."
python -m pip install -r requirements.txt

echo "Starting Specification Viewer..."
python -m streamlit run app.py

read -p "Press Enter to close..."
