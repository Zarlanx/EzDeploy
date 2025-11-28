"""Zip file handler."""

import base64
import zipfile
import io
from pathlib import Path
from typing import Optional

from autodeploy.exceptions import InputError


class ZipHandler:
    """Handle zip file extraction."""
    
    def extract(self, zip_data: str, destination: Path) -> Path:
        """
        Extract a base64-encoded zip file.
        
        Args:
            zip_data: Base64-encoded zip file content
            destination: Directory to extract into
            
        Returns:
            Path to the extracted directory
        """
        # Ensure destination exists
        destination.mkdir(parents=True, exist_ok=True)
        
        try:
            # Decode base64
            zip_bytes = base64.b64decode(zip_data)
            
            # Extract zip
            with zipfile.ZipFile(io.BytesIO(zip_bytes), 'r') as zip_ref:
                zip_ref.extractall(str(destination))
            
            # If the zip contains a single directory, return that
            contents = list(destination.iterdir())
            if len(contents) == 1 and contents[0].is_dir():
                return contents[0]
            
            return destination
            
        except base64.binascii.Error as e:
            raise InputError(
                "Invalid base64 encoding in zip data",
                details={"error": str(e)}
            )
        except zipfile.BadZipFile as e:
            raise InputError(
                "Invalid zip file",
                details={"error": str(e)}
            )
        except Exception as e:
            raise InputError(
                f"Failed to extract zip file: {e}",
                details={"error": str(e)}
            )
    
    def extract_from_file(self, zip_path: Path, destination: Path) -> Path:
        """
        Extract a zip file from disk.
        
        Args:
            zip_path: Path to the zip file
            destination: Directory to extract into
            
        Returns:
            Path to the extracted directory
        """
        if not zip_path.exists():
            raise InputError(f"Zip file not found: {zip_path}")
        
        # Ensure destination exists
        destination.mkdir(parents=True, exist_ok=True)
        
        try:
            with zipfile.ZipFile(str(zip_path), 'r') as zip_ref:
                zip_ref.extractall(str(destination))
            
            # If the zip contains a single directory, return that
            contents = list(destination.iterdir())
            if len(contents) == 1 and contents[0].is_dir():
                return contents[0]
            
            return destination
            
        except zipfile.BadZipFile as e:
            raise InputError(
                f"Invalid zip file: {zip_path}",
                details={"error": str(e)}
            )

