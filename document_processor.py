import os, threading, logging, fitz, re
from database import SessionLocal
import crud
from knowledge_manager import knowledge_manager
import models
from docx import Document as DocxDocument # python-docx
from pptx import Presentation             # python-pptx

logger = logging.getLogger(__name__)

# ── EasyOCR singleton (lazy-loaded to avoid startup cost) ──
_ocr_readers = {}  # Cache readers by language combo

def get_ocr_reader(languages=None):
    """Get or create an EasyOCR reader for the given languages."""
    if languages is None:
        languages = ["en"]
    key = tuple(sorted(languages))
    if key not in _ocr_readers:
        try:
            import easyocr
            logger.info(f"Initializing EasyOCR reader for languages: {languages}")
            _ocr_readers[key] = easyocr.Reader(languages, gpu=False)
            logger.info(f"EasyOCR reader ready for: {languages}")
        except Exception as e:
            logger.error(f"Failed to initialize EasyOCR: {e}")
            return None
    return _ocr_readers[key]

def _parse_ocr_languages(ocr_lang: str):
    """Convert ocr_lang string to EasyOCR language list.
    Supports: 'en', 'ar', 'eng', 'ara', 'en+ar', 'eng+ara', etc.
    """
    lang_map = {
        "eng": "en", "ara": "ar", "english": "en", "arabic": "ar",
        "en": "en", "ar": "ar", "fr": "fr", "fra": "fr",
        "de": "de", "deu": "de", "es": "es", "spa": "es",
        "ur": "ur", "urd": "ur", "fa": "fa", "fas": "fa",
    }
    raw = [l.strip().lower() for l in ocr_lang.replace(",", "+").split("+")]
    languages = []
    for r in raw:
        mapped = lang_map.get(r, r)
        if mapped not in languages:
            languages.append(mapped)
    return languages if languages else ["en"]

def extract_pdf_ocr_blocks(file_path: str, ocr_languages=None):
    """Extract text from a scanned/image PDF using EasyOCR.
    Renders each page as an image, runs OCR, groups results by page.
    """
    if ocr_languages is None:
        ocr_languages = ["en"]
    reader = get_ocr_reader(ocr_languages)
    if reader is None:
        logger.warning("OCR reader unavailable, falling back to text extraction")
        return None  # Caller should fall back

    blocks = []
    try:
        doc = fitz.open(file_path)
        total = doc.page_count
        logger.info(f"OCR: Processing {total} pages with languages {ocr_languages}")

        for page_num, page in enumerate(doc, start=1):
            # Render page to image (300 DPI for good OCR quality)
            mat = fitz.Matrix(300 / 72, 300 / 72)
            pix = page.get_pixmap(matrix=mat)
            img_bytes = pix.tobytes("png")

            # Run EasyOCR on raw bytes
            import io
            from PIL import Image
            import numpy as np
            img = Image.open(io.BytesIO(img_bytes))
            img_array = np.array(img)

            results = reader.readtext(img_array, detail=1, paragraph=True)
            # results: list of (bbox, text, confidence)

            page_texts = []
            for item in results:
                if len(item) >= 2:
                    text = item[1].strip()
                    if text:
                        page_texts.append(text)

            if page_texts:
                # Group all text on the page into one block per page
                full_page_text = "\n".join(page_texts)
                heading = page_texts[0] if len(page_texts[0]) < 100 else f"Page {page_num}"
                blocks.append({
                    "text": full_page_text,
                    "page": page_num,
                    "heading": heading,
                    "is_heading": False
                })

            if page_num % 10 == 0 or page_num == total:
                logger.info(f"OCR progress: {page_num}/{total} pages")

        doc.close()
        logger.info(f"OCR complete: extracted {len(blocks)} page blocks from {total} pages")
    except Exception as e:
        logger.error(f"OCR extraction error: {e}")
        return None

    return blocks if blocks else None

