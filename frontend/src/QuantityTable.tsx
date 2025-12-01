import { Beam } from "./types";

interface QuantityTableProps {
  beams: Beam[];
  selected: string | null;
  onSelect: (id: string) => void;
  onDelete: (id: string) => void;
}

export default function QuantityTable({ beams, selected, onSelect, onDelete }: QuantityTableProps) {
  return (
    <div style={{ marginTop: 20 }}>
      <h3 style={{ margin: "0 0 12px 0", fontSize: 16, fontWeight: 600, color: "#333" }}>
        Quantities ({beams.length})
      </h3>
      {beams.length === 0 ? (
        <div style={{ 
          padding: "20px", 
          textAlign: "center", 
          color: "#999", 
          fontSize: 13,
          fontStyle: "italic" 
        }}>
          No beams detected yet. Click "Detect Beams" to start.
        </div>
      ) : (
        <div style={{ 
          border: "1px solid #ddd", 
          borderRadius: 4, 
          overflow: "hidden",
          backgroundColor: "#fff"
        }}>
          <table width="100%" style={{ borderCollapse: "collapse" }}>
            <thead>
              <tr style={{ backgroundColor: "#f8f9fa", borderBottom: "2px solid #ddd" }}>
                <th style={{ 
                  padding: "10px 8px", 
                  textAlign: "left", 
                  fontSize: 12, 
                  fontWeight: 600,
                  color: "#555",
                  borderRight: "1px solid #e0e0e0"
                }}>#</th>
                <th style={{ 
                  padding: "10px 8px", 
                  textAlign: "left", 
                  fontSize: 12, 
                  fontWeight: 600,
                  color: "#555",
                  borderRight: "1px solid #e0e0e0"
                }}>Label</th>
                <th style={{ 
                  padding: "10px 8px", 
                  textAlign: "right", 
                  fontSize: 12, 
                  fontWeight: 600,
                  color: "#555",
                  borderRight: "1px solid #e0e0e0",
                  width: "80px"
                }}>Length (ft)</th>
                <th style={{ 
                  padding: "10px 8px", 
                  textAlign: "center", 
                  fontSize: 12, 
                  fontWeight: 600,
                  color: "#555",
                  width: "40px"
                }}></th>
              </tr>
            </thead>
            <tbody>
              {beams.map((b, i) => (
                <tr
                  key={b.id}
                  style={{
                    backgroundColor: b.id === selected 
                      ? "#e3f2fd" 
                      : i % 2 === 0 
                        ? "#fafafa" 
                        : "#fff",
                    cursor: "pointer",
                    borderBottom: "1px solid #f0f0f0",
                    transition: "background-color 0.15s ease"
                  }}
                  onClick={() => onSelect(b.id)}
                  onMouseEnter={(e) => {
                    if (b.id !== selected) {
                      e.currentTarget.style.backgroundColor = "#f5f5f5";
                    }
                  }}
                  onMouseLeave={(e) => {
                    if (b.id !== selected) {
                      e.currentTarget.style.backgroundColor = i % 2 === 0 ? "#fafafa" : "#fff";
                    }
                  }}
                >
                  <td style={{ 
                    padding: "10px 8px", 
                    fontSize: 13,
                    color: "#666",
                    borderRight: "1px solid #f0f0f0",
                    fontWeight: b.id === selected ? 600 : 400
                  }}>
                    {i + 1}
                  </td>
                  <td style={{ 
                    padding: "10px 8px", 
                    fontSize: 13,
                    color: "#333",
                    borderRight: "1px solid #f0f0f0",
                    fontWeight: b.id === selected ? 600 : 500,
                    fontFamily: "monospace"
                  }}>
                    {b.label || <span style={{ color: "#999", fontStyle: "italic" }}>Unlabeled</span>}
                  </td>
                  <td style={{ 
                    padding: "10px 8px", 
                    fontSize: 13,
                    color: "#666",
                    textAlign: "right",
                    fontWeight: b.id === selected ? 600 : 400,
                    borderRight: "1px solid #f0f0f0"
                  }}>
                    {b.lengthFt.toFixed(1)}
                  </td>
                  <td style={{ 
                    padding: "10px 8px", 
                    textAlign: "center"
                  }}>
                    <button
                      onClick={(e) => {
                        e.stopPropagation(); // Prevent row selection
                        onDelete(b.id);
                      }}
                      style={{
                        background: "transparent",
                        border: "none",
                        color: "#dc3545",
                        cursor: "pointer",
                        fontSize: "16px",
                        padding: "4px 8px",
                        borderRadius: "4px",
                        transition: "background-color 0.15s ease",
                        lineHeight: "1"
                      }}
                      onMouseEnter={(e) => {
                        e.currentTarget.style.backgroundColor = "#fee";
                      }}
                      onMouseLeave={(e) => {
                        e.currentTarget.style.backgroundColor = "transparent";
                      }}
                      title="Delete beam"
                    >
                      ×
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

