import requests
import json
import time
from typing import Dict, Any, Optional
from abc import ABC, abstractmethod

class PrinterClient(ABC):
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.name = config.get('name', 'Unknown Printer')
        self.enabled = config.get('enabled', True)
        
    @abstractmethod
    def get_status(self) -> Dict[str, Any]:
        pass
    
    @abstractmethod
    def is_online(self) -> bool:
        pass

class PrusaClient(PrinterClient):
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.ip = config.get('ip')
        self.api_key = config.get('api_key')
        self.base_url = f"http://{self.ip}/api"
        
    def get_status(self) -> Dict[str, Any]:
        try:
            headers = {'X-Api-Key': self.api_key}
            
            # Get printer info
            printer_response = requests.get(f"{self.base_url}/printer", headers=headers, timeout=5)
            job_response = requests.get(f"{self.base_url}/job", headers=headers, timeout=5)
            
            if printer_response.status_code == 200 and job_response.status_code == 200:
                printer_data = printer_response.json()
                job_data = job_response.json()
                
                return {
                    'online': True,
                    'state': printer_data.get('state', {}).get('text', 'Unknown'),
                    'temperature': {
                        'hotend': printer_data.get('temperature', {}).get('tool0', {}).get('actual', 0),
                        'bed': printer_data.get('temperature', {}).get('bed', {}).get('actual', 0)
                    },
                    'job': {
                        'filename': job_data.get('job', {}).get('file', {}).get('name', 'No file'),
                        'progress': job_data.get('progress', {}).get('completion', 0),
                        'time_remaining': job_data.get('progress', {}).get('printTimeLeft', 0),
                        'time_elapsed': job_data.get('progress', {}).get('printTime', 0)
                    },
                    'thumbnail': self._get_thumbnail_url(job_data)
                }
        except Exception:
            pass
            
        return {'online': False, 'error': 'Connection failed'}
    
    def _get_thumbnail_url(self, job_data: Dict) -> Optional[str]:
        try:
            thumbnail = job_data.get('job', {}).get('file', {}).get('thumbnails', [])
            if thumbnail:
                # Get the largest thumbnail
                largest = max(thumbnail, key=lambda x: x.get('size', 0))
                return f"http://{self.ip}{largest.get('url', '')}"
        except:
            pass
        return None
    
    def is_online(self) -> bool:
        try:
            response = requests.get(f"{self.base_url}/printer", 
                                  headers={'X-Api-Key': self.api_key}, 
                                  timeout=3)
            return response.status_code == 200
        except:
            return False

class KlipperClient(PrinterClient):
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.ip = config.get('ip')
        self.port = config.get('port', 7125)
        self.api_key = config.get('moonraker_api_key')
        self.base_url = f"http://{self.ip}:{self.port}"
        
    def get_status(self) -> Dict[str, Any]:
        try:
            headers = {}
            if self.api_key:
                headers['Authorization'] = f'Bearer {self.api_key}'
            
            # Get printer info
            printer_response = requests.get(f"{self.base_url}/printer/objects/query?extruder&heater_bed&print_stats", 
                                           headers=headers, timeout=5)
            job_response = requests.get(f"{self.base_url}/server/files/list?root=gcodes", 
                                       headers=headers, timeout=5)
            
            if printer_response.status_code == 200 and job_response.status_code == 200:
                printer_data = printer_response.json()
                job_data = job_response.json()
                
                result = printer_data.get('result', {})
                status = result.get('status', {})
                
                # Get current print info
                print_stats = status.get('print_stats', {})
                current_file = print_stats.get('filename', '')
                
                # Find current file in job list to get thumbnail
                thumbnail_url = None
                if current_file and job_data.get('result'):
                    for file_info in job_data['result']:
                        if file_info.get('filename') == current_file:
                            thumb = file_info.get('thumbnails', [])
                            if thumb:
                                largest = max(thumb, key=lambda x: x.get('size', 0))
                                thumbnail_url = f"{self.base_url}/server/files/gcodes/{current_file}?thumbnail={largest.get('path', '')}"
                            break
                
                return {
                    'online': True,
                    'state': print_stats.get('state', 'Unknown'),
                    'temperature': {
                        'hotend': status.get('extruder', {}).get('temperature', 0),
                        'bed': status.get('heater_bed', {}).get('temperature', 0)
                    },
                    'job': {
                        'filename': current_file or 'No file',
                        'progress': self._calculate_progress(print_stats),
                        'time_remaining': print_stats.get('print_duration', 0), # Klipper doesn't provide estimated time remaining
                        'time_elapsed': print_stats.get('print_duration', 0)
                    },
                    'thumbnail': thumbnail_url
                }
        except Exception:
            pass
            
        return {'online': False, 'error': 'Connection failed'}
    
    def _calculate_progress(self, print_stats: Dict) -> float:
        # Klipper doesn't provide progress directly, estimate based on time
        total_time = print_stats.get('estimated_time', 0)
        elapsed_time = print_stats.get('print_duration', 0)
        
        if total_time > 0:
            return min((elapsed_time / total_time) * 100, 100)
        return 0
    
    def is_online(self) -> bool:
        try:
            headers = {}
            if self.api_key:
                headers['Authorization'] = f'Bearer {self.api_key}'
            
            response = requests.get(f"{self.base_url}/printer/info", headers=headers, timeout=3)
            return response.status_code == 200
        except:
            return False

class BambuClient(PrinterClient):
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.ip = config.get('ip')
        self.access_code = config.get('access_code')
        self.serial = config.get('serial')
        self.base_url = f"http://{self.ip}"
        
    def get_status(self) -> Dict[str, Any]:
        try:
            headers = {
                'Authorization': f'Bearer {self.access_code}',
                'Content-Type': 'application/json'
            }
            
            # Get printer status
            response = requests.get(f"{self.base_url}/api/v1/printer", headers=headers, timeout=5)
            
            if response.status_code == 200:
                data = response.json()
                
                return {
                    'online': True,
                    'state': data.get('state', 'Unknown'),
                    'temperature': {
                        'hotend': data.get('temperature', {}).get('nozzle', {}).get('target', 0),
                        'bed': data.get('temperature', {}).get('bed', {}).get('target', 0)
                    },
                    'job': {
                        'filename': data.get('subtask_name', 'No file'),
                        'progress': data.get('mc_percent', 0),
                        'time_remaining': data.get('mc_remaining_time', 0),
                        'time_elapsed': data.get('mc_print_time', 0)
                    },
                    'thumbnail': self._get_thumbnail_url(data)
                }
        except Exception:
            pass
            
        return {'online': False, 'error': 'Connection failed'}
    
    def _get_thumbnail_url(self, data: Dict) -> Optional[str]:
        try:
            # Bambu Lab thumbnail URL structure
            if self.serial and data.get('subtask_name'):
                return f"{self.base_url}/api/v1/printer/thumbnail?filename={data.get('subtask_name')}"
        except:
            pass
        return None
    
    def is_online(self) -> bool:
        try:
            headers = {'Authorization': f'Bearer {self.access_code}'}
            response = requests.get(f"{self.base_url}/api/v1/printer", headers=headers, timeout=3)
            return response.status_code == 200
        except:
            return False

def create_printer_client(config: Dict[str, Any]) -> PrinterClient:
    printer_type = config.get('type', '').lower()
    
    if printer_type == 'prusa':
        return PrusaClient(config)
    elif printer_type == 'klipper':
        return KlipperClient(config)
    elif printer_type == 'bambu':
        return BambuClient(config)
    else:
        raise ValueError(f"Unknown printer type: {printer_type}")