def is_scanned_pdf(file_path: str, sample_pages=3):
    """Quick heuristic: check if the first few pages have very little text.
    If so, it's likely a scanned/image-based PDF.
    """
    try:
        doc = fitz.open(file_path)
        pages_to_check = min(sample_pages, doc.page_count)
        total_chars = 0
        for i in range(pages_to_check):
            total_chars += len(doc[i].get_text().strip())
        doc.close()
        avg_chars = total_chars / max(pages_to_check, 1)
        # If average chars per page < 50, likely scanned
        return avg_chars < 50
    except:
        return False

def extract_docx_blocks(file_path):
    """Extracts Word paragraphs and identifies Headings based on styles."""
    blocks = []
    try:
        doc = DocxDocument(file_path)
        last_heading = "General"
        # Word doesn't have fixed pages like PDF; we use a simple counter 
        # or treat the whole doc as page 1, but prioritize Headings.
        for para in doc.paragraphs:
            text = para.text.strip()
            if not text: continue
            
            # Check if paragraph is a Heading (Style usually starts with 'Heading')
            is_heading = para.style.name.startswith('Heading')
            if is_heading:
                last_heading = text
                
            blocks.append({
                "text": text,
                "page": 1, # Word pagination is dynamic; we stick to 1 or section index
                "heading": last_heading,
                "is_heading": is_heading
            })
    except Exception as e:
        logger.error(f"Docx Extraction error: {e}")
    return blocks

def extract_pptx_blocks(file_path):
    """Extracts PowerPoint text; each slide is treated as a Page."""
    blocks = []
    try:
        prs = Presentation(file_path)
        for i, slide in enumerate(prs.slides, start=1):
            last_heading = f"Slide {i}"
            slide_text = []
            
            # Try to find the title of the slide
            if slide.shapes.title:
                last_heading = slide.shapes.title.text.strip()

            for shape in slide.shapes:
                if hasattr(shape, "text"):
                    slide_text.append(shape.text.strip())
            
            content = " ".join(slide_text).strip()
            if content:
                blocks.append({
                    "text": content,
                    "page": i, # Slide Number
                    "heading": last_heading,
                    "is_heading": False
                })
    except Exception as e:
        logger.error(f"PPTX Extraction error: {e}")
    return blocks

def extract_structural_blocks(file_path: str):
    """Extracts text blocks with Heading and Page metadata using PyMuPDF"""
    blocks_out = []
    try:
        doc = fitz.open(file_path)
        last_heading = "Introduction"
        
        for page_num, page in enumerate(doc, start=1):
            # Get text blocks with formatting info
            dict_page = page.get_text("dict")
            for block in dict_page["blocks"]:
                if "lines" not in block: continue
                
                block_text = ""
                is_heading = False
                
                for line in block["lines"]:
                    for span in line["spans"]:
                        text = span["text"].strip()
                        if not text: continue
                        
                        # Heuristic: If font is bold or larger than 12pt, it's a heading
                        if "Bold" in span["font"] or span["size"] > 12:
                            if len(text) < 100: # Headings are usually short
                                is_heading = True
                                last_heading = text
                        
                        block_text += text + " "
                
                if block_text.strip():
                    blocks_out.append({
                        "text": block_text.strip(),
                        "page": page_num,
                        "heading": last_heading,
                        "is_heading": is_heading
                    })
        doc.close()
    except Exception as e:
        logger.error(f"Extraction error: {e}")
    return blocks_out

def categorize_document(file_name, sample_text):
    """Heuristic to determine document type"""
    name = file_name.lower()
    text = sample_text.lower()
    if any(k in name or k in text for k in ["law", "regulation", "statute", "decree"]):
        return "Laws & Regulations"
    if any(k in name or k in text for k in ["iso", "standard", "nist", "iec"]):
        return "Standards"
    if any(k in name or k in text for k in ["policy", "charter"]):
        return "Policies"
    if any(k in name or k in text for k in ["procedure", "process", "sop", "workflow"]):
        return "Processes or procedures"
    if any(k in name or k in text for k in ["hr", "human resource", "leave", "holiday", "employee"]):
        return "Policies"
    return "Guidelines"


