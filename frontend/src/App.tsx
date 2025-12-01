import { useState } from "react";
import { detectBeams } from "./api";
import BeamCanvas from "./BeamCanvas";
import QuantityTable from "./QuantityTable";
import { Beam } from "./types";

export default function App() {
  const [beams, setBeams] = useState<Beam[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [stats, setStats] = useState<{labels: number, lines: number, beams: number, scale?: number, scaleSource?: string} | null>(null);
  const [drawingMode, setDrawingMode] = useState(false);
  const [detecting, setDetecting] = useState(false);

  async function handleDetect() {
    try {
      setError(null);
      setDetecting(true);
      const response = await fetch("http://localhost:8000/detect");
      const data = await response.json();
      setBeams(data.beams || []);
      setStats(data.stats || null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to detect beams");
      console.error("Error detecting beams:", err);
    } finally {
      setDetecting(false);
    }
  }

  function addManualBeam(beam: Beam) {
    console.log("addManualBeam called with:", beam);
    setBeams(prev => {
      const updated = [...prev, beam];
      console.log("Updated beams array, new count:", updated.length);
      return updated;
    });
  }

  function updateBeam(id: string, updates: Partial<Beam>) {
    setBeams(prev => prev.map(b => b.id === id ? { ...b, ...updates } : b));
  }

  function deleteBeam(id: string) {
    setBeams(prev => prev.filter(b => b.id !== id));
    // Clear selection if the deleted beam was selected
    if (selected === id) {
      setSelected(null);
    }
  }

  return (
    <div style={{ display: "flex", height: "100vh", overflow: "hidden" }}>
      <div style={{ 
        width: 320, 
        borderRight: "1px solid #ccc", 
        padding: 10,
        display: "flex",
        flexDirection: "column",
        overflow: "hidden"
      }}>
        <div style={{ marginBottom: 10, display: "flex", alignItems: "center" }}>
          <img 
            src="/steelsnap-logo.png" 
            alt="SteelSnap" 
            style={{ 
              height: 40, 
              width: "auto",
              maxWidth: "100%"
            }}
          />
        </div>
        <button 
          onClick={handleDetect} 
          disabled={detecting}
          style={{ 
            marginBottom: 10, 
            padding: "8px 16px",
            opacity: detecting ? 0.6 : 1,
            cursor: detecting ? "not-allowed" : "pointer",
            position: "relative"
          }}
        >
          {detecting ? (
            <span style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              <span style={{
                width: "14px",
                height: "14px",
                border: "2px solid #f3f3f3",
                borderTop: "2px solid #2196F3",
                borderRadius: "50%",
                animation: "spin 1s linear infinite",
                display: "inline-block"
              }}></span>
              Detecting...
            </span>
          ) : (
            "Detect Beams"
          )}
        </button>
        <button 
          onClick={() => setDrawingMode(!drawingMode)} 
          style={{ 
            marginBottom: 10, 
            padding: "8px 16px",
            background: drawingMode ? "#4CAF50" : "white",
            color: drawingMode ? "white" : "#333",
            border: "1px solid #ddd",
            borderRadius: "4px",
            cursor: "pointer",
            fontWeight: drawingMode ? 600 : 400
          }}
        >
          {drawingMode ? "✓ Drawing Mode" : "Draw Beam"}
        </button>
        {drawingMode && (
          <div style={{
            marginBottom: 10,
            padding: "8px",
            background: "#e7f3ff",
            border: "1px solid #2196F3",
            borderRadius: "4px",
            fontSize: "11px",
            color: "#1565C0"
          }}>
            Click on canvas to set start point, then click again to set end point. Hold Shift for straight lines.
          </div>
        )}
        {error && (
          <div style={{ color: "red", marginBottom: 10, fontSize: 12 }}>
            {error}
          </div>
        )}
        {detecting && (
          <div style={{ 
            fontSize: 11, 
            color: "#666", 
            marginBottom: 10, 
            padding: "12px", 
            background: "#e3f2fd", 
            borderRadius: 4,
            border: "1px solid #2196F3",
            display: "flex",
            alignItems: "center",
            gap: "10px"
          }}>
            <span style={{
              width: "16px",
              height: "16px",
              border: "2px solid #f3f3f3",
              borderTop: "2px solid #2196F3",
              borderRadius: "50%",
              animation: "spin 1s linear infinite",
              display: "inline-block",
              flexShrink: 0
            }}></span>
            <span>Detecting beams... This may take a moment.</span>
          </div>
        )}
        {stats && !detecting && (
          <div style={{ fontSize: 11, color: "#666", marginBottom: 10, padding: "8px", background: "#f5f5f5", borderRadius: 4 }}>
            <div>Labels: {stats.labels}</div>
            <div>Lines: {stats.lines}</div>
            <div>Beams: {stats.beams}</div>
            {stats.scale !== undefined && (
              <div style={{ marginTop: 6, paddingTop: 6, borderTop: "1px solid #ddd" }}>
                <div style={{ fontWeight: 600, marginBottom: 2 }}>Scale:</div>
                <div>{stats.scale.toFixed(6)} ft/pixel</div>
                <div style={{ fontSize: 10, color: "#999", fontStyle: "italic" }}>
                  {stats.scaleSource?.startsWith("notation") 
                    ? `(${stats.scaleSource})`
                    : stats.scaleSource === "calculated from dimensions"
                    ? "(from dimensions)"
                    : stats.scaleSource === "default"
                    ? "(default)"
                    : `(${stats.scaleSource})`}
                </div>
              </div>
            )}
          </div>
        )}
        <div style={{ flex: 1, overflowY: "auto", overflowX: "hidden", minHeight: 0 }}>
          <QuantityTable 
            beams={beams} 
            selected={selected} 
            onSelect={setSelected}
            onDelete={deleteBeam}
          />
        </div>
      </div>

      <div style={{ flex: 1, position: "relative", overflow: "hidden" }}>
        <BeamCanvas
          beams={beams}
          selected={selected}
          onSelect={setSelected}
          onAddBeam={addManualBeam}
          onUpdateBeam={updateBeam}
          drawingMode={drawingMode}
          onDrawingModeChange={setDrawingMode}
        />
      </div>
    </div>
  );
}

