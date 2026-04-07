"""
GRC360 AI Assistant - API Test Script
Run: python test_api.py

Tests the full workflow: register → upload PDF → wait for processing → chat → verify answers.
Supports both local file upload and URL upload modes.
"""
import requests
import json
import time
import os
import sys

BASE_URL = "http://localhost:8000"

# ═══════════════════════════════════════════════════════════
#  CONFIGURATION - Choose your upload method
# ═══════════════════════════════════════════════════════════

# Option A: Upload a LOCAL PDF file (uncomment and set LOCAL_PDF_PATH)
# LOCAL_PDF_PATH = os.path.join(os.path.dirname(__file__), "About Guidelines for Compliance - GOV.UK.pdf")

# Option B: Upload from a URL (currently active - EU GDPR Regulation, 88 pages)
LOCAL_PDF_PATH = None  # Set to None to use URL mode
URL_PDF = "https://eur-lex.europa.eu/legal-content/EN/TXT/PDF/?uri=CELEX:32016R0679"

# Processing settings
MAX_WAIT_SECONDS = 180   # Max time to wait for document processing (large PDFs need more)
POLL_INTERVAL = 5        # Seconds between status checks

# ═══════════════════════════════════════════════════════════

passed = 0
failed = 0

def print_response(label, resp, show_full=True):
    global passed, failed
    status_icon = "✅" if resp.status_code == 200 else "❌"
    if resp.status_code == 200:
        passed += 1
    else:
        failed += 1
    print(f"\n{'='*60}")
    print(f"  {status_icon} {label}")
    print(f"{'='*60}")
    print(f"  Status: {resp.status_code}")
    try:
        data = resp.json()
        text = json.dumps(data, indent=2)
        if show_full or len(text) < 1000:
            print(f"  Response:\n{text}")
        else:
            print(f"  Response (truncated):\n{text[:1000]}...")
    except Exception:
        print(f"  Response: {resp.text[:500]}")
    return resp


def poll_file_status(session_id, user_id, file_id):
    """Poll the file status until it's 'completed' or 'failed', or timeout."""
    print(f"\n  ⏳ Polling file status (max {MAX_WAIT_SECONDS}s, every {POLL_INTERVAL}s)...")
    elapsed = 0
    while elapsed < MAX_WAIT_SECONDS:
        time.sleep(POLL_INTERVAL)
        elapsed += POLL_INTERVAL
        try:
            r = requests.get(
                f"{BASE_URL}/sessions/{session_id}/files",
                params={"user_id": user_id},
                timeout=10
            )
        except Exception as e:
            print(f"    [{elapsed}s] ⚠ Request error: {e}")
            continue
        if r.status_code != 200:
            print(f"    [{elapsed}s] ⚠ Failed to check status (HTTP {r.status_code})")
            continue
        files = r.json()
        target = next((f for f in files if f.get("file_id") == file_id), None)
        if not target:
            print(f"    [{elapsed}s] ⚠ File {file_id} not found in session")
            continue
        status = target.get("status", "unknown").strip().lower()
        print(f"    [{elapsed}s] Status: {status}")
        if status == "completed":
            print(f"  ✅ Document processed in {elapsed}s — stopping poll.")
            return True
        elif status == "failed":
            print(f"  ❌ Document processing failed after {elapsed}s — stopping poll.")
            return False
    print(f"  ⚠ Timeout after {MAX_WAIT_SECONDS}s - file may still be processing")
    return False


