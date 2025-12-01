# Action Items - What Needs to Be Done

## Critical Issues to Fix

### 1. **Fix Bay Dimension Calculation** ⚠️ HIGH PRIORITY

**Problem:**
- All bay dimensions are showing **8.00ft** (clearly wrong)
- Should be ~30-40ft for most primary beams
- This prevents bay dimensions from being used (only 9.4% usage)

**Root Cause:**
- Bay dimensions are calculated from grid line coordinates
- Grid line positions may not accurately represent actual bay boundaries
- The calculation `width_px = abs(v2_x - v1_x)` is getting wrong values

**What Needs to Be Done:**
1. **Use Dimension Text Instead of Grid Coordinates**
   - Dimension text is already extracted (32 dimensions found)
   - Match dimension text to bays more accurately
   - Use dimension text as authoritative source for bay width/height
   - Only fall back to grid calculation if no dimension text found

2. **Improve Dimension-to-Bay Matching**
   - Current matching logic in `map_bays()` may be too loose
   - Need to match dimensions that actually span the bay perimeter
   - Horizontal dimensions should match bay widths
   - Vertical dimensions should match bay heights

3. **Validate Grid-Based Calculations**
   - If using grid coordinates, validate the result is reasonable (5-150ft)
   - Check if grid lines are actually at column locations
   - May need to refine grid detection algorithm

**Files to Modify:**
- `backend/pdf_engine.py` - `map_bays()` function (lines ~1131-1204)
- `backend/pdf_engine.py` - `calculate_beam_length_from_snap()` function (lines ~1363-1443)

**Expected Impact:**
- Bay dimension usage should increase from 9.4% to 60-80%
- Accuracy should improve significantly for primary beams

---

### 2. **Improve Grid Snap Success Rate** ⚠️ MEDIUM PRIORITY

**Problem:**
- 0% of beams snap to grid intersections (primary)
- 0% snap to grid lines (secondary)
- ~98% fall back to beam-to-beam snap (tertiary) - least accurate

**Root Cause:**
- Snap tolerance (2ft = ~18 pixels) may be too strict
- Beam endpoints may be intentionally offset from grid lines (daylight gaps)
- Grid line positions may not be perfectly aligned

**What Needs to Be Done:**
1. **Increase Snap Tolerance**
   - Current: 2ft (~18 pixels)
   - Try: 3-4ft (~27-36 pixels)
   - Or make it adaptive based on beam length

2. **Improve Grid Line Detection**
   - Verify grid lines are at actual column locations
   - May need to refine `extract_grid_lines()` algorithm
   - Check if grid labels are correctly matched to lines

3. **Add "Nearest Grid" Logic**
   - Even if not within strict tolerance, snap to nearest grid
   - Use grid snap if within reasonable distance (e.g., 5ft)
   - Prioritize grid intersections over beam-to-beam

**Files to Modify:**
- `backend/pdf_engine.py` - `snap_beam_to_grids()` function (lines ~1207-1360)
- `backend/pdf_engine.py` - `extract_grid_lines()` function (lines ~798-1085)

**Expected Impact:**
- Grid snap success should increase from 0% to 40-60%
- More beams will use accurate grid-based measurements

---

### 3. **Better Dimension Text Matching** ⚠️ MEDIUM PRIORITY

**Problem:**
- Only 32 dimension texts found for 138 beams
- Dimension matching finds few good matches
- Auto-correction only applied to 2 beams (1.4%)

**Root Cause:**
- Dimensions are on perimeter, not on individual beams
- Current logic looks for dimensions directly on beams (wrong approach)
- Need to use bay dimensions instead

**What Needs to Be Done:**
1. **Use Bay Dimensions for Auto-Correction**
   - Instead of looking for dimensions on each beam
   - Use the bay dimension that the beam is in
   - This is the correct architectural approach

2. **Improve Dimension Extraction**
   - May be missing some dimensions
   - Check if dimension text parsing is working correctly
   - Verify dimension regex patterns are catching all formats

3. **Better Dimension-to-Bay Association**
   - Match dimensions to bays more accurately
   - Use spatial relationships (dimensions near bay perimeter)
   - Handle dimensions that span multiple bays

**Files to Modify:**
- `backend/pdf_engine.py` - `map_bays()` function (dimension matching logic)
- `backend/pdf_engine.py` - Auto-correction logic in `detect_beams()` (lines ~1664-1808)

**Expected Impact:**
- Auto-correction rate should increase from 1.4% to 60-80%
- More beams will get accurate lengths from bay dimensions

---

## Implementation Priority

### Phase 1: Fix Bay Dimensions (Most Critical)
1. Modify `map_bays()` to use dimension text as primary source
2. Improve dimension-to-bay matching
3. Validate and test bay dimension accuracy

**Estimated Impact:** High - Should fix the 8.00ft issue and enable bay dimensions for most beams

### Phase 2: Improve Grid Snap
1. Increase snap tolerance
2. Add "nearest grid" logic
3. Validate grid line positions

**Estimated Impact:** Medium - Should increase grid snap success rate

### Phase 3: Enhance Auto-Correction
1. Use bay dimensions for auto-correction
2. Improve dimension extraction
3. Better dimension-to-bay association

**Estimated Impact:** Medium - Should increase auto-correction rate

---

## Quick Wins (Easy Fixes)

### 1. Increase Snap Tolerance
**Effort:** Low (5 minutes)
**File:** `backend/pdf_engine.py` line ~1219
**Change:** `SNAP_DISTANCE_FT = 2.0` → `SNAP_DISTANCE_FT = 4.0`

### 2. Relax Bay Dimension Validation
**Effort:** Low (5 minutes)
**File:** `backend/pdf_engine.py` line ~1395
**Change:** Make validation more lenient (currently 0.3x to 3.0x ratio)

### 3. Add Debug Logging
**Effort:** Low (10 minutes)
**File:** `backend/pdf_engine.py`
**Change:** Add logging to see why bay dimensions are being rejected

---

## Testing Checklist

After each fix, test:
- [ ] Bay dimensions are reasonable (not all 8.00ft)
- [ ] Bay dimension usage increases (>50% of beams)
- [ ] Grid snap success rate increases (>30% primary/secondary)
- [ ] Auto-correction rate increases (>50% of beams)
- [ ] Beam lengths are more accurate (compare to known good values)
- [ ] No regressions (still detects all 138 beams)

---

## Current Status Summary

| Component | Status | Usage | Issue |
|-----------|--------|-------|-------|
| Grid Detection | ✅ Working | 7H, 22V grids | - |
| Bay Mapping | ✅ Working | 126 bays | Dimensions wrong (8.00ft) |
| Bay Finding | ✅ Working | 100% | - |
| Bay Dimensions | ❌ Broken | 9.4% | All showing 8.00ft |
| Grid Snap | ⚠️ Partial | 0% primary | Tolerance too strict |
| Auto-Correction | ⚠️ Partial | 1.4% | Not using bay dimensions |

---

## Expected Outcomes After Fixes

### Before (Current):
- Bay dimension usage: 9.4%
- Grid snap success: 0%
- Auto-correction: 1.4%
- Accuracy: ~5-8% error (pixel-based)

### After (Target):
- Bay dimension usage: 60-80%
- Grid snap success: 40-60%
- Auto-correction: 60-80%
- Accuracy: ~1-2% error (bay-based)

---

## Notes

- The infrastructure is solid - grids are detected, bays are mapped
- The main issue is **bay dimension calculation** - fix this first
- Once bay dimensions are correct, most other issues will resolve
- Grid snap improvements are secondary but will help with accuracy