def rechunk_blocks(blocks, target_tokens=500, overlap_tokens=50):
    """Rechunk structural blocks into consistent ~500-token chunks with overlap.
    
    Small blocks are merged; large blocks are split. Page number and heading
    metadata are preserved from the original structural block.
    """
    if not blocks:
        return blocks
    
    # Rough token estimate: 1 token ≈ 4 characters
    chars_per_token = 4
    target_chars = target_tokens * chars_per_token
    overlap_chars = overlap_tokens * chars_per_token
    
    rechunked = []
    buffer_text = ""
    buffer_page = blocks[0].get("page", 1)
    buffer_heading = blocks[0].get("heading", "General")
    
    for block in blocks:
        text = block.get("text", "").strip()
        if not text:
            continue
        
        # If this block is a heading, update the heading tracker
        if block.get("is_heading") and text:
            buffer_heading = text
        
        # If adding this block would exceed target, flush the buffer
        if buffer_text and (len(buffer_text) + len(text)) > target_chars:
            rechunked.append({
                "text": buffer_text.strip(),
                "page": buffer_page,
                "heading": buffer_heading,
                "is_heading": False
            })
            # Keep overlap from end of previous chunk
            if overlap_chars > 0 and len(buffer_text) > overlap_chars:
                buffer_text = buffer_text[-overlap_chars:] + " " + text
            else:
                buffer_text = text
            buffer_page = block.get("page", buffer_page)
        else:
            if buffer_text:
                buffer_text += " " + text
            else:
                buffer_text = text
                buffer_page = block.get("page", 1)
        
        # If this single block is much larger than target, split it
        while len(buffer_text) > target_chars * 1.5:
            split_point = buffer_text.rfind('. ', 0, target_chars)
            if split_point == -1:
                split_point = buffer_text.rfind(' ', 0, target_chars)
            if split_point == -1:
                split_point = target_chars
            
            rechunked.append({
                "text": buffer_text[:split_point + 1].strip(),
                "page": buffer_page,
                "heading": buffer_heading,
                "is_heading": False
            })
            buffer_text = buffer_text[max(0, split_point + 1 - overlap_chars):]
    
    # Flush remaining buffer
    if buffer_text.strip():
        rechunked.append({
            "text": buffer_text.strip(),
            "page": buffer_page,
            "heading": buffer_heading,
            "is_heading": False
        })
    
    return rechunked

