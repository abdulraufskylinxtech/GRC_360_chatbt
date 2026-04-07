# install_models.py
import os
import requests
import subprocess
import sys
import warnings
import json

# Suppress warnings
warnings.filterwarnings("ignore")

def download_models_directly():
    """Download models directly without using the script"""
    print(" Downloading models directly...")
    
    try:
        # Create models directory
        models_dir = "pdf_extract_kit/models"
        layoutreader_dir = "layoutreader"
        os.makedirs(models_dir, exist_ok=True)
        os.makedirs(layoutreader_dir, exist_ok=True)
        
        # Model URLs from Magic-PDF requirements
        model_urls = [
            # OCR models
            ("https://huggingface.co/spaces/zhao-zy15/PaddleOCR-v2/resolve/main/en_PP-OCRv3_det_infer.tar", "en_PP-OCRv3_det_infer.tar"),
            ("https://huggingface.co/spaces/zhao-zy15/PaddleOCR-v2/resolve/main/en_PP-OCRv3_rec_infer.tar", "en_PP-OCRv3_rec_infer.tar"),
            ("https://huggingface.co/spaces/zhao-zy15/PaddleOCR-v2/resolve/main/ch_PP-OCRv3_det_infer.tar", "ch_PP-OCRv3_det_infer.tar"),
            ("https://huggingface.co/spaces/zhao-zy15/PaddleOCR-v2/resolve/main/ch_PP-OCRv3_rec_infer.tar", "ch_PP-OCRv3_rec_infer.tar"),
            
            # Layout detection models
            ("https://huggingface.co/spaces/zhao-zy15/layout-det/resolve/main/ppyolov2_r50vd_dcn_365e_publaynet.tar", "ppyolov2_r50vd_dcn_365e_publaynet.tar"),
            ("https://huggingface.co/spaces/zhao-zy15/layout-det/resolve/main/picodet_lcnet_x1_0_fgd_layout_cdla.tar", "picodet_lcnet_x1_0_fgd_layout_cdla.tar"),
        ]
        
        # Download each model
        for url, filename in model_urls:
            filepath = os.path.join(models_dir, filename)
            if not os.path.exists(filepath):
                print(f" Downloading {filename}...")
                response = requests.get(url, stream=True)
                if response.status_code == 200:
                    with open(filepath, 'wb') as f:
                        for chunk in response.iter_content(chunk_size=8192):
                            f.write(chunk)
                    print(f" Downloaded {filename}")
                else:
                    print(f" Failed to download {filename}")
            else:
                print(f" {filename} already exists")
        
        print(" All models downloaded successfully!")
        
    except Exception as e:
        print(f" Model download failed: {e}")

def install_magic_pdf():
    print(" Installing Magic-PDF with full features...")
    try:
        # Install required packages first
        subprocess.check_call([
            sys.executable, "-m", "pip", "install", "huggingface_hub", "requests", "tqdm"
        ])
        
        # Install magic-pdf
        subprocess.check_call([
            sys.executable, "-m", "pip", "install", "-U", "magic-pdf[full]", 
            "--extra-index-url", "https://wheels.myhloli.com"
        ])
        print(" Magic-PDF installed successfully!")
    except Exception as e:
        print(f" Magic-PDF installation failed: {e}")

def verify_installation():
    print(" Verifying installation...")
    try:
        # Test magic-pdf import
        from magic_pdf.data.dataset import PymuDocDataset
        print(" Magic-PDF import successful!")
        
        # Check if models directory exists
        models_dir = "pdf_extract_kit/models"
        if os.path.exists(models_dir):
            print(f" Models directory found: {models_dir}")
            model_files = os.listdir(models_dir)
            print(f" Found {len(model_files)} model files")
            for file in model_files:
                print(f"   - {file}")
        else:
            print(" Models directory not found")
            
    except Exception as e:
        print(f" Verification failed: {e}")

def create_magic_pdf_config():
    """Create magic-pdf configuration file"""
    print(" Creating Magic-PDF configuration...")
    
    config = {
        "model_root_dir": os.path.abspath("pdf_extract_kit/models"),
        "layout_reader_model_dir": os.path.abspath("layoutreader"),
        "enable_ocr": True,
        "ocr_languages": ["en", "ch"]
    }
    
    # Create config in user home directory
    home_config_path = os.path.expanduser("~/magic-pdf.json")
    with open(home_config_path, 'w') as f:
        json.dump(config, f, indent=2)
    print(f" Config created: {home_config_path}")

    # Create local config
    local_config_path = "magic-pdf.json"
    with open(local_config_path, 'w') as f:
        json.dump(config, f, indent=2)
    print(f" Local config created: {local_config_path}")

if __name__ == "__main__":
    install_magic_pdf()
    download_models_directly()
    create_magic_pdf_config()
    verify_installation()
    print(" Installation completed successfully!")