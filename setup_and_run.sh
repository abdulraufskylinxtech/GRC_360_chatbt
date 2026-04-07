#!/bin/bash
set -e

# ── Configuration ──
VENV_DIR="grc360_env"
HOST="0.0.0.0"
PORT=8000
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

cd "$SCRIPT_DIR"

echo "=========================================="
echo "  GRC360 AI Assistant - Setup & Run"
echo "=========================================="

# ── Parse arguments ──
SKIP_SETUP=false
for arg in "$@"; do
  case $arg in
    --skip-setup) SKIP_SETUP=true ;;
    --port=*)     PORT="${arg#*=}" ;;
    --host=*)     HOST="${arg#*=}" ;;
    -h|--help)
      echo "Usage: $0 [OPTIONS]"
      echo ""
      echo "Options:"
      echo "  --skip-setup   Skip dependency installation (just start the server)"
      echo "  --host=HOST    Bind to host (default: 0.0.0.0)"
      echo "  --port=PORT    Bind to port (default: 8000)"
      echo "  -h, --help     Show this help message"
      exit 0
      ;;
  esac
done

# ── Virtual environment ──
if [ ! -d "$VENV_DIR" ]; then
  echo "[1/6] Creating virtual environment..."
  python3 -m venv "$VENV_DIR"
else
  echo "[1/6] Virtual environment already exists, reusing."
fi
source "$VENV_DIR/bin/activate"

if [ "$SKIP_SETUP" = false ]; then

  # ── Install Python dependencies ──
  echo "[2/6] Installing Python dependencies..."
  pip install --quiet --upgrade pip
  pip install --quiet -r requirements.txt

  # ── Install additional packages ──
  echo "[3/6] Installing additional packages..."
  pip install --quiet "huggingface_hub[hf_xet]" hf_xet PyPDF2

  # ── Install Magic-PDF models ──
  echo "[4/6] Installing Magic-PDF models..."
  python install_models.py

  # ── Fix Magic-PDF configuration ──
  echo "[5/6] Fixing Magic-PDF configuration..."
  python fix_magic_pdf.py

  # ── Create database tables ──
  echo "[6/6] Creating database tables..."
  python create_database.py

else
  echo "[*] Skipping setup (--skip-setup flag set)"
fi

# ── Create necessary directories ──
mkdir -p uploads document_cache user_files temp frontend

# ── Verify frontend files ──
if [ ! -f "frontend/index.html" ]; then
  echo ""
  echo "[WARNING] frontend/index.html not found!"
  echo "          The API will still run, but the frontend UI won't be available."
  echo ""
fi

echo ""
echo "=========================================="
echo "  Setup complete — starting server"
echo "=========================================="
echo ""
echo "  API Docs:  http://127.0.0.1:${PORT}/docs"
echo "  Frontend:  http://127.0.0.1:${PORT}/app/index.html"
echo "  Health:    http://127.0.0.1:${PORT}/health"
echo ""
echo "  Press Ctrl+C to stop the server."
echo "=========================================="
echo ""

python -m uvicorn main:app --reload --host "$HOST" --port "$PORT"