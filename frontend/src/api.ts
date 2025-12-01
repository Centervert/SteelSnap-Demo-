export async function detectBeams() {
  const res = await fetch("http://localhost:8000/detect");
  const data = await res.json();
  return data.beams;
}

export async function fetchPdf(): Promise<ArrayBuffer> {
  const res = await fetch("http://localhost:8000/pdf");
  return await res.arrayBuffer();
}

export async function analyzeLine(x1: number, y1: number, x2: number, y2: number, page: number = 6) {
  const res = await fetch("http://localhost:8000/analyze-line", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ x1, y1, x2, y2, page }),
  });
  const data = await res.json();
  return data;
}

