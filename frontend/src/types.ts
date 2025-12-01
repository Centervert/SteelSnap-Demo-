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