def main():
    global passed, failed
    print("\n🚀 GRC360 AI Assistant - API Test Suite")
    print(f"   Server: {BASE_URL}\n")

    # ── 1. Health Check ──
    try:
        r = print_response("1. Health Check", requests.get(f"{BASE_URL}/health"))
    except requests.ConnectionError:
        print("❌ Cannot connect to server! Start with: uvicorn main:app --reload")
        return
    if r.status_code != 200:
        print("❌ Server not healthy!")
        return

    # ── 2. Register User ──
    r = print_response("2. Register User", requests.post(
        f"{BASE_URL}/users/register",
        json={"user_id": "testuser1", "email": "test@example.com"}
    ))
    data = r.json()
    session_id = data.get("session_id")
    user_id = data.get("user_id", "testuser1")
    print(f"\n  ➡ session_id: {session_id}")

    if not session_id:
        print("❌ Failed to get session_id")
        return

    # ── 3. Get User Sessions ──
    print_response("3. Get User Sessions", requests.get(
        f"{BASE_URL}/users/{user_id}/sessions"
    ), show_full=False)

    # ── 4. Upload a PDF ──
    if LOCAL_PDF_PATH and os.path.exists(LOCAL_PDF_PATH):
        fname = os.path.basename(LOCAL_PDF_PATH)
        print(f"\n  📁 Uploading LOCAL file: {fname}")
        with open(LOCAL_PDF_PATH, "rb") as f:
            r = print_response("4. Upload Local Document", requests.post(
                f"{BASE_URL}/upload/file",
                data={
                    "user_id": user_id,
                    "session_id": session_id,
                    "use_ocr": "false"
                },
                files={"file": (fname, f, "application/pdf")}
            ))
    else:
        print(f"\n  🌐 Uploading from URL: {URL_PDF}")
        r = print_response("4. Upload Document (URL)", requests.post(
            f"{BASE_URL}/upload",
            json={
                "user_id": user_id,
                "session_id": session_id,
                "file_url": URL_PDF,
                "use_ocr": False
            }
        ))

    file_ready = False
    if r.status_code == 200:
        file_id = r.json().get("file_id")
        print(f"\n  ➡ file_id: {file_id}")

        # ── 5. Poll until processing completes ──
        file_ready = poll_file_status(session_id, user_id, file_id)

        # Show final file status
        print_response("5. Get Session Files", requests.get(
            f"{BASE_URL}/sessions/{session_id}/files",
            params={"user_id": user_id}
        ))
    else:
        print("  ⚠ Upload failed - skipping file-dependent tests")
        file_id = None

    # ── 6. Chat - Greeting ──
    print_response("6. Chat - Greeting", requests.post(
        f"{BASE_URL}/chat/smart",
        json={
            "user_id": user_id,
            "session_id": session_id,
            "question": "Hello"
        }
    ))

    # ── 7. Chat - Ask about document ──
    r = print_response("7. Chat - Ask about GDPR", requests.post(
        f"{BASE_URL}/chat/smart",
        json={
            "user_id": user_id,
            "session_id": session_id,
            "question": "What are the key data protection principles outlined in this regulation?"
        }
    ))

    # Verify the answer actually references the uploaded document
    if r.status_code == 200 and file_ready:
        answer_data = r.json()
        sources = json.dumps(answer_data.get("sources", []))
        answers_text = json.dumps(answer_data.get("answer", []))
        if "data protection" in answers_text.lower():
            print("\n  ✅ VERIFICATION: Answer contains GDPR data protection content!")
        else:
            print("\n  ⚠ VERIFICATION: Answer may not reference GDPR content")

    # ── 8. Chat - Follow-up question ──
    print_response("8. Chat - Follow-up Question", requests.post(
        f"{BASE_URL}/chat/smart",
        json={
            "user_id": user_id,
            "session_id": session_id,
            "question": "What rights do data subjects have under this regulation?"
        }
    ))

    # ── 9. Get Chat History ──
    print_response("9. Get Chat History", requests.get(
        f"{BASE_URL}/sessions/{session_id}/chats",
        params={"user_id": user_id}
    ), show_full=False)

    # ── 10. System Stats ──
    print_response("10. System Stats", requests.get(f"{BASE_URL}/stats"))

    # ── Summary ──
    total = passed + failed
    print(f"\n{'='*60}")
    print(f"  📊 TEST SUMMARY: {passed}/{total} passed, {failed} failed")
    if file_ready:
        print(f"  📄 Document: Processed successfully")
    else:
        print(f"  📄 Document: Processing incomplete (may need more time)")
    print(f"{'='*60}\n")

    sys.exit(0 if failed == 0 else 1)

if __name__ == "__main__":
    main()