def process_document(db, file_id, file_path, use_ocr, file_url, ocr_lang="en", org_id="default"):
    def process():
        local_db = SessionLocal()
        try:
            ext = os.path.splitext(file_path)[1].lower()
            blocks = []
            ocr_used = False
            
            if ext == ".pdf":
                ocr_languages = _parse_ocr_languages(ocr_lang)

                # Decide whether to use OCR
                if use_ocr:
                    logger.info(f"OCR explicitly enabled for {file_path}, languages: {ocr_languages}")
                    ocr_blocks = extract_pdf_ocr_blocks(file_path, ocr_languages)
                    if ocr_blocks:
                        blocks = ocr_blocks
                        ocr_used = True
                    else:
                        logger.warning("OCR failed, falling back to text extraction")

                # Auto-detect scanned PDFs even if use_ocr=False
                if not blocks:
                    import fitz
                    doc = fitz.open(file_path)
                    last_h = "Introduction"
                    for page_num, page in enumerate(doc, start=1):
                        dict_page = page.get_text("dict")
                        for b in dict_page["blocks"]:
                            if "lines" not in b: continue
                            block_text = ""
                            is_h = False
                            for line in b["lines"]:
                                for span in line["spans"]:
                                    txt = span["text"].strip()
                                    if not txt: continue
                                    # Improved heading detection: bold, large font, numbered sections, ALL-CAPS
                                    is_heading_candidate = (
                                        "Bold" in span["font"] or span["size"] > 12
                                        or (len(txt) < 80 and re.match(r'^\d+(\.\d+)*\s+', txt))
                                        or (len(txt) < 80 and txt.isupper() and len(txt) > 3)
                                    )
                                    if is_heading_candidate and len(txt) < 100:
                                        is_h, last_h = True, txt
                                    block_text += txt + " "
                            if block_text.strip():
                                blocks.append({"text": block_text.strip(), "page": page_num, "heading": last_h, "is_heading": is_h})
                    doc.close()

                    if not blocks or sum(len(b["text"]) for b in blocks) < 100:
                        logger.info(f"Auto-detecting scanned PDF, attempting OCR...")
                        ocr_blocks = extract_pdf_ocr_blocks(file_path, ocr_languages)
                        if ocr_blocks:
                            blocks = ocr_blocks
                            ocr_used = True
            elif ext == ".docx":
                blocks = extract_docx_blocks_improved(file_path)
            elif ext == ".pptx":
                blocks = extract_pptx_blocks(file_path)
            else:
                raise Exception(f"Unsupported file type: {ext}")

            if not blocks: raise Exception("Failed to extract content")

            # Rechunk blocks to consistent ~500-token chunks with overlap
            blocks = rechunk_blocks(blocks, target_tokens=500, overlap_tokens=50)

            # Categorization logic
            sample = blocks[0]["text"] if blocks else ""
            doc_category = categorize_document(os.path.basename(file_path), sample)
            
            db_file = local_db.query(models.File).filter(models.File.file_id == file_id).first()
            if db_file:
                db_file.category = doc_category

            chunk_count = 0
            full_text_buffer = ""
            chroma_chunks = []  # Collect chunks for batch ChromaDB insert

            for b in blocks:
                content = b["text"]
                enriched_input = f"Category: {doc_category}\nSection: {b['heading']}\nContent: {content}"
                embedding = knowledge_manager.get_embedding(enriched_input)
                
                crud.create_knowledge_chunk(
                    local_db, file_id, content, embedding, chunk_count,
                    page_number=b["page"], heading=b["heading"]
                )
                
                # Collect for ChromaDB batch insert
                chroma_chunks.append({
                    "content": content,
                    "page_number": b["page"],
                    "heading": b["heading"],
                    "chunk_index": chunk_count,
                })
                
                full_text_buffer += content + " "
                chunk_count += 1

            # Push to ChromaDB vector store
            try:
                from vector_store import add_chunks
                file_name = os.path.basename(file_path)
                # Remove UUID prefix from filename if present
                if '_' in file_name and len(file_name.split('_')[0]) == 36:
                    file_name = '_'.join(file_name.split('_')[1:])
                add_chunks(
                    chunks=chroma_chunks,
                    file_id=file_id,
                    file_name=file_name,
                    category=doc_category,
                    org_id=org_id,
                )
            except Exception as chroma_err:
                logger.error(f"ChromaDB insert failed (MySQL chunks saved): {chroma_err}")

            crud.update_file_status(local_db, file_id, "completed", full_text_buffer[:2000], None)
            local_db.commit()
            ocr_label = " (OCR)" if ocr_used else ""
            logger.info(f"✅ Indexed {chunk_count} chunks from {ext}{ocr_label} as {doc_category}")

        except Exception as e:
            logger.error(f"❌ Processing error: {e}")
            crud.update_file_status(local_db, file_id, "failed")
        finally:
            local_db.close()

    threading.Thread(target=process, daemon=True).start()


def extract_docx_blocks_improved(file_path):
    """Extracts Word paragraphs with estimated page numbers and heading detection."""
    blocks = []
    try:
        doc = DocxDocument(file_path)
        last_heading = "General"
        char_count = 0
        CHARS_PER_PAGE = 3000  # Approximate characters per page in a Word doc
        
        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue
            
            # Estimate page number from cumulative character count
            page_num = (char_count // CHARS_PER_PAGE) + 1
            char_count += len(text)
            
            # Check if paragraph is a Heading (Word style or heuristic)
            is_heading = (
                para.style.name.startswith('Heading')
                or (len(text) < 80 and re.match(r'^\d+(\.\d+)*\s+', text))
                or (len(text) < 80 and text.isupper() and len(text) > 3)
            )
            if is_heading:
                last_heading = text
            
            blocks.append({
                "text": text,
                "page": page_num,
                "heading": last_heading,
                "is_heading": is_heading
            })
    except Exception as e:
        logger.error(f"Docx Extraction error: {e}")
    return blocks