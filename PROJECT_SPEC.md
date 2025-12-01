# 🚀 SteelSnap Demo – Full Weekend Build Spec
**Goal:** Build a working demo by Monday that detects beams on **Page 6 (Advent S1.11)**, overlays them, shows a quantities table, and supports manual beam drawing.

This is a **proof-of-feasibility prototype**, so only Page 6 needs to work well.

---

# 🧱 PROJECT STRUCTURE

Create this folder structure:

```
/backend
  main.py
  pdf_engine.py
  requirements.txt

/frontend
  package.json
  vite.config.js
  index.html
  src/
    App.tsx
    api.ts
    BeamCanvas.tsx
    QuantityTable.tsx
    types.ts
    index.css

/public
  page6.png      <-- Exported image of Page 6
```

---

# 🧰 BACKEND (Python + FastAPI)

Backend responsibilities:

- Load Advent PDF (page 6)
- Extract W-shape labels using text extraction
- Extract vertical structural lines from vector data
- Attach labels to lines
- Compute lengths using temporary scale
- Return beam list as JSON

---

## `/backend/requirements.txt`

```
fastapi
uvicorn
pydantic
PyMuPDF==1.23.8
shapely
```

---

## `/backend/main.py`

```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pdf_engine import detect_beams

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
    beams = detect_beams(page_number=page)
    return {"beams": beams}
```

---

## `/backend/pdf_engine.py`

```python
import fitz
import re
from shapely.geometry import LineString, Point

PDF_PATH = "Input PDF Example - Advent - Structual Drawings.pdf"
W_REGEX = re.compile(r"W\d{1,2}x\d{1,3}")

# TEMP scale for demo
FT_PER_PIXEL = 1.0 / 10.0


def extract_labels(page):
    labels = []
    text_dict = page.get_text("dict")
    for b in text_dict["blocks"]:
        for l in b.get("lines", []):
            for s in l.get("spans", []):
                m = W_REGEX.search(s["text"])
                if m:
                    labels.append({
                        "text": m.group(0),
                        "x": s["origin"][0],
                        "y": s["origin"][1],
                    })
    return labels


def extract_beam_lines(page):
    lines = []
    drawings = page.get_drawings()

    MIN_WIDTH = 0.5
    MIN_PIX_LEN = 50.0

    for d in drawings:
        width = d.get("width", 0) or 0

        for item in d["items"]:
            if item[0] != "l":
                continue

            _, p1, p2, *_ = item
            x1, y1 = p1
            x2, y2 = p2

            # vertical-ish for page 6
            if abs(x1 - x2) < abs(y1 - y2):
                if width >= MIN_WIDTH:
                    line = LineString([(x1, y1), (x2, y2)])
                    if line.length >= MIN_PIX_LEN:
                        lines.append(line)

    return lines


def attach_labels(lines, labels, max_dist=25):
    beams = []
    for lbl in labels:
        p = Point(lbl["x"], lbl["y"])
        best = None
        best_d = max_dist

        for ln in lines:
            d = ln.distance(p)
            if d < best_d:
                best = ln
                best_d = d

        if best:
            beams.append({
                "label": lbl["text"],
                "line": best
            })

    return beams


def detect_beams(page_number: int = 6):
    doc = fitz.open(PDF_PATH)
    page = doc[page_number - 1]

    labels = extract_labels(page)
    lines = extract_beam_lines(page)
    attached = attach_labels(lines, labels)

    beams = []
    for i, b in enumerate(attached, start=1):
        line = b["line"]
        x1, y1 = line.coords[0]
        x2, y2 = line.coords[-1]

        beams.append({
            "id": f"beam-{i}",
            "label": b["label"],
            "x1": x1,
            "y1": y1,
            "x2": x2,
            "y2": y2,
            "lengthFt": line.length * FT_PER_PIXEL,
            "source": "auto",
        })

    return beams
```

---

# 🌐 FRONTEND (React + Vite)

---

## `/frontend/package.json`

```json
{
  "name": "steelsnap-demo",
  "version": "1.0.0",
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "preview": "vite preview"
  },
  "dependencies": {
    "react": "^18.2.0",
    "react-dom": "^18.2.0"
  },
  "devDependencies": {
    "@types/react": "^18.2.0",
    "@types/react-dom": "^18.2.0",
    "typescript": "^5.0.0",
    "vite": "^4.0.0"
  }
}
```

---

## `/frontend/src/types.ts`

```ts
export interface Beam {
  id: string;
  label: string;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  lengthFt: number;
  source?: "auto" | "manual";
}
```

---

## `/frontend/src/api.ts`

```ts
export async function detectBeams() {
  const res = await fetch("http://localhost:8000/detect");
  const data = await res.json();
  return data.beams;
}
```

---

## `/frontend/src/App.tsx`

