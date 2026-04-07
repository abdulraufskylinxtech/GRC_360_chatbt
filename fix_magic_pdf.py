# fix_magic_pdf.py
import os
import json
import shutil

def fix_magic_pdf_config():
    """Fix magic-pdf configuration"""
    
    # Create magic-pdf.json in correct location
    config_path = os.path.expanduser("~/magic-pdf.json")
    
    config = {
        "model_root_dir": os.path.abspath("pdf_extract_kit/models"),
        "layout_reader_model_dir": os.path.abspath("layoutreader"),
        "enable_ocr": True,
        "ocr_languages": ["en", "ch", "th"]
    }
    
    with open(config_path, 'w') as f:
        json.dump(config, f, indent=2)
    
    print(f" Magic-PDF config created: {config_path}")
    
    # Also create local config
    local_config_path = "magic-pdf.json"
    with open(local_config_path, 'w') as f:
        json.dump(config, f, indent=2)
    
    print(f" Local Magic-PDF config created: {local_config_path}")
    
    # Verify model directories
    model_dirs = [
        "pdf_extract_kit/models",
        "layoutreader"
    ]
    
    for dir_path in model_dirs:
        if os.path.exists(dir_path):
            print(f" Model directory exists: {dir_path}")
            files = os.listdir(dir_path)
            print(f"   Found {len(files)} files")
        else:
            print(f" Model directory missing: {dir_path}")

def create_required_directories():
    """Create all required directories"""
    directories = [
        "uploads",
        "document_cache", 
        "user_files",
        "temp"
    ]
    
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
        print(f" Created directory: {directory}")

if __name__ == "__main__":
    print(" Fixing Magic-PDF configuration...")
    create_required_directories()
    fix_magic_pdf_config()
    print(" Configuration fix completed!")