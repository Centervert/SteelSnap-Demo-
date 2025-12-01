# Strategic Plan: Grid-Based Topology Approach for Accurate Beam Lengths

## Problem Statement

**Current Issue**: We're measuring the pixel length of drawn beam lines, but structural drawings intentionally draw beam lines short of column centers (daylight gaps/setbacks). This causes all lengths to be systematically short.

**Root Cause**: We're treating this as a geometry problem (measuring pixels) when it's actually a topology problem (modeling structure connectivity).

## Paradigm Shift

**From**: Measure pixel length of beam line → Apply scale → Get length (WRONG - always short)

**To**: Use beam line to determine connectivity → Identify grid intersections → Measure distance between grids → Get accurate length (CORRECT)

## Implementation Plan

### Phase A: Grid & Bay Definition

#### Step 1: Extract Grid Lines
**File**: `backend/pdf_engine.py`
**New Function**: `extect_grid_lines(page)`

- Detect long dashed lines that span the page (grid lines)
- Look for "bubble" terminators (circles containing letters/numbers: A, B, C, 1, 2, 3)
- Extract grid line coordinates and labels
- Distinguish between:
  - Vertical grid lines (labeled with numbers: 1, 2, 3, etc.)
  - Horizontal grid lines (labeled with letters: A, B, C, etc.)

**Technical Approach**:
- Use `page.get_drawings()` to find long lines (spanning >50% of page width/height)
- Use `page.get_text("dict")` to find text in circles/bubbles near line endpoints
- Match bubble text to nearby lines using proximity
- Store as: `{label: "A", orientation: "horizontal", line: LineString, bubbles: [(x,y)]}`

#### Step 2: Calculate Grid Intersections
**New Function**: `calculate_grid_intersections(horizontal_grids, vertical_grids)`

- For each horizontal grid line, find intersections with all vertical grid lines
- Store intersection points: `{grid_id: "A-1", x: float, y: float}`
- These become the "Ground Truth" coordinate system

#### Step 3: Map Bays
**New Function**: `map_bays(horizontal_grids, vertical_grids, dimensions)`

- Define bays as logical rectangles: "Bay A-B/1-2" (between Grid A and B, spanning Grid 1 to 2)
- Extract dimension text between grid lines (perimeter dimensions)
- Associate dimensions with bays:
  - Horizontal dimension "30'-0"" between Grid 1 and Grid 2 → Bay width
  - Vertical dimension "22'-4"" between Grid A and Grid B → Bay height
- Store: `{bay_id: "A-B/1-2", width_ft: 30.0, height_ft: 22.33, dimensions: [...]}`

### Phase B: Beam Connectivity (Hierarchical Snap Logic)

#### Step 4: Extract Beam Lines (Keep Existing)
**File**: `backend/pdf_engine.py`
**Function**: `extract_beam_lines(page)` (already exists, keep as-is)

- Continue detecting beam lines as we do now
- These lines indicate connectivity, NOT length

#### Step 5: Implement Hierarchical Snap Logic
**New Function**: `snap_beam_to_grids(beam_line, grid_intersections, grid_lines, other_beams, scale)`

**Tier 1 (Primary)**: Snap to Grid Intersections
- For each beam endpoint:
  - Check if within ~2 ft (scaled) of any grid intersection
  - If yes: Snap to that intersection
  - Result: Beam connects Grid A-1 to Grid B-2

**Tier 2 (Secondary)**: Snap to Grid Lines
- If not near intersection, check if within ~2 ft of a grid line
- If yes: Project endpoint perpendicularly onto grid line
  - For horizontal beam: Project onto vertical grid line
  - For vertical beam: Project onto horizontal grid line
- Result: Beam connects to Grid A (at some point along it)

**Tier 3 (Tertiary)**: Snap to Perpendicular Beams (Infill Beams)
- If not near grid lines, find nearest perpendicular beam
- For horizontal beam: Find nearest vertical beam (girder)
- For vertical beam: Find nearest horizontal beam (girder)
- Snap to that beam's centerline
- Result: Beam connects to Girder W27x84 (infill beam like W18x40)

**Returns**: `{start_snap: "grid-A-1" | "grid-A" | "beam-W27x84", end_snap: "...", snap_type: "primary" | "secondary" | "tertiary"}`

### Phase C: Length Calculation

#### Step 6: Calculate Beam Lengths Based on Snap Type
**New Function**: `calculate_beam_length(beam, snap_result, grid_intersections, grid_lines, bays, other_beams, scale)`

