import { useState, useEffect } from "react";
import { Beam } from "./types";

interface BeamConfirmModalProps {
  isOpen: boolean;
  initialLength: number;
  onConfirm: (label: string, lengthFt: number) => void;
  onCancel: () => void;
}

export default function BeamConfirmModal({
  isOpen,
  initialLength,
  onConfirm,
  onCancel
}: BeamConfirmModalProps) {
  const [label, setLabel] = useState("");
  const [lengthFt, setLengthFt] = useState(initialLength);
  const [lengthInput, setLengthInput] = useState(initialLength.toFixed(2));

  // Reset when modal opens/closes
  useEffect(() => {
    if (isOpen) {
      setLengthFt(initialLength);
      setLengthInput(initialLength.toFixed(2));
      setLabel("");
    } else {
      setLabel("");
      setLengthFt(0);
      setLengthInput("0.00");
    }
  }, [isOpen, initialLength]);

  if (!isOpen) return null;

  const handleConfirm = () => {
    // Parse the length input to get the final value
    const finalLength = parseFloat(lengthInput);
    if (isNaN(finalLength) || finalLength < 0) {
      alert("Please enter a valid length");
      return;
    }
    onConfirm(label.trim(), finalLength);
  };

  const handleCancel = () => {
    onCancel();
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      handleConfirm();
    } else if (e.key === "Escape") {
      handleCancel();
    }
  };

  return (
    <div
      style={{
        position: "fixed",
        top: 0,
        left: 0,
        right: 0,
        bottom: 0,
        backgroundColor: "rgba(0, 0, 0, 0.5)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        zIndex: 2000
      }}
      onClick={handleCancel}
    >
      <div
        style={{
          backgroundColor: "white",
          borderRadius: 8,
          padding: "24px",
          minWidth: "400px",
          maxWidth: "500px",
          boxShadow: "0 4px 20px rgba(0,0,0,0.3)",
          position: "relative"
        }}
        onClick={(e) => e.stopPropagation()}
        onKeyDown={handleKeyDown}
        tabIndex={-1}
      >
        <h2 style={{ margin: "0 0 20px 0", fontSize: "18px", fontWeight: 600, color: "#333" }}>
          Confirm Beam Details
        </h2>

        <div style={{ marginBottom: "16px" }}>
          <label
            style={{
              display: "block",
              marginBottom: "6px",
              fontSize: "14px",
              fontWeight: 500,
              color: "#555"
            }}
          >
            Label:
          </label>
          <input
            type="text"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="e.g., W30x116"
            style={{
              width: "100%",
              padding: "8px 12px",
              fontSize: "14px",
              border: "1px solid #ddd",
              borderRadius: 4,
              fontFamily: "monospace"
            }}
            autoFocus
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleConfirm();
              } else if (e.key === "Escape") {
                handleCancel();
              }
            }}
          />
        </div>

        <div style={{ marginBottom: "20px" }}>
          <label
            style={{
              display: "block",
              marginBottom: "6px",
              fontSize: "14px",
              fontWeight: 500,
              color: "#555"
            }}
          >
            Length (ft):
          </label>
          <input
            type="text"
            value={lengthInput}
            onChange={(e) => {
              const inputValue = e.target.value;
              // Allow empty string, numbers, and one decimal point
              if (inputValue === "" || /^\d*\.?\d*$/.test(inputValue)) {
                setLengthInput(inputValue);
                // Update the numeric value for validation
                const numVal = parseFloat(inputValue);
                if (!isNaN(numVal) && numVal >= 0) {
                  setLengthFt(numVal);
                }
              }
            }}
            onBlur={(e) => {
              // Format to 2 decimal places when user leaves the field
              const numVal = parseFloat(e.target.value);
              if (!isNaN(numVal) && numVal >= 0) {
                setLengthInput(numVal.toFixed(2));
                setLengthFt(numVal);
              } else if (e.target.value === "") {
                setLengthInput(initialLength.toFixed(2));
                setLengthFt(initialLength);
              }
            }}
            style={{
              width: "100%",
              padding: "8px 12px",
              fontSize: "14px",
              border: "1px solid #ddd",
              borderRadius: 4
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleConfirm();
              } else if (e.key === "Escape") {
                handleCancel();
              }
            }}
          />
        </div>

        <div style={{ display: "flex", gap: "10px", justifyContent: "flex-end" }}>
          <button
            onClick={handleCancel}
            style={{
              padding: "8px 16px",
              fontSize: "14px",
              border: "1px solid #ddd",
              borderRadius: 4,
              background: "white",
              cursor: "pointer",
              color: "#333"
            }}
          >
            Cancel
          </button>
          <button
            onClick={handleConfirm}
            style={{
              padding: "8px 16px",
              fontSize: "14px",
              border: "none",
              borderRadius: 4,
              background: "#2196F3",
              cursor: "pointer",
              color: "white",
              fontWeight: 500
            }}
          >
            Confirm
          </button>
        </div>

        <div
          style={{
            marginTop: "12px",
            fontSize: "11px",
            color: "#999",
            textAlign: "center"
          }}
        >
          Press Enter to confirm, Esc to cancel
        </div>
      </div>
    </div>
  );
}

