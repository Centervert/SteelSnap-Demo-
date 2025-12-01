# Beam Detection Accuracy Analysis Report
**Generated:** Analysis of last detection run

## Executive Summary

### Detection Status
- **Total Beams Detected:** 138
- **Scale:** 0.111111 ft/pixel (from notation: "1/8" = 1'-0"") ✓ **CORRECT**
- **Grid-Based Approach:** ✓ **ENABLED**
  - 7 horizontal grids detected
  - 22 vertical grids detected
  - 140 grid intersections calculated
  - 126 bays mapped

### Accuracy Assessment

#### ✅ **Strengths:**
1. **Scale Detection:** Perfect - correctly identified scale from notation
2. **Grid Detection:** Successfully extracted grid system (7 horizontal, 22 vertical)
3. **Beam Detection:** All 138 beams detected with labels
4. **Grid-Based System:** Infrastructure is working

#### ⚠️ **Issues Identified:**

1. **Snap Type Distribution:**
   - **Primary (Grid Intersections):** 0 beams (0%)
   - **Secondary (Grid Lines):** 0 beams (0%)
   - **Tertiary (Beam-to-Beam):** ~136 beams (98.5%)
   - **None (Pixel-based):** ~2 beams (1.5%)

   **Problem:** Almost all beams are using the least accurate snap method (tertiary).

2. **Dimension Matching:**
   - **Auto-corrections Applied:** Only 2 beams (1.4%)
     - Beam 2: Corrected from 37.51ft → 40.00ft (Tier 3 sum)
     - Beam 11: Corrected from 16.13ft → 16.92ft (Tier 3 sum)
   - **No Nearby Dimensions Found:** Many beams show "⚠ No nearby dimensions found"
   - **Mismatched Dimensions:** When dimensions are found, they often don't match beam lengths

3. **Length Accuracy Issues:**
   - Most beams are using pixel-based measurements (via tertiary snap)
   - Example: Beam 3 (W30x99) detected at 31.59ft, but nearby dimension shows 40'-0" (6% difference)
   - Example: Beam 6 (W36x135) detected at 38.13ft, but reference suggests 39.9-40.6ft (4.5-6.2% short)

## Detailed Analysis

### Beam Length Statistics
- **Min Length:** 4.95 ft
- **Max Length:** 40.00 ft
- **Average Length:** 27.65 ft
- **Range:** Reasonable for structural beams

### Dimension Text Statistics
- **Total Dimensions Found:** 32
- **Min:** 1.00 ft
- **Max:** 40.00 ft
- **Average:** 15.34 ft

**Issue:** Only 32 dimensions found in entire PDF, but 138 beams detected. This suggests:
- Dimensions are sparse (only on perimeter)
- Most beams don't have nearby dimensions
- Dimension matching logic may be too restrictive

### Grid Snap Analysis

**Why Tertiary Snap is Dominant:**
1. **Grid Intersections Not Matching:** Beam endpoints are not close enough to grid intersections (within 2ft tolerance)
2. **Grid Lines Not Matching:** Beam endpoints are not close enough to grid lines
3. **Fallback to Tertiary:** System falls back to snapping to perpendicular beams

**Impact:**
- Tertiary snap still uses pixel measurements
- Only provides slight improvement over raw pixel measurement
- Doesn't leverage the grid system's accuracy potential

### Auto-Correction Analysis

**Tier 1 (Spanning Dimensions):** 0 beams
- **Reason:** `find_dimensions_spanning_beam()` likely finding 0 matches
- Dimensions are on perimeter, not spanning individual beams

**Tier 2 (Close Dimensions):** 0 beams
- **Reason:** Distance thresholds may be too strict
- Or dimension text is too far from beam centers

**Tier 3 (Sum of Dimensions):** 2 beams
- Only 2 beams had multiple nearby dimensions that could be summed
- This is a rare case

## Root Causes

### 1. Grid Snap Not Working
**Problem:** Beam endpoints are not snapping to grid intersections or grid lines.

**Possible Reasons:**
- Snap tolerance (2ft = ~18 pixels) may be too strict
- Beam endpoints may be intentionally offset from grid lines (daylight gaps)
- Grid detection may not be perfectly aligned with actual grid positions

**Solution Needed:**
- Increase snap tolerance for grid intersections
- Improve grid line detection accuracy
- Add logic to snap to nearest grid even if slightly offset

### 2. Dimension Matching Failing
**Problem:** `find_dimensions_spanning_beam()` returns 0 matches for most beams.

**Root Cause:** 
- Dimensions are on the **perimeter** of the plan, not on individual beams
- Current logic looks for dimensions directly on/spanning beams
- This is architecturally incorrect - dimensions show bay sizes, not beam lengths

**Solution Needed:**
- Use bay dimensions (already mapped!) instead of looking for beam-specific dimensions
- All beams in a bay should inherit the bay's dimension
- This is the correct architectural approach

### 3. Bay Dimensions Not Being Used
**Problem:** 126 bays were mapped, but beam lengths are not using bay dimensions.

**Why:**
- `calculate_beam_length_from_snap()` has logic for bay dimensions, but:
  - It only works for "secondary" snap type
  - Most beams are "tertiary" or "none"
  - Bay dimension logic may not be executing

**Solution Needed:**
- Always check bay dimensions for beams, regardless of snap type
- Use bay dimensions as primary source when beam is within a bay
- This should be the default for primary beams

## Recommendations

### Immediate Improvements (High Priority)

1. **Use Bay Dimensions for All Beams**
   - Check which bay each beam is in
   - Use bay width/height as beam length (based on orientation)
   - This should work for ~80% of primary beams

2. **Improve Grid Snap Tolerance**
   - Increase snap distance from 2ft to 3-4ft
   - Add logic to find nearest grid even if not within strict tolerance
   - Prioritize grid intersections over beam-to-beam

3. **Fix Dimension Spanning Logic**
   - Don't look for dimensions on beams (they're not there)
   - Use bay dimensions instead
   - Keep dimension matching only as validation/fallback

### Medium Priority

4. **Better Grid Detection**
   - Verify grid line positions are accurate
   - May need to refine grid extraction algorithm
   - Ensure grid intersections match actual column locations

5. **Enhanced Logging**
   - Log why each beam didn't snap to grid
   - Log which bay each beam is in
   - Log why bay dimensions weren't used

### Expected Improvements

**After Fixes:**
- **Primary Beams:** Should achieve ±0.1-0.5ft accuracy (using bay dimensions)
- **Grid Snap Success:** Should increase from 0% to 60-80% for primary beams
- **Auto-Correction:** Should increase from 1.4% to 80%+ for primary beams

## Conclusion

**Current State:**
- Infrastructure is good (grids detected, bays mapped)
- But the system is not leveraging this infrastructure effectively
- Most beams falling back to least accurate method (pixel measurement)

**Key Issue:**
The grid-based approach is **enabled but not being used effectively**. The bay dimensions are mapped but not being applied to beam lengths.

**Priority Fix:**
Use bay dimensions for beam lengths. This should immediately improve accuracy for 80%+ of primary beams.

