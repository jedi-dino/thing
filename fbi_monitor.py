#!/usr/bin/env python3
"""
FBI-based 3D Printer Monitor
Generates images and displays them using fbi command
"""

import json
import time
import os
import sys
import subprocess
import threading
from PIL import Image, ImageDraw, ImageFont
import requests

# Add current directory to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from printer_clients import create_printer_client

class FBIPrinterMonitor:
    def __init__(self, config_path="config.json"):
        # Load configuration
        self.config = self._load_config(config_path)
        self.display_config = self.config.get('display', {})
        self.printers_config = self.config.get('printers', {})
        
        # Display settings (smaller text for better fit)
        self.width = 480
        self.height = 320
        
        # Create printer clients
        self.printers = {}
        for printer_id, printer_config in self.printers_config.items():
            if printer_config.get('enabled', True):
                try:
                    self.printers[printer_id] = create_printer_client(printer_config)
                    print(f"Initialized {printer_config.get('name', printer_id)}")
                except Exception as e:
                    print(f"Failed to initialize {printer_id}: {e}")
        
        self.current_printer_index = 0
        self.printer_ids = list(self.printers.keys())
        self.cycle_interval = self.display_config.get('cycle_interval', 10)
        
        # Status cache
        self.status_cache = {}
        self.last_update = {}
        self.update_interval = 5
        
        # Sleep mode settings
        self.all_offline_since = None
        self.sleep_mode = False
        self.offline_timeout = 120  # 2 minutes in seconds
        
        # Temporary image path
        self.temp_image_path = "/tmp/printer_status.png"
        self.sleep_image_path = "/tmp/sleep_mode.png"
        
        # Colors
        self.BLACK = (0, 0, 0)
        self.WHITE = (255, 255, 255)
        self.RED = (255, 0, 0)
        self.GREEN = (0, 255, 0)
        self.BLUE = (0, 0, 255)
        self.YELLOW = (255, 255, 0)
        self.GRAY = (128, 128, 128)
        
        # Smaller fonts for better fit
        try:
            self.title_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
            self.normal_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 14)
            self.small_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 12)
        except:
            self.title_font = ImageFont.load_default()
            self.normal_font = ImageFont.load_default()
            self.small_font = ImageFont.load_default()
        
        print(f"FBI monitor initialized with {len(self.printers)} printers")
    
    def _load_config(self, config_path):
        try:
            with open(config_path, 'r') as f:
                return json.load(f)
        except Exception as e:
            print(f"Error loading config: {e}")
            sys.exit(1)
    
    def update_printer_status(self, printer_id):
        """Update status for a specific printer"""
        if printer_id not in self.printers:
            return
        
        printer = self.printers[printer_id]
        current_time = time.time()
        
        if (printer_id not in self.last_update or 
            current_time - self.last_update[printer_id] > self.update_interval):
            
            try:
                status = printer.get_status()
                self.status_cache[printer_id] = status
                self.last_update[printer_id] = current_time
            except Exception as e:
                self.status_cache[printer_id] = {'online': False, 'error': str(e)}
    
    def update_all_printers(self):
        """Update status for all printers"""
        threads = []
        for printer_id in self.printer_ids:
            thread = threading.Thread(target=self.update_printer_status, args=(printer_id,))
            thread.start()
            threads.append(thread)
        
        for thread in threads:
            thread.join()
    
    def create_printer_image(self, printer_id):
        """Create an image for printer status"""
        # Create new image
        img = Image.new('RGB', (self.width, self.height), self.BLACK)
        draw = ImageDraw.Draw(img)
        
        if printer_id not in self.printers:
            self._draw_text_centered(draw, "Printer Not Found", self.title_font, self.RED, self.height // 2)
            return img
        
        printer = self.printers[printer_id]
        status = self.status_cache.get(printer_id, {'online': False, 'error': 'No data'})
        
        y_offset = 15
        
        # Draw printer name
        self._draw_text_centered(draw, printer.name, self.title_font, self.WHITE, y_offset)
        y_offset += 35
        
        if not status.get('online', False):
            # Offline status
            self._draw_text_centered(draw, "PRINTER OFFLINE", self.normal_font, self.RED, y_offset + 40)
        else:
            # Online status
            state = status.get('state', 'Unknown')
            state_color = self.GREEN if state == 'printing' else self.YELLOW
            
            self._draw_text_centered(draw, f"Status: {state.upper()}", self.normal_font, state_color, y_offset)
            y_offset += 25
            
            # Temperature info
            temps = status.get('temperature', {})
            hotend_temp = temps.get('hotend', 0)
            bed_temp = temps.get('bed', 0)
            
            self._draw_text(draw, f"Hotend: {hotend_temp:.0f}C", self.normal_font, self.WHITE, 15, y_offset)
            self._draw_text(draw, f"Bed: {bed_temp:.0f}C", self.normal_font, self.WHITE, 15, y_offset + 18)
            y_offset += 45
            
            # Job info
            job = status.get('job', {})
            filename = job.get('filename', 'No file')
            progress = job.get('progress', 0)
            time_elapsed = job.get('time_elapsed', 0)
            time_remaining = job.get('time_remaining', 0)
            
            # Truncate filename to fit screen
            if len(filename) > 35:
                filename = filename[:32] + "..."
            
            self._draw_text(draw, f"File: {filename}", self.small_font, self.WHITE, 15, y_offset)
            y_offset += 20
            
            # Progress bar
            self._draw_progress_bar(draw, 15, y_offset, self.width - 30, 15, progress)
            y_offset += 20
            
            self._draw_text(draw, f"Progress: {progress:.0f}%", self.small_font, self.WHITE, 15, y_offset)
            y_offset += 20
            
            # Time info
            if time_elapsed > 0:
                elapsed_str = self._format_time(time_elapsed)
                self._draw_text(draw, f"Elapsed: {elapsed_str}", self.small_font, self.WHITE, 15, y_offset)
                y_offset += 18
            
            if time_remaining > 0:
                remaining_str = self._format_time(time_remaining)
                self._draw_text(draw, f"Remaining: {remaining_str}", self.small_font, self.WHITE, 15, y_offset)
        
        return img
    
    def _draw_text(self, draw, text, font, color, x, y):
        """Draw text on image"""
        draw.text((x, y), text, font=font, fill=color)
    
    def _draw_text_centered(self, draw, text, font, color, y):
        """Draw centered text"""
        bbox = draw.textbbox((0, 0), text, font=font)
        text_width = bbox[2] - bbox[0]
        x = (self.width - text_width) // 2
        self._draw_text(draw, text, font, color, x, y)
    
    def _draw_progress_bar(self, draw, x, y, width, height, progress):
        """Draw progress bar"""
        # Background
        draw.rectangle([x, y, x + width, y + height], fill=self.GRAY)
        
        # Progress fill
        fill_width = int(width * (progress / 100.0))
        if fill_width > 0:
            draw.rectangle([x, y, x + fill_width, y + height], fill=self.GREEN)
        
        # Border
        draw.rectangle([x, y, x + width, y + height], outline=self.WHITE, width=1)
    
    def _format_time(self, seconds):
        """Format time"""
        if seconds < 60:
            return f"{seconds}s"
        elif seconds < 3600:
            minutes = seconds // 60
            return f"{minutes}m"
        else:
            hours = seconds // 3600
            minutes = (seconds % 3600) // 60
            return f"{hours}h{minutes}m"
    
    def display_with_fbi(self, image_path):
        """Display image using fbi"""
        try:
            # Kill any existing fbi processes
            subprocess.run(['pkill', 'fbi'], capture_output=True)
            time.sleep(0.3)
            
            # Display new image
            cmd = ['sudo', 'fbi', '-T', '1', '-d', '/dev/fb0', '-noverbose', '-a', image_path]
            subprocess.run(cmd, check=True, capture_output=True)
            return True
        except Exception as e:
            print(f"FBI error: {e}")
            return False
    
    def get_online_printers(self):
        """Get list of currently online printer IDs"""
        online_printers = []
        for printer_id in self.printer_ids:
            status = self.status_cache.get(printer_id, {})
            if status.get('online', False):
                online_printers.append(printer_id)
        return online_printers
    
    def check_sleep_mode(self):
        """Check if we should enter/exit sleep mode"""
        online_printers = self.get_online_printers()
        current_time = time.time()
        
        if not online_printers:
            # All printers are offline
            if self.all_offline_since is None:
                self.all_offline_since = current_time
                print("All printers offline, starting timeout timer")
            elif not self.sleep_mode and (current_time - self.all_offline_since) > self.offline_timeout:
                self.sleep_mode = True
                self.show_sleep_screen()
                print("Entering sleep mode - all printers offline for 2+ minutes")
        else:
            # At least one printer is online
            if self.sleep_mode:
                self.sleep_mode = False
                print("Exiting sleep mode - printer came online")
            self.all_offline_since = None
    
    def show_sleep_screen(self):
        """Display sleep mode screen"""
        img = Image.new('RGB', (self.width, self.height), self.BLACK)
        draw = ImageDraw.Draw(img)
        
        # Draw sleep message
        self._draw_text_centered(draw, "SLEEP MODE", self.title_font, self.GRAY, self.height // 2 - 20)
        self._draw_text_centered(draw, "All Printers Offline", self.normal_font, self.GRAY, self.height // 2 + 20)
        
        img.save(self.sleep_image_path)
        self.display_with_fbi(self.sleep_image_path)
    
    def get_next_online_printer(self):
        """Get next online printer for cycling"""
        online_printers = self.get_online_printers()
        
        if not online_printers:
            return None
        
        # Find the next online printer
        for _ in range(len(online_printers)):
            if self.current_printer_index >= len(self.printer_ids):
                self.current_printer_index = 0
            
            printer_id = self.printer_ids[self.current_printer_index]
            self.current_printer_index += 1
            
            if printer_id in online_printers:
                return printer_id
        
        return None
    
    def run(self):
        """Main loop"""
        print("Starting FBI 3D Printer Monitor...")
        
        try:
            # Initial status update
            self.update_all_printers()
            
            last_cycle_time = time.time()
            last_status_update = time.time()
            current_printer = None
            
            while True:
                current_time = time.time()
                
                # Update printer status
                if current_time - last_status_update > self.update_interval:
                    self.update_all_printers()
                    last_status_update = current_time
                
                # Check sleep mode
                self.check_sleep_mode()
                
                # Only cycle if not in sleep mode
                if not self.sleep_mode:
                    # Cycle to next online printer
                    if current_time - last_cycle_time > self.cycle_interval:
                        current_printer = self.get_next_online_printer()
                        last_cycle_time = current_time
                        
                        if current_printer:
                            print(f"Displaying {self.printers[current_printer].name}")
                            
                            # Create and display image
                            img = self.create_printer_image(current_printer)
                            img.save(self.temp_image_path)
                            self.display_with_fbi(self.temp_image_path)
                        else:
                            # No online printers, show message
                            print("No printers online")
                            if not self.sleep_mode:  # Don't overwrite sleep screen
                                img = Image.new('RGB', (self.width, self.height), self.BLACK)
                                draw = ImageDraw.Draw(img)
                                self._draw_text_centered(draw, "All Printers Offline", self.title_font, self.RED, self.height // 2)
                                img.save(self.temp_image_path)
                                self.display_with_fbi(self.temp_image_path)
                
                # Small delay
                time.sleep(0.5)
                
        except KeyboardInterrupt:
            print("Shutting down...")
        except Exception as e:
            print(f"Error: {e}")
        finally:
            # Clean up
            subprocess.run(['pkill', 'fbi'], capture_output=True)
            print("Monitor stopped")

def main():
    """Main entry point"""
    monitor = FBIPrinterMonitor()
    monitor.run()

if __name__ == "__main__":
    main()