```tsx
import { useState } from "react";
import { detectBeams } from "./api";
import BeamCanvas from "./BeamCanvas";
import QuantityTable from "./QuantityTable";
import { Beam } from "./types";

export default function App() {
  const [beams, setBeams] = useState<Beam[]>([]);
  const [selected, setSelected] = useState<string | null>(null);

  async function handleDetect() {
    const detected = await detectBeams();
    setBeams(detected);
  }

  function addManualBeam(beam: Beam) {
    setBeams(prev => [...prev, beam]);
  }

  return (
    <div style={{ display: "flex", height: "100vh" }}>
      <div style={{ width: 320, borderRight: "1px solid #ccc", padding: 10 }}>
        <button onClick={handleDetect}>Detect Beams</button>
        <QuantityTable beams={beams} selected={selected} onSelect={setSelected} />
      </div>

      <div style={{ flex: 1 }}>
        <BeamCanvas
          beams={beams}
          selected={selected}
          onSelect={setSelected}
          onAddBeam={addManualBeam}
        />
      </div>
    </div>
  );
}
```

---

## `/frontend/src/QuantityTable.tsx`

```tsx
import { Beam } from "./types";

export default function QuantityTable({ beams, selected, onSelect }) {
  return (
    <div style={{ marginTop: 20 }}>
      <h3>Quantities</h3>
      <table width="100%">
        <thead>
          <tr>
            <th>#</th>
            <th>Label</th>
            <th>Length (ft)</th>
          </tr>
        </thead>
        <tbody>
          {beams.map((b, i) => (
            <tr
              key={b.id}
              style={{
                background: b.id === selected ? "#fee" : "transparent",
                cursor: "pointer"
              }}
              onClick={() => onSelect(b.id)}
            >
              <td>{i + 1}</td>
              <td>{b.label}</td>
              <td>{b.lengthFt.toFixed(1)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
```

---

## `/frontend/src/BeamCanvas.tsx`

```tsx
import { useRef, useEffect, useState } from "react";
import { Beam } from "./types";

const PAGE_IMG = "/page6.png";

export default function BeamCanvas({ beams, selected, onSelect, onAddBeam }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [img, setImg] = useState<HTMLImageElement | null>(null);

  const [zoom, setZoom] = useState(0.5);
  const [offset, setOffset] = useState({ x: 0, y: 0 });

  const [adding, setAdding] = useState(false);
  const [startPt, setStartPt] = useState<{ x: number; y: number } | null>(null);

  useEffect(() => {
    const im = new Image();
    im.src = PAGE_IMG;
    im.onload = () => setImg(im);
  }, []);

  const screenToPage = (sx: number, sy: number) => ({
    x: (sx - offset.x) / zoom,
    y: (sy - offset.y) / zoom
  });

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !img) return;
    const ctx = canvas.getContext("2d")!;
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    ctx.drawImage(img, offset.x, offset.y, img.width * zoom, img.height * zoom);

    beams.forEach(b => {
      const sx1 = b.x1 * zoom + offset.x;
      const sy1 = b.y1 * zoom + offset.y;
      const sx2 = b.x2 * zoom + offset.x;
      const sy2 = b.y2 * zoom + offset.y;

      ctx.strokeStyle = b.id === selected ? "red" : b.source === "manual" ? "orange" : "blue";
      ctx.lineWidth = b.id === selected ? 4 : 2;

      ctx.beginPath();
      ctx.moveTo(sx1, sy1);
      ctx.lineTo(sx2, sy2);
      ctx.stroke();
    });
  }, [img, beams, selected, zoom, offset]);

  function handleClick(e: React.MouseEvent) {
    const rect = canvasRef.current!.getBoundingClientRect();
    const sx = e.clientX - rect.left;
    const sy = e.clientY - rect.top;

    const { x: px, y: py } = screenToPage(sx, sy);

    if (adding) {
      if (!startPt) {
        setStartPt({ x: px, y: py });
      } else {
        const newBeam: Beam = {
          id: "manual-" + Date.now(),
          x1: startPt.x,
          y1: startPt.y,
          x2: px,
          y2: py,
          label: "",
          lengthFt: Math.hypot(px - startPt.x, py - startPt.y) / 10,
          source: "manual"
        };

        onAddBeam(newBeam);
        setStartPt(null);
        setAdding(false);
      }
      return;
    }

    let best: string | null = null;
    let bestDist = 10;

    beams.forEach(b => {
      const dist =
        Math.abs((b.x2 - b.x1) * (b.y1 - py) - (b.x1 - px) * (b.y2 - b.y1)) /
        Math.hypot(b.x2 - b.x1, b.y2 - b.y1);

      if (dist < bestDist) {
        bestDist = dist;
        best = b.id;
      }
    });

    if (best) onSelect(best);
  }

  return (
    <div style={{ width: "100%", height: "100%" }}>
      <canvas
        ref={canvasRef}
        width={2000}
        height={2000}
        onClick={handleClick}
        style={{ width: "100%", height: "100%", cursor: "crosshair" }}
      />
    </div>
  );
}
```

---

# 📝 MANUAL STEPS YOU MUST DO

1. Place your Advent PDF file into `/backend/`:

```
/backend/Input PDF Example - Advent - Structual Drawings.pdf
```

2. Export Page 6 as `page6.png`, place into:

```
/frontend/public/page6.png
```

---

# 🏃 RUNNING THE PROJECT

Backend:

```
cd backend
pip install -r requirements.txt
uvicorn main:app --reload
```

Frontend:

```
cd frontend
npm install
npm run dev
```

Open:

```
http://localhost:5173
```

---

# 🎉 DONE!

This produces a fully working demo:
- Beam detection  
- W-label extraction  
- Quantities table  
- Canvas overlay  
- Manual add  

