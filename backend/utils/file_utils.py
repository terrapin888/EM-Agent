import os
import mimetypes
from pathlib import Path

class FileUtils:
    # Supported file extensions
    IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.webp', '.gif'}
    DOCUMENT_EXTENSIONS = {'.pdf', '.docx', '.doc', '.pptx', '.ppt', '.xlsx', '.xls'}
    TEXT_EXTENSIONS = {'.txt', '.md', '.csv'}
    
    @staticmethod
    def get_file_type(filename):
        """Determine file type from extension"""
        if not filename:
            return 'unknown'
        
        ext = Path(filename).suffix.lower()
        
        if ext in FileUtils.IMAGE_EXTENSIONS:
            return 'image'
        elif ext in FileUtils.DOCUMENT_EXTENSIONS:
            return 'document'
        elif ext in FileUtils.TEXT_EXTENSIONS:
            return 'text'
        else:
            return 'other'
    
    @staticmethod
    def get_mime_type(filename):
        """Guess MIME type from filename"""
        if not filename:
            return 'application/octet-stream'
        
        mime_type, _ = mimetypes.guess_type(filename)
        return mime_type or 'application/octet-stream'
    
    @staticmethod
    def format_file_size(size_bytes):
        """Convert file size to a human-readable form"""
        if size_bytes == 0:
            return "0B"
        
        size_names = ["B", "KB", "MB", "GB", "TB"]
        i = 0
        while size_bytes >= 1024 and i < len(size_names) - 1:
            size_bytes /= 1024.0
            i += 1
        
        if i == 0:
            return f"{int(size_bytes)}{size_names[i]}"
        else:
            return f"{size_bytes:.1f}{size_names[i]}"
    
    @staticmethod
    def is_safe_filename(filename):
        """Check whether filename is safe"""
        if not filename:
            return False
        
        # Check for dangerous characters
        dangerous_chars = ['/', '\\', '..', '<', '>', ':', '"', '|', '?', '*']
        for char in dangerous_chars:
            if char in filename:
                return False
        
        # Check length
        if len(filename) > 255:
            return False
        
        return True
    
    @staticmethod
    def sanitize_filename(filename):
        """Convert filename to a safe form"""
        if not filename:
            return "unnamed_file"
        
        # Remove dangerous characters
        safe_filename = re.sub(r'[<>:"/\\|?*]', '_', filename)
        
        # Remove consecutive underscores
        safe_filename = re.sub(r'_+', '_', safe_filename)
        
        # Length limit
        if len(safe_filename) > 200:
            name, ext = os.path.splitext(safe_filename)
            safe_filename = name[:200 - len(ext)] + ext
        
        return safe_filename
    
    @staticmethod
    def ensure_directory(directory_path):
        """Check directory exists and create it"""
        try:
            Path(directory_path).mkdir(parents=True, exist_ok=True)
            return True
        except Exception as e:
            print(f"[❗Failed to create directory] {directory_path}: {str(e)}")
            return False