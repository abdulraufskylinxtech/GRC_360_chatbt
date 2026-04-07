import json
import os
import requests
from huggingface_hub import snapshot_download

def download_json(url):
    """Download JSON file from URL"""
    response = requests.get(url)
    response.raise_for_status()
    return response.json()

def download_and_modify_json(url, local_filename, modifications):
    """Download JSON template, apply modifications, and save"""
    if os.path.exists(local_filename):
        with open(local_filename, "r", encoding="utf-8") as f:
            try:
                data = json.load(f)
            except json.JSONDecodeError:
                data = download_json(url)
    else:
        data = download_json(url)

    # Apply modifications
    for key, value in modifications.items():
        data[key] = value

    # Save updated config
    with open(local_filename, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

if __name__ == "__main__":
    # -----------------------------
    # 1. Download PDF-Extract-Kit
    # -----------------------------
    mineru_patterns = [
        "models/Layout/YOLO/*",
        "models/MFD/YOLO/*",
        "models/MFR/unimernet_hf_small_2503/*",
        "models/OCR/paddleocr_torch/*",
    ]
    mineru_dir = snapshot_download(
        "opendatalab/PDF-Extract-Kit-1.0",
        allow_patterns=mineru_patterns,
        local_dir="pdf_extract_kit",
        local_dir_use_symlinks=False,
        resume_download=True,
    )

    # -----------------------------
    # 2. Download LayoutReader
    # -----------------------------
    layoutreader_patterns = ["*.json", "*.safetensors"]
    layoutreader_dir = snapshot_download(
        "hantian/layoutreader",
        allow_patterns=layoutreader_patterns,
        local_dir="layoutreader",
        local_dir_use_symlinks=False,
        resume_download=True,
    )

    # Models directory (standardized path)
    models_dir = os.path.join(mineru_dir, "models")

    print(f"✅ Models downloaded to: {models_dir}")
    print(f"✅ LayoutReader downloaded to: {layoutreader_dir}")

    # -----------------------------
    # 3. Update magic-pdf.json
    # -----------------------------
    json_url = "https://raw.githubusercontent.com/opendatalab/MinerU/master/mineru.template.json"
    config_file = os.path.join(os.path.expanduser("~"), "magic-pdf.json")

    modifications = {
        "models-dir": models_dir,
        "layoutreader-model-dir": layoutreader_dir,
    }

    download_and_modify_json(json_url, config_file, modifications)

    print(f"🎉 magic-pdf.json configured successfully → {config_file}")
