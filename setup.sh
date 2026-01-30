#!/bin/bash

# 3D Printer Monitor Setup Script
# Sets up virtual environment, installs dependencies, and configures auto-start

set -e

echo "=== 3D Printer Monitor Setup ==="

# Step 1: Install system dependencies
echo "Installing system dependencies..."
sudo apt update
sudo apt upgrade -y
sudo apt install -y python3 python3-pip python3-venv git
sudo apt install -y python3-pil python3-pil.imagetk python3-numpy libsdl2-dev libsdl2-image-dev libsdl2-mixer-dev libsdl2-ttf-dev
sudo apt install -y fbi  # Framebuffer image viewer

# Step 2: Create virtual environment
echo "Creating Python virtual environment..."
if [ ! -d "venv" ]; then
    python3 -m venv venv
else
    echo "Virtual environment already exists"
fi

# Step 3: Activate virtual environment and install Python packages
echo "Activating virtual environment and installing Python packages..."
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

# Step 4: Test the display
echo "Testing display with FBI..."
python3 fbi_test.py

# Step 5: Create systemd service for auto-start
echo "Setting up auto-start service..."
SERVICE_CONTENT="[Unit]
Description=3D Printer Monitor
After=network.target

[Service]
ExecStart=$(pwd)/venv/bin/python3 $(pwd)/fbi_monitor.py
WorkingDirectory=$(pwd)
User=pi
Group=pi
Restart=always
RestartSec=10
Environment=DISPLAY=

[Install]
WantedBy=multi-user.target"

echo "$SERVICE_CONTENT" | sudo tee /etc/systemd/system/printer-monitor.service

# Step 6: Enable and start the service
echo "Enabling and starting printer monitor service..."
sudo systemctl daemon-reload
sudo systemctl enable printer-monitor
sudo systemctl start printer-monitor

# Step 7: Show status
echo "Checking service status..."
sudo systemctl status printer-monitor

echo ""
echo "=== Setup Complete ==="
echo ""
echo "The printer monitor is now running and will auto-start on boot."
echo "Service commands:"
echo "  sudo systemctl status printer-monitor  # Check status"
echo "  sudo systemctl stop printer-monitor     # Stop service"
echo "  sudo systemctl start printer-monitor    # Start service"
echo "  sudo systemctl restart printer-monitor   # Restart service"
echo ""
echo "To run manually:"
echo "  source venv/bin/activate"
echo "  python3 fbi_monitor.py"