**Primary Beams** (snapped to grid intersections):
- Length = Distance(Grid A-1, Grid B-2) using grid intersection coordinates
- Example: Beam from Grid A-1 to Grid A-2 → Length = Bay width (30'-0")

**Secondary Beams** (snapped to grid lines):
- Length = Distance along grid line between two grid intersections
- Or: Use bay dimension if beam spans full bay

**Tertiary Beams** (Infill beams snapped to other beams):
- Length = Distance between supporting girders
- For horizontal infill: Distance between vertical girders (Grid A to Grid B) minus girder web widths
- For vertical infill: Distance between horizontal girders (Grid 1 to Grid 2) minus girder web widths
- Note: Center-to-center is acceptable for estimation

#### Step 7: Update detect_beams() Function
**File**: `backend/pdf_engine.py`
**Function**: `detect_beams()` (major refactor)

**New Flow**:
1. Extract grid lines and intersections (Phase A)
2. Map bays and associate dimensions (Phase A)
3. Extract beam lines (existing)
4. For each beam:
   - Snap endpoints using hierarchical logic (Phase B)
   - Calculate length based on snap type (Phase C)
   - Use bay dimensions when available (Bay Inheritance)
5. Return beams with accurate lengths

### Phase D: Text Item Extraction (Future Enhancement)

#### Step 8: Extract Special Items Without Lines
**New Function**: `extract_text_items(page)`

- Scan for keywords: "GUIDE RAIL", "DIVIDER", "LINTEL", "ELEVATOR"
- Extract location and label
- Add to quantities with flag: "Length: Verify in Field" or "Length: Floor-to-Floor Height"
- Don't try to measure non-existent lines

### Phase E: Verification & Testing

#### Step 9: Create Test Cases
**File**: `backend/test_grid_approach.py` (new)

**Test Case 1 (Primary Beam)**:
- Beam on Grid Line A, spanning Grid 1 to Grid 2
- Expected Length: 30'-0" (from perimeter dimension)
- Verify: Calculated length matches within ±0.1 ft

**Test Case 2 (Infill Beam)**:
- W18x40 beam in middle of bay (between Grid A and Grid B)
- Expected Length: ~22'-4" (Bay height minus girder webs)
- Verify: Calculated length matches within ±0.5 ft

**Test Case 3 (Beam 6 from UI)**:
- W36x135 beam (currently showing 38.1 ft)
- Expected Length: Should match reference BOM (~40.0 ft)
- Verify: Accuracy improvement

### Phase F: Output Formatting

#### Step 10: Format Output to Match Reference
**File**: `backend/pdf_engine.py`
**New Functions**: 
- `format_dimension(label)`: "W30x116" → "30X116"
- `format_length_feet_inches(length_ft)`: 40.0 → "40'-0""

## Files to Create/Modify

### New Files:
- `backend/extract_grids.py` - Grid line detection and intersection calculation
- `backend/snap_logic.py` - Hierarchical snap logic
- `backend/test_grid_approach.py` - Test cases for verification

### Modified Files:
- `backend/pdf_engine.py` - Major refactor of `detect_beams()` to use grid-based approach
- `frontend/src/types.ts` - Add fields for grid connectivity, snap type, bay_id
- `frontend/src/BeamCanvas.tsx` - Update to show grid lines and snap points (optional visualization)

## Implementation Order

1. **Phase A (Grid Detection)** - Build foundation first
2. **Phase B (Snap Logic)** - Implement hierarchical snapping
3. **Phase C (Length Calculation)** - Calculate accurate lengths
4. **Phase E (Testing)** - Verify with test cases
5. **Phase F (Formatting)** - Match reference output format
6. **Phase D (Text Items)** - Future enhancement

## Success Criteria

- Beam lengths within ±0.5 ft of reference BOM
- Primary beams (grid-to-grid) accurate to ±0.1 ft
- Infill beams (beam-to-beam) accurate to ±0.5 ft
- Bay inheritance working correctly
- Output format matches reference CSV

## Risk Mitigation

- **Risk**: Grid detection fails on some pages
  - **Mitigation**: Fallback to current pixel-based method with warning
- **Risk**: Infill beam detection too complex
  - **Mitigation**: Start with primary beams, add infill support incrementally
- **Risk**: Performance degradation
  - **Mitigation**: Cache grid data, optimize intersection calculations

## Next Steps

1. Review and approve this plan
2. Start with Phase A: Grid Detection
3. Test grid detection on page 6
4. Iterate and refine based on results

