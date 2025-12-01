import { useRef, useEffect, useState } from "react";
import * as pdfjsLib from "pdfjs-dist";
import { Beam } from "./types";
import { fetchPdf, analyzeLine } from "./api";
import BeamConfirmModal from "./BeamConfirmModal";

// Set up worker
if (typeof window !== 'undefined' && pdfjsLib.GlobalWorkerOptions) {
  pdfjsLib.GlobalWorkerOptions.workerSrc = `https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js`;
}

interface BeamCanvasProps {
  beams: Beam[];
  selected: string | null;
  onSelect: (id: string) => void;
  onAddBeam: (beam: Beam) => void;
  onUpdateBeam?: (id: string, updates: Partial<Beam>) => void;
  drawingMode?: boolean;
  onDrawingModeChange?: (enabled: boolean) => void;
}

interface PageInfo {
  width: number;
  height: number;
  viewport: any;
}

export default function BeamCanvas({ beams, selected, onSelect, onAddBeam, onUpdateBeam, drawingMode, onDrawingModeChange }: BeamCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const overlayCanvasRef = useRef<HTMLCanvasElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const pdfRenderedRef = useRef<boolean>(false);
  const [pageInfo, setPageInfo] = useState<PageInfo | null>(null);
  const [pdfPage, setPdfPage] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [zoom, setZoom] = useState(0.5);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  
  // Modal state for confirming drawn beams - declare early to avoid hoisting issues
  const [showConfirmModal, setShowConfirmModal] = useState(false);
  const [pendingBeam, setPendingBeam] = useState<{
    x1: number;
    y1: number;
    x2: number;
    y2: number;
    initialLength: number;
  } | null>(null);
  
  const [adding, setAdding] = useState(drawingMode || false);
  const [startPt, setStartPt] = useState<{ x: number; y: number } | null>(null);
  const [previewEnd, setPreviewEnd] = useState<{ x: number; y: number } | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [shiftPressed, setShiftPressed] = useState(false);
  const [mouseOverCanvas, setMouseOverCanvas] = useState(false);
  
  // Drag state for editing beam endpoints
  const [draggingEndpoint, setDraggingEndpoint] = useState<"start" | "end" | null>(null);
  const [dragStartPos, setDragStartPos] = useState<{ x: number; y: number } | null>(null);
  const [hoveredGrabPoint, setHoveredGrabPoint] = useState<"start" | "end" | null>(null);
  
  // Zoom controls
  const handleZoomIn = () => {
    setZoom(prev => Math.min(prev * 1.2, 5.0)); // Max 5x zoom
  };
  
  const handleZoomOut = () => {
    setZoom(prev => Math.max(prev / 1.2, 0.1)); // Min 0.1x zoom
  };
  
  const handleZoomFit = () => {
    if (!pageInfo || !containerRef.current) return;
    const container = containerRef.current;
    const rect = container.getBoundingClientRect();
    const containerWidth = rect.width;
    const containerHeight = rect.height;
    
    if (containerWidth <= 0 || containerHeight <= 0) return;
    
    const pdfWidth = pageInfo.width;
    const pdfHeight = pageInfo.height;
    
    if (pdfWidth <= 0 || pdfHeight <= 0) return;
    
    const scaleX = containerWidth / pdfWidth;
    const scaleY = containerHeight / pdfHeight;
    const fitScale = Math.min(scaleX, scaleY) * 0.95;
    
    if (fitScale > 0 && isFinite(fitScale)) {
      setZoom(fitScale);
      setOffset({ x: 0, y: 0 }); // Reset offset when fitting
    }
  };
  
  // Mouse wheel zoom
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    
    const handleWheel = (e: WheelEvent) => {
      if (e.ctrlKey || e.metaKey) {
        e.preventDefault();
        const delta = e.deltaY > 0 ? 0.9 : 1.1;
        setZoom(prev => {
          const newZoom = prev * delta;
          return Math.max(0.1, Math.min(5.0, newZoom));
        });
      }
    };
    
    container.addEventListener('wheel', handleWheel, { passive: false });
    return () => container.removeEventListener('wheel', handleWheel);
  }, []);
  
  // Calculate initial zoom to fit PDF in container
  useEffect(() => {
    if (!pageInfo || !containerRef.current) return;
    
    const calculateFit = () => {
      const container = containerRef.current;
      if (!container) return;
      
      const rect = container.getBoundingClientRect();
      const containerWidth = rect.width;
      const containerHeight = rect.height;
      
      // Only calculate if container has valid dimensions
      if (containerWidth <= 0 || containerHeight <= 0) {
        // Retry if container not ready yet
        setTimeout(calculateFit, 50);
        return;
      }
      
      const pdfWidth = pageInfo.width;
      const pdfHeight = pageInfo.height;
      
      if (pdfWidth <= 0 || pdfHeight <= 0) return;
      
      // Calculate scale to fit
      const scaleX = containerWidth / pdfWidth;
      const scaleY = containerHeight / pdfHeight;
      const fitScale = Math.min(scaleX, scaleY) * 0.95; // 95% to add some padding
      
      if (fitScale > 0 && isFinite(fitScale)) {
        setZoom(fitScale);
      }
    };
    
    // Try multiple times to ensure container is ready
    const timeout1 = setTimeout(calculateFit, 0);
    const timeout2 = setTimeout(calculateFit, 50);
    const timeout3 = setTimeout(calculateFit, 200);
    
    // Also recalculate on window resize
    window.addEventListener('resize', calculateFit);
    
    return () => {
      clearTimeout(timeout1);
      clearTimeout(timeout2);
      clearTimeout(timeout3);
      window.removeEventListener('resize', calculateFit);
    };
  }, [pageInfo]);
  
  // Sync with external drawingMode prop
  useEffect(() => {
    if (drawingMode !== undefined) {
      setAdding(drawingMode);
      if (!drawingMode) {
        setStartPt(null);
        setPreviewEnd(null);
        setAnalyzing(false);
        // Cancel any pending beam confirmation if drawing mode is turned off
        if (showConfirmModal) {
          setShowConfirmModal(false);
          setPendingBeam(null);
        }
      }
    }
  }, [drawingMode, showConfirmModal]);

  // Load PDF and page 6
  useEffect(() => {
    async function loadPdf() {
      try {
        setLoading(true);
        setError(null);
        const pdfData = await fetchPdf();
        const pdf = await pdfjsLib.getDocument({ data: pdfData }).promise;
        const page = await pdf.getPage(6); // Page 6 (1-indexed)
        const viewport = page.getViewport({ scale: 1.0 });
        
        setPageInfo({
          width: viewport.width,
          height: viewport.height,
          viewport: viewport
        });
        setPdfPage(page);
        setLoading(false);
      } catch (error) {
        console.error("Error loading PDF:", error);
        setError(error instanceof Error ? error.message : "Failed to load PDF");
        setLoading(false);
      }
    }
    loadPdf();
  }, []);

  const screenToPage = (sx: number, sy: number) => {
    const canvas = canvasRef.current;
    const container = containerRef.current;
    if (!canvas || !pageInfo || !container) return { x: 0, y: 0 };
    
    // sx and sy are already relative to the canvas element's bounding box (from e.clientX - rect.left)
    // The canvas element's CSS size is pageInfo.width * zoom x pageInfo.height * zoom
    // So sx/sy are already in the scaled coordinate system
    
    // Transform from canvas coordinates (scaled by zoom) to page coordinates
    // The rendering applies: pageX * zoom + offset.x = canvasX
    // So to reverse: pageX = (canvasX - offset.x) / zoom
    // where canvasX is the position in the canvas element's coordinate system
    return {
      x: (sx - offset.x) / zoom,
      y: (sy - offset.y) / zoom
    };
  };

  // Snap to nearby beam endpoints when drawing
  const snapToBeam = (px: number, py: number, snapDistance: number = 10): { x: number; y: number } => {
    if (!adding || beams.length === 0) return { x: px, y: py };
    
    let bestSnap: { x: number; y: number; dist: number } | null = null;
    
    // Check all beam endpoints
    for (const beam of beams) {
      // Check start point
      const dist1 = Math.hypot(px - beam.x1, py - beam.y1);
      if (dist1 < snapDistance && (!bestSnap || dist1 < bestSnap.dist)) {
        bestSnap = { x: beam.x1, y: beam.y1, dist: dist1 };
      }
      
      // Check end point
      const dist2 = Math.hypot(px - beam.x2, py - beam.y2);
      if (dist2 < snapDistance && (!bestSnap || dist2 < bestSnap.dist)) {
        bestSnap = { x: beam.x2, y: beam.y2, dist: dist2 };
      }
      
      // Also check if clicking on the beam line itself (for better accuracy)
      const lineLength = Math.hypot(beam.x2 - beam.x1, beam.y2 - beam.y1);
      if (lineLength > 0) {
        // Calculate distance to line segment
        const t = Math.max(0, Math.min(1, ((px - beam.x1) * (beam.x2 - beam.x1) + (py - beam.y1) * (beam.y2 - beam.y1)) / (lineLength * lineLength)));
        const projX = beam.x1 + t * (beam.x2 - beam.x1);
        const projY = beam.y1 + t * (beam.y2 - beam.y1);
        const distToLine = Math.hypot(px - projX, py - projY);
        
        // If close to the line and within the segment, snap to the projection
        if (distToLine < snapDistance && t > 0 && t < 1 && (!bestSnap || distToLine < bestSnap.dist)) {
          bestSnap = { x: projX, y: projY, dist: distToLine };
        }
      }
    }
    
    return bestSnap ? { x: bestSnap.x, y: bestSnap.y } : { x: px, y: py };
  };

  // Set up canvas size based on PDF dimensions and zoom
  useEffect(() => {
    const canvas = canvasRef.current;
    const overlayCanvas = overlayCanvasRef.current;
    const container = containerRef.current;
    if (!canvas || !container || !pageInfo) return;

    const resizeCanvas = () => {
      const dpr = window.devicePixelRatio || 1;
      
      // Calculate canvas size based on PDF dimensions and zoom
      const scaledWidth = pageInfo.width * zoom;
      const scaledHeight = pageInfo.height * zoom;
      
      // Set display size to match scaled PDF
      canvas.style.width = scaledWidth + 'px';
      canvas.style.height = scaledHeight + 'px';
      
      // Set actual size in memory (scaled for device pixel ratio)
      canvas.width = scaledWidth * dpr;
      canvas.height = scaledHeight * dpr;
      
      // Reset transform and scale the context to account for device pixel ratio
      const ctx = canvas.getContext("2d")!;
      ctx.setTransform(1, 0, 0, 1, 0, 0); // Reset transform
      ctx.scale(dpr, dpr);
      
      // Also resize overlay canvas
      if (overlayCanvas) {
        overlayCanvas.style.width = scaledWidth + 'px';
        overlayCanvas.style.height = scaledHeight + 'px';
        overlayCanvas.width = scaledWidth * dpr;
        overlayCanvas.height = scaledHeight * dpr;
        const overlayCtx = overlayCanvas.getContext("2d")!;
        overlayCtx.setTransform(1, 0, 0, 1, 0, 0);
        overlayCtx.scale(dpr, dpr);
      }
    };

    resizeCanvas();
    window.addEventListener('resize', resizeCanvas);
    return () => window.removeEventListener('resize', resizeCanvas);
  }, [pageInfo, zoom]);

  // Render PDF page with debounced zoom updates to prevent flickering
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !pdfPage || !pageInfo) return;
    
    const ctx = canvas.getContext("2d")!;
    
    // Create scaled viewport for rendering at current zoom
    const scaledViewport = pdfPage.getViewport({ scale: zoom });
    
    // Cancel any previous render task
    let renderTask: any = null;
    let cancelled = false;
    
    // Mark PDF as not rendered yet
    pdfRenderedRef.current = false;
    
    // Clear canvas first (using display dimensions, not DPR-scaled)
    const displayWidth = pageInfo.width * zoom;
    const displayHeight = pageInfo.height * zoom;
    ctx.clearRect(0, 0, displayWidth, displayHeight);
    
    // Render PDF with offset applied
    ctx.save();
    ctx.translate(offset.x, offset.y);
    const renderContext = {
      canvasContext: ctx,
      viewport: scaledViewport
    };

    renderTask = pdfPage.render(renderContext);
    renderTask.promise.then(() => {
      if (cancelled) return;
      ctx.restore();
      
      // Mark PDF as rendered
      pdfRenderedRef.current = true;
    }).catch((error: unknown) => {
      if (!cancelled) {
        console.error("Error rendering PDF:", error);
        ctx.restore();
      }
    });
    
    // Cleanup function to cancel render if component unmounts or effect re-runs
    return () => {
      cancelled = true;
      if (renderTask) {
        renderTask.cancel();
      }
    };
  }, [pdfPage, pageInfo, zoom, offset]);

  // Draw beams and preview line on overlay canvas (separate from PDF, so they persist during zoom/pan)
  // Combined into one effect to prevent one from clearing the other
  useEffect(() => {
    if (!pageInfo) return;
    
    const overlayCanvas = overlayCanvasRef.current;
    if (!overlayCanvas) return;
    
    const ctx = overlayCanvas.getContext("2d")!;
    const dpr = window.devicePixelRatio || 1;
    const displayWidth = pageInfo.width * zoom;
    const displayHeight = pageInfo.height * zoom;
    
    // Use requestAnimationFrame for smooth updates
    const frameId = requestAnimationFrame(() => {
      // Clear the overlay canvas once
      ctx.clearRect(0, 0, displayWidth, displayHeight);
      
      // Draw all current beams first
      beams.forEach(b => {
        const sx1 = b.x1 * zoom + offset.x;
        const sy1 = b.y1 * zoom + offset.y;
        const sx2 = b.x2 * zoom + offset.x;
        const sy2 = b.y2 * zoom + offset.y;

        ctx.strokeStyle = b.id === selected ? "#FF0000" : b.source === "manual" ? "#FF8800" : "#0066FF"; // Brighter blue
        ctx.lineWidth = (b.id === selected ? 5 : 3) / dpr; // Thicker lines
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';
        ctx.setLineDash([]);

        ctx.beginPath();
        ctx.moveTo(sx1, sy1);
        ctx.lineTo(sx2, sy2);
        ctx.stroke();
        
        // Draw grab points (dots) at endpoints if beam is selected
        if (b.id === selected) {
          const baseRadius = 6 / dpr;
          const hoverRadius = 8 / dpr;
          
          // Draw start point
          const startRadius = hoveredGrabPoint === "start" ? hoverRadius : baseRadius;
          ctx.fillStyle = hoveredGrabPoint === "start" ? "#1976D2" : "#2196F3";
          ctx.beginPath();
          ctx.arc(sx1, sy1, startRadius, 0, Math.PI * 2);
          ctx.fill();
          ctx.strokeStyle = "white";
          ctx.lineWidth = 2 / dpr;
          ctx.stroke();
          
          // Draw end point
          const endRadius = hoveredGrabPoint === "end" ? hoverRadius : baseRadius;
          ctx.fillStyle = hoveredGrabPoint === "end" ? "#1976D2" : "#2196F3";
          ctx.beginPath();
          ctx.arc(sx2, sy2, endRadius, 0, Math.PI * 2);
          ctx.fill();
          ctx.strokeStyle = "white";
          ctx.lineWidth = 2 / dpr;
          ctx.stroke();
        }
      });
      
      // Then draw preview line on top if in drawing mode or analyzing
      if ((adding || analyzing) && startPt && previewEnd) {
        const sx1 = startPt.x * zoom + offset.x;
        const sy1 = startPt.y * zoom + offset.y;
        const sx2 = previewEnd.x * zoom + offset.x;
        const sy2 = previewEnd.y * zoom + offset.y;

        ctx.strokeStyle = analyzing ? "#ffaa00" : shiftPressed ? "#0066ff" : "#00aa00";
        ctx.lineWidth = 3 / dpr;
        ctx.setLineDash([5, 5]);
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';

        ctx.beginPath();
        ctx.moveTo(sx1, sy1);
        ctx.lineTo(sx2, sy2);
        ctx.stroke();
        ctx.setLineDash([]);
      }
    });
    
    return () => cancelAnimationFrame(frameId);
  }, [beams, selected, adding, startPt, previewEnd, analyzing, shiftPressed, zoom, offset, pageInfo, draggingEndpoint, hoveredGrabPoint]);

  function handleMouseMove(e: React.MouseEvent) {
    // Update hover state for grab points (when not dragging and not in drawing mode)
    if (!draggingEndpoint && !adding && selected) {
      const rect = canvasRef.current!.getBoundingClientRect();
      const sx = e.clientX - rect.left;
      const sy = e.clientY - rect.top;
      const selectedBeam = beams.find(b => b.id === selected);
      if (selectedBeam) {
        const grabPoint = isClickOnGrabPoint(sx, sy, selectedBeam, zoom, offset);
        setHoveredGrabPoint(grabPoint);
      } else {
        setHoveredGrabPoint(null);
      }
    }
    
    // Only update preview if mouse is actually over the canvas and we're in drawing mode
    if (adding && startPt && mouseOverCanvas) {
      const rect = canvasRef.current!.getBoundingClientRect();
      const sx = e.clientX - rect.left;
      const sy = e.clientY - rect.top;
      let { x: px, y: py } = screenToPage(sx, sy);
      
      // Apply snap to beam endpoints
      const snapped = snapToBeam(px, py);
      px = snapped.x;
      py = snapped.y;
      
      // If Shift is pressed, constrain to horizontal or vertical
      if (e.shiftKey || shiftPressed) {
        const dx = Math.abs(px - startPt.x);
        const dy = Math.abs(py - startPt.y);
        // Make it horizontal or vertical based on which is larger
        if (dx > dy) {
          py = startPt.y; // Horizontal line
        } else {
          px = startPt.x; // Vertical line
        }
      }
      
      setPreviewEnd({ x: px, y: py });
    }
  }

  function handleMouseEnter() {
    setMouseOverCanvas(true);
  }

  function handleMouseLeave() {
    setMouseOverCanvas(false);
    setHoveredGrabPoint(null);
    // Clear preview when mouse leaves canvas
    if (adding && startPt) {
      setPreviewEnd(null);
    }
    // Stop dragging if mouse leaves canvas
    if (draggingEndpoint) {
      setDraggingEndpoint(null);
      setDragStartPos(null);
    }
  }
  
  function handleMouseDown(e: React.MouseEvent) {
    // Check if clicking on a grab point to start dragging
    if (!adding && selected) {
      const rect = canvasRef.current!.getBoundingClientRect();
      const sx = e.clientX - rect.left;
      const sy = e.clientY - rect.top;
      const { x: px, y: py } = screenToPage(sx, sy);
      
      const selectedBeam = beams.find(b => b.id === selected);
      if (selectedBeam) {
        const grabPoint = isClickOnGrabPoint(sx, sy, selectedBeam, zoom, offset);
        if (grabPoint) {
          // Start dragging
          console.log("Mouse down - starting drag on", grabPoint);
          setDraggingEndpoint(grabPoint);
          setDragStartPos({ x: px, y: py });
          e.preventDefault(); // Prevent default to ensure we capture mouse up
          return;
        }
      }
    }
  }
  
  function handleMouseUp(e?: React.MouseEvent) {
    // Stop dragging when mouse is released
    if (draggingEndpoint) {
      console.log("Mouse up - stopping drag");
      setDraggingEndpoint(null);
      setDragStartPos(null);
    }
  }
  
  // Add window-level mouse up listener to catch mouse release outside canvas
  useEffect(() => {
    if (draggingEndpoint) {
      const handleWindowMouseUp = () => {
        console.log("Window mouse up - stopping drag");
        setDraggingEndpoint(null);
        setDragStartPos(null);
      };
      
      window.addEventListener("mouseup", handleWindowMouseUp);
      return () => {
        window.removeEventListener("mouseup", handleWindowMouseUp);
      };
    }
  }, [draggingEndpoint]);
  
  function handleKeyDown(e: KeyboardEvent) {
    if (e.key === "Shift") {
      setShiftPressed(true);
    }
  }
  
  function handleKeyUp(e: KeyboardEvent) {
    if (e.key === "Shift") {
      setShiftPressed(false);
    }
  }
  
  // Add keyboard listeners for Shift key
  useEffect(() => {
    window.addEventListener("keydown", handleKeyDown);
    window.addEventListener("keyup", handleKeyUp);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
      window.removeEventListener("keyup", handleKeyUp);
    };
  }, []);

  // Check if click is on a grab point
  function isClickOnGrabPoint(screenX: number, screenY: number, beam: any, zoom: number, offset: { x: number; y: number }): "start" | "end" | null {
    if (!selected || beam.id !== selected) return null;
    
    const grabPointRadius = 10; // pixels in screen coordinates
    const sx1 = beam.x1 * zoom + offset.x;
    const sy1 = beam.y1 * zoom + offset.y;
    const sx2 = beam.x2 * zoom + offset.x;
    const sy2 = beam.y2 * zoom + offset.y;
    
    const distToStart = Math.hypot(screenX - sx1, screenY - sy1);
    const distToEnd = Math.hypot(screenX - sx2, screenY - sy2);
    
    if (distToStart < grabPointRadius) return "start";
    if (distToEnd < grabPointRadius) return "end";
    return null;
  }

  function handleClick(e: React.MouseEvent) {
    console.log("handleClick called, adding mode:", adding, "startPt:", startPt, "draggingEndpoint:", draggingEndpoint);
    
    // Don't handle clicks if we just finished dragging
    if (draggingEndpoint !== null) {
      console.log("Ignoring click - was dragging");
      return;
    }
    
    // Don't handle clicks if not in drawing mode
    if (!adding) {
      // Handle beam selection or grab point interaction
      const rect = canvasRef.current!.getBoundingClientRect();
      const sx = e.clientX - rect.left;
      const sy = e.clientY - rect.top;
      const { x: px, y: py } = screenToPage(sx, sy);

      // Don't start drag on click - use mousedown instead

      // Otherwise, check for beam selection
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

      if (best) {
        onSelect(best);
        setHoveredGrabPoint(null); // Clear hover when selecting a different beam
      }
      return;
    }
    
    console.log("In drawing mode, processing click...");

    // Drawing mode: handle clicks
    const rect = canvasRef.current!.getBoundingClientRect();
    const sx = e.clientX - rect.left;
    const sy = e.clientY - rect.top;
    let { x: px, y: py } = screenToPage(sx, sy);

    if (!startPt) {
      // First click: set start point (with snap to nearby beams)
      const snapped = snapToBeam(px, py);
      setStartPt(snapped);
      setPreviewEnd(snapped);
    } else {
      // Second click: complete the line
      // Apply Shift constraint if needed
      if (e.shiftKey || shiftPressed) {
        const dx = Math.abs(px - startPt.x);
        const dy = Math.abs(py - startPt.y);
        if (dx > dy) {
          py = startPt.y; // Horizontal
        } else {
          px = startPt.x; // Vertical
        }
      }

      // Apply snap to end point
      const snappedEnd = snapToBeam(px, py);
      const finalX2 = snappedEnd.x;
      const finalY2 = snappedEnd.y;

      // Save coordinates before clearing state
      const savedStartX = startPt.x;
      const savedStartY = startPt.y;
      
      // Calculate initial length estimate
      const pixelLength = Math.hypot(finalX2 - savedStartX, finalY2 - savedStartY);
      const estimatedLength = pixelLength * 0.1; // Rough estimate
      
      // Keep preview visible while analyzing, but disable further drawing
      setAnalyzing(true);
      
      // Note: We keep startPt and previewEnd so the preview line stays visible during analysis
      // They'll be cleared when the modal opens

      // Calculate length and show confirmation modal
      analyzeLine(savedStartX, savedStartY, finalX2, finalY2, 6)
        .then((result) => {
          setAnalyzing(false);
          
          // Clear preview now that analysis is done
          setStartPt(null);
          setPreviewEnd(null);
          
          // Show confirmation modal with calculated length
          setPendingBeam({
            x1: savedStartX,
            y1: savedStartY,
            x2: finalX2,
            y2: finalY2,
            initialLength: result.lengthFt || estimatedLength
          });
          setShowConfirmModal(true);
        })
        .catch((error) => {
          console.error("Error analyzing line:", error);
          setAnalyzing(false);
          
          // Clear preview
          setStartPt(null);
          setPreviewEnd(null);
          
          // Show modal even if analysis fails, with estimated values
          setPendingBeam({
            x1: savedStartX,
            y1: savedStartY,
            x2: finalX2,
            y2: finalY2,
            initialLength: estimatedLength
          });
          setShowConfirmModal(true);
        });
    }

  }

  if (loading) {
    return (
      <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center" }}>
        <div>Loading PDF...</div>
      </div>
    );
  }

  if (error) {
    return (
      <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", flexDirection: "column" }}>
        <div style={{ color: "red", marginBottom: 10 }}>Error loading PDF: {error}</div>
        <button onClick={() => window.location.reload()}>Reload Page</button>
      </div>
    );
  }

  // Handle beam confirmation from modal
  const handleConfirmBeam = (label: string, lengthFt: number) => {
    if (!pendingBeam) return;
    
    const beamId = "manual-" + Date.now();
    const newBeam: Beam = {
      id: beamId,
      x1: pendingBeam.x1,
      y1: pendingBeam.y1,
      x2: pendingBeam.x2,
      y2: pendingBeam.y2,
      label: label,
      lengthFt: lengthFt,
      source: "manual"
    };

    console.log("Adding confirmed beam to quantities:", newBeam);
    onAddBeam(newBeam);
    
    // Close modal and clear pending beam
    setShowConfirmModal(false);
    setPendingBeam(null);
  };

  const handleCancelBeam = () => {
    setShowConfirmModal(false);
    setPendingBeam(null);
  };

  return (
    <div ref={containerRef} style={{ width: "100%", height: "100%", position: "relative", overflow: "auto" }}>
      {/* Loading indicator while analyzing */}
      {analyzing && (
        <div style={{
          position: "absolute",
          top: "50%",
          left: "50%",
          transform: "translate(-50%, -50%)",
          backgroundColor: "rgba(255, 255, 255, 0.9)",
          padding: "16px 24px",
          borderRadius: 8,
          boxShadow: "0 4px 12px rgba(0,0,0,0.2)",
          zIndex: 1500,
          display: "flex",
          alignItems: "center",
          gap: "12px"
        }}>
          <div style={{
            width: "20px",
            height: "20px",
            border: "3px solid #f3f3f3",
            borderTop: "3px solid #2196F3",
            borderRadius: "50%",
            animation: "spin 1s linear infinite"
          }}></div>
          <span style={{ fontSize: "14px", color: "#333" }}>Analyzing line...</span>
        </div>
      )}
      
      {/* Confirmation Modal */}
      {showConfirmModal && pendingBeam && (
        <BeamConfirmModal
          isOpen={showConfirmModal}
          initialLength={pendingBeam.initialLength}
          onConfirm={handleConfirmBeam}
          onCancel={handleCancelBeam}
        />
      )}
      
      {/* Zoom Controls - Fixed position relative to viewport, not canvas */}
      <div style={{
        position: "fixed",
        top: 10,
        right: 10,
        zIndex: 1000,
        display: "flex",
        flexDirection: "column",
        gap: 4,
        background: "white",
        borderRadius: 4,
        boxShadow: "0 2px 8px rgba(0,0,0,0.15)",
        padding: "4px"
      }}>
        <button
          onClick={handleZoomIn}
          style={{
            width: "32px",
            height: "32px",
            border: "1px solid #ddd",
            background: "white",
            cursor: "pointer",
            fontSize: "18px",
            borderRadius: "4px",
            display: "flex",
            alignItems: "center",
            justifyContent: "center"
          }}
          title="Zoom In (Ctrl/Cmd + Scroll)"
        >
          +
        </button>
        <button
          onClick={handleZoomOut}
          style={{
            width: "32px",
            height: "32px",
            border: "1px solid #ddd",
            background: "white",
            cursor: "pointer",
            fontSize: "18px",
            borderRadius: "4px",
            display: "flex",
            alignItems: "center",
            justifyContent: "center"
          }}
          title="Zoom Out (Ctrl/Cmd + Scroll)"
        >
          −
        </button>
        <button
          onClick={handleZoomFit}
          style={{
            width: "32px",
            height: "32px",
            border: "1px solid #ddd",
            background: "white",
            cursor: "pointer",
            fontSize: "12px",
            borderRadius: "4px",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            padding: 0
          }}
          title="Fit to Screen"
        >
          ⌂
        </button>
        <div style={{
          fontSize: "10px",
          textAlign: "center",
          color: "#666",
          padding: "2px 4px",
          borderTop: "1px solid #eee",
          marginTop: "2px"
        }}>
          {Math.round(zoom * 100)}%
        </div>
      </div>
      
      <div style={{ position: "relative", display: "inline-block" }}>
        <canvas
          ref={canvasRef}
          onClick={handleClick}
          onMouseDown={handleMouseDown}
          onMouseMove={handleMouseMove}
          onMouseEnter={handleMouseEnter}
          onMouseLeave={handleMouseLeave}
          onMouseUp={handleMouseUp}
          style={{ 
            display: "block", 
            cursor: adding 
              ? "crosshair" 
              : draggingEndpoint 
                ? "grabbing" 
                : hoveredGrabPoint 
                  ? "grab" 
                  : "default" 
          }}
        />
        <canvas
          ref={overlayCanvasRef}
          style={{
            position: "absolute",
            top: 0,
            left: 0,
            pointerEvents: "none",
            display: "block"
          }}
        />
      </div>
      
    </div>
  );
}

