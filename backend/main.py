from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from pdf_engine import detect_beams, find_labels_for_line
import time


class LineAnalysisRequest(BaseModel):
    x1: float
    y1: float
    x2: float
    y2: float
    page: int = 6

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/detect")
def detect(page: int = 6):
    from pdf_engine import extract_labels, extract_beam_lines, PDF_PATH
    import fitz
    
    start_time = time.time()
    print(f"[DETECT] Starting /detect endpoint for page {page} at {time.strftime('%H:%M:%S')}")
    
    try:
        # Get stats before detecting beams
        stats_start = time.time()
        print(f"[DETECT] Step 1: Opening PDF and extracting labels/lines...")
        doc = fitz.open(PDF_PATH)
        pdf_page = doc[page - 1]
        
        labels_start = time.time()
        labels = extract_labels(pdf_page)
        labels_time = time.time() - labels_start
        print(f"[DETECT] Step 1a: Extracted {len(labels)} labels in {labels_time:.2f}s")
        
        lines_start = time.time()
        lines = extract_beam_lines(pdf_page)
        lines_time = time.time() - lines_start
        print(f"[DETECT] Step 1b: Extracted {len(lines)} lines in {lines_time:.2f}s")
        
        stats_time = time.time() - stats_start
        print(f"[DETECT] Step 1 complete: Stats extraction took {stats_time:.2f}s")
        
        # Detect beams (now returns beams, scale, and scale_source)
        # Pass the already-opened doc and page to avoid reopening
        detect_start = time.time()
        print(f"[DETECT] Step 2: Starting detect_beams()...")
        
        try:
            # Call detect_beams directly (timeout is handled at a lower level if needed)
            beams, scale, scale_source = detect_beams(page_number=page, doc=doc, page=pdf_page)
            detect_time = time.time() - detect_start
            print(f"[DETECT] Step 2 complete: detect_beams() took {detect_time:.2f}s, found {len(beams)} beams")
        finally:
            # Close the document after processing
            doc.close()
        
        total_time = time.time() - start_time
        print(f"[DETECT] Endpoint complete: Total time {total_time:.2f}s")
        
        return {
            "beams": beams,
            "stats": {
                "labels": len(labels),
                "lines": len(lines),
                "beams": len(beams),
                "scale": scale,
                "scaleSource": scale_source
            }
        }
    except Exception as e:
        import traceback
        error_msg = str(e)
        traceback_str = traceback.format_exc()
        elapsed = time.time() - start_time
        print(f"[DETECT] ERROR after {elapsed:.2f}s: {error_msg}")
        print(traceback_str)
        return {
            "error": error_msg,
            "beams": [],
            "stats": {
                "labels": 0,
                "lines": 0,
                "beams": 0,
                "scale": None,
                "scaleSource": "error"
            }
        }

@app.get("/detect/stats")
def detect_stats(page: int = 6):
    from pdf_engine import extract_labels, extract_beam_lines, PDF_PATH
    import fitz
    try:
        doc = fitz.open(PDF_PATH)
        pdf_page = doc[page - 1]
        labels = extract_labels(pdf_page)
        lines = extract_beam_lines(pdf_page)
        beams, scale, scale_source = detect_beams(page_number=page)
        doc.close()
        return {
            "labels": len(labels),
            "lines": len(lines),
            "beams": len(beams),
            "scale": scale,
            "scaleSource": scale_source
        }
    except Exception as e:
        return {"error": str(e)}

@app.get("/pdf")
def get_pdf():
    return FileResponse(
        "Input PDF Example - Advent - Structual Drawings.pdf",
        media_type="application/pdf"
    )

@app.post("/analyze-line")
def analyze_line(request: LineAnalysisRequest):
    try:
        result = find_labels_for_line(
            request.x1,
            request.y1,
            request.x2,
            request.y2,
            request.page
        )
        return result
    except Exception as e:
        return {"error": str(e), "matchedLabel": None, "dimension": None, "lengthFt": 0.0, "confidence": 0.0}

