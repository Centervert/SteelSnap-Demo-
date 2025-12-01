import fitz
import re
from shapely.geometry import LineString, Point
from math import atan2, degrees

PDF_PATH = "Input PDF Example - Advent - Structual Drawings.pdf"
# Match W-shape labels, including those with suffixes like -BF, -TF, etc.
W_REGEX = re.compile(r"W\d{1,2}x\d{1,3}(?:-[A-Z]+)?", re.IGNORECASE)

# Match dimension text like "32'-8"", "8'", "10'-6"", etc.
DIMENSION_REGEX = re.compile(r"(\d+)(?:[''])?(?:-)?(\d+)?(?:[''])?(?:\"|'')?", re.IGNORECASE)

# Default scale (will be calculated from dimensions if available)
FT_PER_PIXEL = 1.0 / 10.0

# PDF standard: 72 points per inch (unless UserUnit is specified)
PDF_POINTS_PER_INCH = 72.0


def parse_scale_notation(page):
    """
    Searches for scale notation (e.g., "SCALE: 1/8\" = 1'-0\"") and calculates 
    ft_per_pixel based on standard PDF resolution (72 points per inch).
    
    Returns (scale_value, notation_string) or (None, reason) if not found.
    """
    text = page.get_text("text")
    
    # Check for UserUnit (rare, but used for oversized drawings)
    # PyMuPDF doesn't expose this directly, but we can check page dimensions
    # For standard architectural drawings, UserUnit is 1.0 (default)
    user_unit = 1.0  # Default assumption
    
    # Regex to find scale patterns:
    # Matches: "SCALE: 1/8" = 1'-0"", "1/4" = 1'", "1" = 20'", etc.
    # Also handles: "N.T.S" (Not to Scale) and "AS NOTED"
    scale_patterns = [
        # Pattern 1: "SCALE: 1/8" = 1'-0"" or "SCALE 1/8" = 1'-0""
        # More specific: requires SCALE keyword and equals sign with feet marker
        # Handles both "1'" and "1'-0"" formats
        re.compile(r"SCALE:?\s*(\d+(?:/\d+)?)\"?\s*=\s*(\d+)'(?:-?\d+\"?)?", re.IGNORECASE),
        # Pattern 2: "1/8" = 1'-0"" (without SCALE prefix, but must have fraction or be near scale context)
        # This pattern is more restrictive to avoid matching dimension text
        # Handles both "1'" and "1'-0"" formats
        re.compile(r"(?:^|\s)(\d+(?:/\d+)?)\"?\s*=\s*(\d+)'(?:-?\d+\"?)?(?:\s|$)", re.IGNORECASE | re.MULTILINE),
    ]
    
    # Try each pattern first - don't skip scale detection just because "AS NOTED" appears
    # "AS NOTED" might be in a different context (e.g., "coordinate as noted")
    # Only skip if we explicitly find "NOT TO SCALE" or "N.T.S" near scale context
    
    # Try each pattern
    for pattern in scale_patterns:
        match = pattern.search(text)
        if match:
            paper_part_str = match.group(1)
            real_feet_str = match.group(2)
            
            try:
                # Parse fraction for paper inches (e.g., "1/8" -> 0.125)
                if "/" in paper_part_str:
                    num, den = map(float, paper_part_str.split("/"))
                    if den == 0:
                        continue
                    paper_inches = num / den
                else:
                    paper_inches = float(paper_part_str)
                
                real_feet = float(real_feet_str)
                
                if paper_inches <= 0 or real_feet <= 0:
                    continue
                
                # PDF coordinates are 72 points per inch (times UserUnit if present)
                # paper_pixels = paper_inches * 72 * user_unit
                # scale = real_feet / paper_pixels
                
                paper_pixels = paper_inches * PDF_POINTS_PER_INCH * user_unit
                scale = real_feet / paper_pixels
                
                # Validate scale is reasonable (between 0.001 and 1.0 ft/pixel)
                if 0.001 < scale < 1.0:
                    notation = match.group(0).strip()
                    return scale, notation
                else:
                    print(f"DEBUG: Calculated scale {scale:.6f} from '{match.group(0)}' seems unreasonable")
                    
            except (ValueError, ZeroDivisionError) as e:
                print(f"DEBUG: Error parsing scale '{match.group(0)}': {e}")
                continue
    
    # Only if no scale notation found, check for explicit "NOT TO SCALE" or "N.T.S"
    # (but not "AS NOTED" which might be in a different context)
    if re.search(r"N\.T\.S|NOT TO SCALE", text, re.IGNORECASE):
        return None, "N.T.S / Not To Scale"
    
    return None, "not found"


def parse_dimension_text(text):
    """
    Parse dimension text like "32'-8"" or "8'" into total feet.
    Returns None if not a valid dimension.
    """
    # Try to match patterns like "32'-8"", "8'", "10'-6"", etc.
    # Remove common non-numeric characters first
    clean_text = text.strip().replace("'", "").replace('"', "").replace("''", "")
    
    # Match patterns: "32-8" (32 feet 8 inches), "8" (8 feet), etc.
    match = re.match(r"(\d+)(?:-(\d+))?", clean_text)
    if match:
        feet = int(match.group(1))
        inches = int(match.group(2)) if match.group(2) else 0
        total_feet = feet + (inches / 12.0)
        return total_feet
    
    # Also try simple number patterns
    simple_match = re.match(r"^(\d+(?:\.\d+)?)$", clean_text)
    if simple_match:
        return float(simple_match.group(1))
    
    return None


def extract_dimension_texts(page):
    """
    Extract dimension text annotations from the PDF.
    Returns list of {text, x, y, feet} dicts.
    """
    dimensions = []
    text_dict = page.get_text("dict")
    
    for b in text_dict["blocks"]:
        for l in b.get("lines", []):
            for s in l.get("spans", []):
                text = s["text"].strip()
                # Look for dimension-like patterns
                if re.search(r"\d+['\"]", text) or re.search(r"\d+-\d+", text):
                    feet = parse_dimension_text(text)
                    if feet and feet > 0:
                        dimensions.append({
                            "text": text,
                            "x": s["origin"][0],
                            "y": s["origin"][1],
                            "feet": feet
                        })
    
    return dimensions


def extract_dimension_lines(page):
    """
    Extract dimension lines (thin lines, often with arrows).
    These are typically thinner than structural beams.
    """
    dimension_lines = []
    drawings = page.get_drawings()
    
    # Dimension lines are typically thinner than structural beams
    MAX_WIDTH = 0.25  # Thinner than beam MIN_WIDTH (0.3)
    MIN_LENGTH = 20.0  # Minimum length for a dimension line
    
    for d in drawings:
        width = d.get("width", 0) or 0
        
        # Dimension lines are thin
        if width > MAX_WIDTH:
            continue
        
        for item in d["items"]:
            if item[0] != "l":
                continue
            
            _, p1, p2, *_ = item
            x1, y1 = p1
            x2, y2 = p2
            
            dx = abs(x1 - x2)
            dy = abs(y1 - y2)
            
            # Dimension lines are typically horizontal or vertical
            if dx > 0 and dy > 0:
                angle_rad = atan2(dy, dx)
                angle_deg = degrees(angle_rad)
                # Filter out diagonal lines
                if not (0 <= angle_deg <= 17 or 73 <= angle_deg <= 90):
                    continue
            
            line = LineString([(x1, y1), (x2, y2)])
            if line.length >= MIN_LENGTH:
                dimension_lines.append(line)
    
    return dimension_lines


def calculate_scale_from_dimensions(page):
    """
    Calculate scale by matching dimension text to dimension lines.
    Returns FT_PER_PIXEL or None if no good match found.
    Optimized with early exits and limits.
    """
    dimensions = extract_dimension_texts(page)
    dim_lines = extract_dimension_lines(page)
    
    if not dimensions or not dim_lines:
        print(f"DEBUG: No dimensions found. Texts: {len(dimensions)}, Lines: {len(dim_lines)}")
        return None
    
    # Limit dimensions to check (take first 50 to avoid excessive processing)
    MAX_DIMENSIONS = 50
    dimensions_to_check = dimensions[:MAX_DIMENSIONS] if len(dimensions) > MAX_DIMENSIONS else dimensions
    if len(dimensions) > MAX_DIMENSIONS:
        print(f"DEBUG: Limiting dimension check to {MAX_DIMENSIONS} of {len(dimensions)} dimensions")
    
    # Limit dimension lines to check (take first 100)
    MAX_DIM_LINES = 100
    dim_lines_to_check = dim_lines[:MAX_DIM_LINES] if len(dim_lines) > MAX_DIM_LINES else dim_lines
    if len(dim_lines) > MAX_DIM_LINES:
        print(f"DEBUG: Limiting dimension line check to {MAX_DIM_LINES} of {len(dim_lines)} lines")
    
    # Try to match dimension text to nearby dimension lines
    matches = []
    SUFFICIENT_MATCHES = 10  # Early exit after finding this many matches
    
    for dim in dimensions_to_check:
        dim_point = Point(dim["x"], dim["y"])
        # Limit search to nearby lines only (spatial optimization)
        for line in dim_lines_to_check:
            # Quick distance check before expensive distance calculation
            line_coords = list(line.coords)
            if len(line_coords) < 2:
                continue
            
            # Rough bounding box check first
            line_min_x = min(line_coords[0][0], line_coords[-1][0])
            line_max_x = max(line_coords[0][0], line_coords[-1][0])
            line_min_y = min(line_coords[0][1], line_coords[-1][1])
            line_max_y = max(line_coords[0][1], line_coords[-1][1])
            
            # Quick bounding box check (expanded by 100 pixels)
            if not (line_min_x - 100 <= dim_point.x <= line_max_x + 100 and
                    line_min_y - 100 <= dim_point.y <= line_max_y + 100):
                continue
            
            # Check if dimension text is near the line
            dist = line.distance(dim_point)
            if dist < 100:  # Within 100 pixels
                pixel_length = line.length
                actual_feet = dim["feet"]
                if pixel_length > 0:
                    scale = actual_feet / pixel_length
                    matches.append({
                        "scale": scale,
                        "text": dim["text"],
                        "feet": actual_feet,
                        "pixels": pixel_length,
                        "distance": dist
                    })
                    
                    # Early exit if we have enough matches
                    if len(matches) >= SUFFICIENT_MATCHES:
                        print(f"DEBUG: Found {SUFFICIENT_MATCHES} matches, stopping early")
                        break
        
        # Early exit if we have enough matches
        if len(matches) >= SUFFICIENT_MATCHES:
            break
    
    if not matches:
        print("DEBUG: No dimension matches found")
        return None
    
    # Use the median scale to avoid outliers
    scales = sorted([m["scale"] for m in matches])
    median_scale = scales[len(scales) // 2]
    
    # Filter out unreasonable scales (should be between 0.01 and 0.1 feet per pixel typically)
    if 0.001 < median_scale < 1.0:
        print(f"DEBUG: Calculated scale: {median_scale:.6f} ft/pixel from {len(matches)} matches")
        print(f"DEBUG: Sample matches: {matches[:3]}")
        return median_scale
    else:
        print(f"DEBUG: Calculated scale {median_scale:.6f} seems unreasonable, using default")
        return None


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
    
    # Debug: print labels in bottom area (where canopy might be)
    page_rect = page.rect
    bottom_labels = [lbl for lbl in labels if lbl["y"] > page_rect.height - 300]
    if bottom_labels:
        print(f"DEBUG: Found {len(bottom_labels)} labels in bottom area: {[lbl['text'] for lbl in bottom_labels[:10]]}")
    
    return labels


def extract_beam_lines(page):
    lines = []
    drawings = page.get_drawings()
    
    # Get page dimensions to filter out border lines
    page_rect = page.rect
    page_width = page_rect.width
    page_height = page_rect.height
    BORDER_MARGIN = 50  # Pixels from edge to consider as border
    TITLE_BLOCK_RIGHT = page_width - 200  # Title block is typically on the right
    TITLE_BLOCK_BOTTOM = page_height - 100  # Title block is typically at bottom

    MIN_WIDTH = 0.3  # Lowered to catch thinner beams
    MIN_PIX_LEN = 30.0  # Lowered to catch shorter beams

    for d in drawings:
        width = d.get("width", 0) or 0

        for item in d["items"]:
            if item[0] != "l":
                continue

            _, p1, p2, *_ = item
            x1, y1 = p1
            x2, y2 = p2

            # Detect both vertical and horizontal beams
            # Filter out diagonal lines (X patterns in openings, etc.)
            dx = abs(x1 - x2)
            dy = abs(y1 - y2)
            
            # Calculate angle - we want lines that are mostly vertical or horizontal
            # Diagonal lines (like X patterns) should be filtered out
            if dx > 0 and dy > 0:
                angle = abs(dy / dx) if dx > 0 else 0
                # If angle is between 0.3 and 3.0, it's too diagonal (not vertical or horizontal enough)
                if 0.3 < angle < 3.0:
                    continue  # Skip diagonal lines (X patterns)
            
            is_vertical = dx < dy
            is_horizontal = dy < dx
            
            if not (is_vertical or is_horizontal) or width < MIN_WIDTH:
                continue
                
            line = LineString([(x1, y1), (x2, y2)])
            if line.length < MIN_PIX_LEN:
                continue
            
            # Filter out border lines (near page edges)
            min_x = min(x1, x2)
            max_x = max(x1, x2)
            min_y = min(y1, y2)
            max_y = max(y1, y2)
            
            # Skip if line is too close to page edges (likely a border)
            # But be more lenient - only filter if the ENTIRE line is in the border area
            # This allows beams that extend into the drawing area
            is_near_left_edge = min_x < BORDER_MARGIN and max_x < BORDER_MARGIN
            is_near_right_edge = min_x > page_width - BORDER_MARGIN and max_x > page_width - BORDER_MARGIN
            is_near_top_edge = min_y < BORDER_MARGIN and max_y < BORDER_MARGIN
            is_near_bottom_edge = min_y > page_height - BORDER_MARGIN and max_y > page_height - BORDER_MARGIN
            
            # Only skip if the entire line is in a border area
            if is_near_left_edge or is_near_right_edge or is_near_top_edge:
                continue
            
            # For bottom edge, be more selective - only filter if it's in the title block area
            # The canopy framing plan is at the bottom but not in the title block
            if is_near_bottom_edge:
                # Only skip if it's also in the title block area (right side)
                if max_x > TITLE_BLOCK_RIGHT:
                    continue
            
            # Filter out lines ONLY in title block area (right side, bottom)
            # Don't filter bottom center/left where canopy might be
            if max_x > TITLE_BLOCK_RIGHT and max_y > TITLE_BLOCK_BOTTOM:
                continue
            
            lines.append(line)

    return lines


def find_grid_intersections_from_dimensions(dimensions, dim_lines, is_horizontal):
    """
    Find potential grid intersection points from dimension lines.
    Returns a list of x or y coordinates (depending on orientation).
    """
    intersections = []
    
    for dim_line in dim_lines:
        coords = list(dim_line.coords)
        if len(coords) < 2:
            continue
        
        x1, y1 = coords[0]
        x2, y2 = coords[-1]
        dim_is_horizontal = abs(y2 - y1) < abs(x2 - x1)
        
        # Only consider dimension lines perpendicular to beam orientation
        if dim_is_horizontal == is_horizontal:
            continue
        
        # For horizontal beams, we want vertical dimension lines (their x-coordinates)
        # For vertical beams, we want horizontal dimension lines (their y-coordinates)
        if is_horizontal:
            # Vertical dimension line - use its x-coordinate
            x_center = (x1 + x2) / 2
            intersections.append(x_center)
        else:
            # Horizontal dimension line - use its y-coordinate
            y_center = (y1 + y2) / 2
            intersections.append(y_center)
    
    return sorted(set(intersections))


def refine_beam_with_dimensions(line, label_point, dimensions, dim_lines, scale):
    """
    Try to refine beam by finding nearby dimension lines that indicate grid intersections.
    Returns refined line or original if no good match.
    """
    from shapely.geometry import Point, LineString
    
    line_coords = list(line.coords)
    if len(line_coords) < 2:
        return line
    
    x1, y1 = line_coords[0]
    x2, y2 = line_coords[-1]
    current_length_px = line.length
    current_length_ft = current_length_px * scale
    
    # Determine if beam is horizontal or vertical
    is_horizontal = abs(y2 - y1) < abs(x2 - x1)
    
    # Find grid intersections from dimension lines
    grid_points = find_grid_intersections_from_dimensions(dimensions, dim_lines, is_horizontal)
    
    if not grid_points:
        return line
    
    # Find the grid points that the beam line passes through or near
    if is_horizontal:
        beam_min = min(x1, x2)
        beam_max = max(x1, x2)
        # Find grid points within the beam span
        relevant_grids = [g for g in grid_points if beam_min <= g <= beam_max]
        
        # If we have grid points, we could potentially trim the beam to start/end at grids
        # But be conservative - only if we're confident
        if len(relevant_grids) >= 2:
            # Beam spans multiple grid sections
            # For now, keep original - the detected length might be correct
            pass
        elif len(relevant_grids) == 1:
            # Beam is near one grid point - might want to snap to it
            # But this is risky without more context
            pass
    else:
        beam_min = min(y1, y2)
        beam_max = max(y1, y2)
        relevant_grids = [g for g in grid_points if beam_min <= g <= beam_max]
        
        if len(relevant_grids) >= 2:
            pass
        elif len(relevant_grids) == 1:
            pass
    
    # For now, return original - we need more testing before aggressively trimming
    return line


def find_dimensions_spanning_beam(beam_line, beam_coords, dimensions, dim_lines, is_horizontal, scale):
    """
    Find dimensions that actually span the beam (more accurate than center distance).
    Checks if dimension lines intersect or span the beam's endpoints.
    Optimized with early exits and limits.
    
    Args:
        beam_line: LineString of the beam
        beam_coords: Tuple of ((x1, y1), (x2, y2)) for the beam
        dimensions: List of dimension dicts with 'x', 'y', 'feet', 'text'
        dim_lines: List of LineString dimension lines
        is_horizontal: Boolean indicating if beam is horizontal
        scale: Scale factor (ft/pixel)
    
    Returns:
        List of (dimension, dim_line, confidence_score) tuples, sorted by confidence (highest first)
    """
    from shapely.geometry import Point
    
    x1, y1 = beam_coords[0]
    x2, y2 = beam_coords[1]
    beam_min_x = min(x1, x2)
    beam_max_x = max(x1, x2)
    beam_min_y = min(y1, y2)
    beam_max_y = max(y1, y2)
    beam_center = Point((x1 + x2) / 2, (y1 + y2) / 2)
    beam_length_px = beam_line.length
    beam_length_ft = beam_length_px * scale
    
    # Limit dimensions to check (take first 30 closest to beam center)
    MAX_DIMENSIONS = 30
    if len(dimensions) > MAX_DIMENSIONS:
        # Sort by distance to beam center and take closest
        dims_with_dist = []
        for dim in dimensions:
            if "feet" not in dim:
                continue
            dim_point = Point(dim["x"], dim["y"])
            dist = beam_center.distance(dim_point)
            dims_with_dist.append((dim, dist))
        dims_with_dist.sort(key=lambda x: x[1])
        dimensions_to_check = [d[0] for d in dims_with_dist[:MAX_DIMENSIONS]]
    else:
        dimensions_to_check = [d for d in dimensions if "feet" in d]
    
    # Limit dimension lines to check (take first 50)
    MAX_DIM_LINES = 50
    dim_lines_to_check = dim_lines[:MAX_DIM_LINES] if len(dim_lines) > MAX_DIM_LINES else dim_lines
    
    matches = []
    
    # For each dimension, try to find associated dimension line
    for dim in dimensions_to_check:
        if "feet" not in dim:
            continue
        
        dim_point = Point(dim["x"], dim["y"])
        dim_feet = dim["feet"]
        
        # Quick check: skip dimensions that are too far from beam or length mismatch is too large
        center_dist = beam_center.distance(dim_point)
        if center_dist > 300:  # Skip dimensions more than 300 pixels away
            continue
        
        # Quick length check: skip if dimension length is very different from beam length
        length_diff_pct = abs(beam_length_ft - dim_feet) / dim_feet * 100 if dim_feet > 0 else 100
        if length_diff_pct > 50:  # Skip if more than 50% difference
            continue
        
        # Find dimension lines near this dimension text
        best_dim_line = None
        best_line_dist = float('inf')
        spans_beam = False
        perpendicular_dist = float('inf')
        
        # Limit search to nearby dimension lines only
        for dim_line in dim_lines_to_check:
            dim_coords = list(dim_line.coords)
            if len(dim_coords) < 2:
                continue
            
            dx1, dy1 = dim_coords[0]
            dx2, dy2 = dim_coords[-1]
            dim_is_horizontal = abs(dy2 - dy1) < abs(dx2 - dx1)
            
            # Dimension line must be perpendicular to beam
            if dim_is_horizontal == is_horizontal:
                continue
            
            # Quick bounding box check before expensive distance calculation
            dim_line_min_x = min(dx1, dx2)
            dim_line_max_x = max(dx1, dx2)
            dim_line_min_y = min(dy1, dy2)
            dim_line_max_y = max(dy1, dy2)
            
            # Skip if dimension point is clearly far from line bounding box
            if not (dim_line_min_x - 150 <= dim_point.x <= dim_line_max_x + 150 and
                    dim_line_min_y - 150 <= dim_point.y <= dim_line_max_y + 150):
                continue
            
            # Check if dimension text is near this dimension line
            line_dist = dim_line.distance(dim_point)
            if line_dist < best_line_dist and line_dist < 150:  # Dimension text should be near its line
                best_line_dist = line_dist
                best_dim_line = dim_line
                
                # Early exit if we found a very close match that spans the beam
                if best_line_dist < 20:  # Very close match
                    # Check if it spans (quick check)
                    if is_horizontal:
                        dim_x = (dx1 + dx2) / 2
                        if beam_min_x <= dim_x <= beam_max_x:
                            spans_beam = True
                            # We found a good match, can break early
                            break
                    else:
                        dim_y = (dy1 + dy2) / 2
                        if beam_min_y <= dim_y <= beam_max_y:
                            spans_beam = True
                            break
                
                # Check if dimension line spans the beam
                if is_horizontal:
                    # Beam is horizontal, dimension line should be vertical
                    dim_x = (dx1 + dx2) / 2
                    dim_y_min = min(dy1, dy2)
                    dim_y_max = max(dy1, dy2)
                    beam_y = (y1 + y2) / 2
                    
                    # Check if dimension line is perpendicular to beam and spans it
                    if (beam_min_x <= dim_x <= beam_max_x and
                        dim_y_min <= beam_y <= dim_y_max):
                        spans_beam = True
                        perpendicular_dist = abs(beam_y - (dim_y_min + dim_y_max) / 2)
                else:
                    # Beam is vertical, dimension line should be horizontal
                    dim_y = (dy1 + dy2) / 2
                    dim_x_min = min(dx1, dx2)
                    dim_x_max = max(dx1, dx2)
                    beam_x = (x1 + x2) / 2
                    
                    # Check if dimension line is perpendicular to beam and spans it
                    if (beam_min_y <= dim_y <= beam_max_y and
                        dim_x_min <= beam_x <= dim_x_max):
                        spans_beam = True
                        perpendicular_dist = abs(beam_x - (dim_x_min + dim_x_max) / 2)
        
        # Calculate confidence score
        # Base score from percentage difference
        length_diff = abs(beam_length_ft - dim_feet)
        length_diff_percent = (length_diff / dim_feet * 100) if dim_feet > 0 else 100
        pct_score = max(0, 1.0 - (length_diff_percent / 20.0))  # 0% diff = 1.0, 20% diff = 0.0
        
        # Distance score (closer is better)
        center_dist = beam_center.distance(dim_point)
        dist_score = max(0, 1.0 - (center_dist / 200.0))  # 0px = 1.0, 200px = 0.0
        
        # Spanning bonus (major boost if dimension line spans beam)
        span_bonus = 0.5 if spans_beam else 0.0
        
        # Perpendicular distance score (if spanning)
        perp_score = 0.0
        if spans_beam and perpendicular_dist < float('inf'):
            perp_score = max(0, 1.0 - (perpendicular_dist / 50.0))  # 0px = 1.0, 50px = 0.0
        
        # Combined confidence score (weighted)
        confidence = (
            pct_score * 0.3 +      # 30% weight on percentage match
            dist_score * 0.2 +     # 20% weight on center distance
            span_bonus +           # 50% bonus if spanning (major factor)
            perp_score * 0.2       # 20% weight on perpendicular alignment (if spanning)
        )
        
        # Only include if confidence is reasonable
        if confidence > 0.3 or spans_beam:  # Lower threshold if spanning
            matches.append({
                'dimension': dim,
                'dim_line': best_dim_line,
                'confidence': confidence,
                'spans_beam': spans_beam,
                'center_dist': center_dist,
                'length_diff_pct': length_diff_percent,
                'perpendicular_dist': perpendicular_dist if spans_beam else None
            })
    
    # Sort by confidence (highest first)
    matches.sort(key=lambda x: x['confidence'], reverse=True)
    
    # Return as tuples for compatibility
    return [(m['dimension'], m['dim_line'], m['confidence']) for m in matches]


def attach_labels(lines, labels, max_dist=60):
    beams = []
    used_lines = set()  # Track which lines have been used
    
    # Try to match each label to nearby lines
    for lbl in labels:
        p = Point(lbl["x"], lbl["y"])
        matching_lines = []
        
        # Find all lines within max_dist of this label
        for i, ln in enumerate(lines):
            if i in used_lines:
                continue
            d = ln.distance(p)
            if d < max_dist:
                matching_lines.append((i, ln, d))
        
        # Sort by distance - closest first
        matching_lines.sort(key=lambda x: x[2])
        
        # Extract base label (remove suffix like -BF)
        base_label = lbl["text"].split("-")[0] if "-" in lbl["text"] else lbl["text"]
        
        # Only attach to the closest line(s) that are actually part of the beam
        # For each matching line, check if the label is actually on/near the line
        best_matches = []
        for line_idx, line, dist in matching_lines:
            # Check if label is actually on the line (not just near it)
            # Project point onto line and check distance
            line_coords = list(line.coords)
            if len(line_coords) >= 2:
                # Calculate perpendicular distance from label to line
                x1, y1 = line_coords[0]
                x2, y2 = line_coords[-1]
                px, py = p.x, p.y
                
                # Vector from line start to end
                dx = x2 - x1
                dy = y2 - y1
                line_len_sq = dx*dx + dy*dy
                
                if line_len_sq > 0:
                    # Determine if line is horizontal or vertical
                    is_horizontal_line = abs(dy) < abs(dx)
                    is_vertical_line = abs(dx) < abs(dy)
                    
                    # Project point onto line
                    t = max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / line_len_sq))
                    proj_x = x1 + t * dx
                    proj_y = y1 + t * dy
                    perp_dist = ((px - proj_x)**2 + (py - proj_y)**2)**0.5
                    
                    # Check if projection is within the line segment (not beyond endpoints)
                    if 0 <= t <= 1:
                        # Label projects onto the line segment - use perpendicular distance
                        effective_dist = perp_dist
                    else:
                        # Label is beyond line endpoints - use distance to nearest endpoint
                        dist_to_start = ((px - x1)**2 + (py - y1)**2)**0.5
                        dist_to_end = ((px - x2)**2 + (py - y2)**2)**0.5
                        effective_dist = min(dist_to_start, dist_to_end)
                    
                    # Prefer lines that match the label's expected orientation
                    # For horizontal beams, labels are usually above/below (vertical offset)
                    # For vertical beams, labels are usually left/right (horizontal offset)
                    orientation_bonus = 0
                    if is_horizontal_line:
                        # Horizontal line - prefer if label has small vertical offset
                        vertical_offset = abs(py - (y1 + y2) / 2)
                        if vertical_offset < max_dist * 0.8:
                            orientation_bonus = -10  # Bonus for good match
                    elif is_vertical_line:
                        # Vertical line - prefer if label has small horizontal offset
                        horizontal_offset = abs(px - (x1 + x2) / 2)
                        if horizontal_offset < max_dist * 0.8:
                            orientation_bonus = -10  # Bonus for good match
                    
                    # More lenient: accept if perpendicular distance OR endpoint distance is reasonable
                    if effective_dist < max_dist:
                        # Use effective_dist + orientation_bonus for sorting (lower is better)
                        best_matches.append((line_idx, line, dist, effective_dist + orientation_bonus))
        
        # Sort by effective distance (most accurate match)
        best_matches.sort(key=lambda x: x[3])
        
        # Attach to the best match(es) - but limit to avoid duplicates
        # Only take the closest match unless there are clearly multiple distinct beams
        for line_idx, line, dist, effective_dist in best_matches[:1]:  # Only take the best match per label
            # Optionally trim the line to be centered around the label position
            # This can help if lines extend beyond where the label indicates the beam should be
            trimmed_line = line
            line_coords = list(line.coords)
            if len(line_coords) >= 2:
                x1, y1 = line_coords[0]
                x2, y2 = line_coords[-1]
                px, py = p.x, p.y
                
                # Calculate projection of label onto line
                dx = x2 - x1
                dy = y2 - y1
                line_len_sq = dx*dx + dy*dy
                
                if line_len_sq > 0:
                    t = max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / line_len_sq))
                    # If label is near the center, use the full line
                    # If label is near an endpoint, we might want to trim, but for now use full line
                    # The line length should match what's actually drawn
                    trimmed_line = line
            
            beams.append({
                "label": base_label,
                "line": trimmed_line
            })
            used_lines.add(line_idx)
    
    return beams


# ============================================================================
# GRID-BASED TOPOLOGY FUNCTIONS
# ============================================================================

def extract_grid_lines(page):
    """
    Extract grid lines from PDF page.
    Grid lines are long dashed lines that span the page with bubble terminators.
    
    Returns:
        horizontal_grids: List of {label, line: LineString, bubbles: [(x,y)]}
        vertical_grids: List of {label, line: LineString, bubbles: [(x,y)]}
    """
    import time
    start_time = time.time()
    
    page_rect = page.rect
    page_width = page_rect.width
    page_height = page_rect.height
    
    # Grid lines must span at least 40% of page dimension
    MIN_SPAN_RATIO = 0.4
    MIN_HORIZONTAL_SPAN = page_width * MIN_SPAN_RATIO
    MIN_VERTICAL_SPAN = page_height * MIN_SPAN_RATIO
    
    # Grid lines are typically dashed (thin, multiple segments)
    # They're thinner than structural beams but we'll look for long lines
    MAX_WIDTH = 0.5  # Grid lines can be slightly thicker than dimension lines
    
    horizontal_grids = []
    vertical_grids = []
    
    # Extract all text to find grid labels (bubbles)
    text_dict = page.get_text("dict")
    grid_labels = []  # {text, x, y, is_number, is_letter}
    
    # Grid labels are typically single characters/numbers in circles
    # Numbers: 1, 2, 3, etc. (vertical grids)
    # Letters: A, B, C, etc. (horizontal grids)
    GRID_NUMBER_REGEX = re.compile(r'^\d+$')
    GRID_LETTER_REGEX = re.compile(r'^[A-Z]$', re.IGNORECASE)
    
    for b in text_dict["blocks"]:
        for l in b.get("lines", []):
            for s in l.get("spans", []):
                text = s["text"].strip()
                # Check if it's a grid label (single number or letter)
                if GRID_NUMBER_REGEX.match(text) or GRID_LETTER_REGEX.match(text):
                    grid_labels.append({
                        "text": text.upper(),
                        "x": s["origin"][0],
                        "y": s["origin"][1],
                        "is_number": GRID_NUMBER_REGEX.match(text) is not None,
                        "is_letter": GRID_LETTER_REGEX.match(text) is not None
                    })
    
    print(f"[GRID] Found {len(grid_labels)} potential grid labels")
    
    # Extract all lines from drawings
    drawings = page.get_drawings()
    all_lines = []
    
    for d in drawings:
        width = d.get("width", 0) or 0
        if width > MAX_WIDTH:
            continue
        
        for item in d["items"]:
            if item[0] != "l":
                continue
            
            _, p1, p2, *_ = item
            x1, y1 = p1
            x2, y2 = p2
            
            dx = abs(x1 - x2)
            dy = abs(y2 - y1)
            
            # Grid lines are strictly horizontal or vertical
            if dx > 0 and dy > 0:
                # Check if it's close to horizontal or vertical
                if dx > 0:
                    angle = abs(dy / dx)
                    if angle > 0.1:  # Not horizontal enough
                        continue
                if dy > 0:
                    angle = abs(dx / dy)
                    if angle > 0.1:  # Not vertical enough
                        continue
            
            line = LineString([(x1, y1), (x2, y2)])
            all_lines.append({
                "line": line,
                "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                "width": width
            })
    
    print(f"[GRID] Found {len(all_lines)} candidate lines")
    
    # Group nearby parallel lines into "grid line groups" (handles dashed lines)
    # Grid lines are often dashed, so we need to combine multiple segments
    PARALLEL_TOLERANCE = 5.0  # pixels - lines within this distance are considered parallel
    EXTEND_DISTANCE = 20.0  # pixels - extend line segments to find connections
    
    def group_parallel_lines(lines, is_horizontal):
        """Group parallel lines that are close together (dashed grid lines)"""
        groups = []
        used = set()
        
        for i, line_info in enumerate(lines):
            if i in used:
                continue
            
            line = line_info["line"]
            group = [line_info]
            used.add(i)
            
            # Find other lines that are parallel and close
            for j, other_info in enumerate(lines):
                if j in used or j == i:
                    continue
                
                other_line = other_info["line"]
                
                # Check if parallel
                if is_horizontal:
                    # Both should be horizontal (similar Y coordinates)
                    y1 = line.coords[0][1]
                    y2 = other_line.coords[0][1]
                    if abs(y1 - y2) < PARALLEL_TOLERANCE:
                        # Check if they overlap or are close in X
                        x1_min = min(line.coords[0][0], line.coords[-1][0])
                        x1_max = max(line.coords[0][0], line.coords[-1][0])
                        x2_min = min(other_line.coords[0][0], other_line.coords[-1][0])
                        x2_max = max(other_line.coords[0][0], other_line.coords[-1][0])
                        
                        # If they overlap or are close, add to group
                        if (x1_min <= x2_max + EXTEND_DISTANCE and x2_min <= x1_max + EXTEND_DISTANCE):
                            group.append(other_info)
                            used.add(j)
                else:
                    # Both should be vertical (similar X coordinates)
                    x1 = line.coords[0][0]
                    x2 = other_line.coords[0][0]
                    if abs(x1 - x2) < PARALLEL_TOLERANCE:
                        # Check if they overlap or are close in Y
                        y1_min = min(line.coords[0][1], line.coords[-1][1])
                        y1_max = max(line.coords[0][1], line.coords[-1][1])
                        y2_min = min(other_line.coords[0][1], other_line.coords[-1][1])
                        y2_max = max(other_line.coords[0][1], other_line.coords[-1][1])
                        
                        if (y1_min <= y2_max + EXTEND_DISTANCE and y2_min <= y1_max + EXTEND_DISTANCE):
                            group.append(other_info)
                            used.add(j)
            
            if group:
                groups.append(group)
        
        return groups
    
    # Separate horizontal and vertical lines
    horizontal_lines = []
    vertical_lines = []
    
    for line_info in all_lines:
        is_h = abs(line_info["y2"] - line_info["y1"]) < abs(line_info["x2"] - line_info["x1"])
        if is_h:
            horizontal_lines.append(line_info)
        else:
            vertical_lines.append(line_info)
    
    # Group parallel lines (dashed grids)
    h_groups = group_parallel_lines(horizontal_lines, True)
    v_groups = group_parallel_lines(vertical_lines, False)
    
    # Create combined lines from groups
    def create_combined_line(group):
        """Create a single LineString from a group of parallel lines"""
        all_coords = []
        for line_info in group:
            line = line_info["line"]
            all_coords.extend(list(line.coords))
        
        if not all_coords:
            return None
        
        # Find min/max to create spanning line
        if abs(all_coords[0][1] - all_coords[-1][1]) < abs(all_coords[0][0] - all_coords[-1][0]):
            # Horizontal line - use min/max X, average Y
            xs = [c[0] for c in all_coords]
            ys = [c[1] for c in all_coords]
            return LineString([(min(xs), sum(ys)/len(ys)), (max(xs), sum(ys)/len(ys))])
        else:
            # Vertical line - use average X, min/max Y
            xs = [c[0] for c in all_coords]
            ys = [c[1] for c in all_coords]
            return LineString([(sum(xs)/len(xs), min(ys)), (sum(xs)/len(xs), max(ys))])
    
    combined_h_lines = []
    for group in h_groups:
        combined = create_combined_line(group)
        if combined and combined.length >= MIN_HORIZONTAL_SPAN:
            combined_h_lines.append({
                "line": combined,
                "x1": combined.coords[0][0],
                "y1": combined.coords[0][1],
                "x2": combined.coords[-1][0],
                "y2": combined.coords[-1][1]
            })
    
    combined_v_lines = []
    for group in v_groups:
        combined = create_combined_line(group)
        if combined and combined.length >= MIN_VERTICAL_SPAN:
            combined_v_lines.append({
                "line": combined,
                "x1": combined.coords[0][0],
                "y1": combined.coords[0][1],
                "x2": combined.coords[-1][0],
                "y2": combined.coords[-1][1]
            })
    
    print(f"[GRID] After grouping: {len(combined_h_lines)} horizontal, {len(combined_v_lines)} vertical combined lines")
    
    # Match grid labels to combined lines
    LABEL_MATCH_DISTANCE = 150  # Increased from 100 to 150 pixels
    
    for label in grid_labels:
        label_point = Point(label["x"], label["y"])
        best_match = None
        best_dist = LABEL_MATCH_DISTANCE
        best_is_horizontal = None
        
        # Check horizontal lines
        for line_info in combined_h_lines:
            line = line_info["line"]
            # Check distance to line (not just endpoints)
            dist = line.distance(label_point)
            if dist < best_dist:
                best_dist = dist
                best_match = line_info
                best_is_horizontal = True
        
        # Check vertical lines
        for line_info in combined_v_lines:
            line = line_info["line"]
            dist = line.distance(label_point)
            if dist < best_dist:
                best_dist = dist
                best_match = line_info
                best_is_horizontal = False
        
        if best_match:
            line_length = best_match["line"].length
            if best_is_horizontal and line_length >= MIN_HORIZONTAL_SPAN:
                horizontal_grids.append({
                    "label": label["text"],
                    "line": best_match["line"],
                    "bubbles": [(label["x"], label["y"])]
                })
            elif not best_is_horizontal and line_length >= MIN_VERTICAL_SPAN:
                vertical_grids.append({
                    "label": label["text"],
                    "line": best_match["line"],
                    "bubbles": [(label["x"], label["y"])]
                })
    
    # Remove duplicates (same label might match multiple times)
    def deduplicate_grids(grids):
        seen = {}
        for grid in grids:
            label = grid["label"]
            if label not in seen:
                seen[label] = grid
            else:
                # Keep the one with more bubbles or longer line
                if len(grid["bubbles"]) > len(seen[label]["bubbles"]) or \
                   grid["line"].length > seen[label]["line"].length:
                    seen[label] = grid
        return list(seen.values())
    
    horizontal_grids = deduplicate_grids(horizontal_grids)
    vertical_grids = deduplicate_grids(vertical_grids)
    
    # Sort grids by position
    horizontal_grids.sort(key=lambda g: g["line"].coords[0][1])  # Sort by Y
    vertical_grids.sort(key=lambda g: g["line"].coords[0][0])  # Sort by X
    
    elapsed = time.time() - start_time
    print(f"[GRID] Extracted {len(horizontal_grids)} horizontal grids and {len(vertical_grids)} vertical grids in {elapsed:.2f}s")
    
    return horizontal_grids, vertical_grids


def calculate_grid_intersections(horizontal_grids, vertical_grids):
    """
    Calculate intersection points where horizontal and vertical grid lines cross.
    
    Returns:
        intersections: Dict with keys like "A-1", "A-2", "B-1", etc.
                      Values are {x, y, horizontal_label, vertical_label}
    """
    intersections = {}
    
    for h_grid in horizontal_grids:
        h_label = h_grid["label"]
        h_line = h_grid["line"]
        
        for v_grid in vertical_grids:
            v_label = v_grid["label"]
            v_line = v_grid["line"]
            
            # Calculate intersection point
            # Horizontal line: y = constant
            # Vertical line: x = constant
            h_y = h_line.coords[0][1]  # Y coordinate of horizontal line
            v_x = v_line.coords[0][0]  # X coordinate of vertical line
            
            # Check if lines actually intersect (within line segments)
            h_x_min = min(h_line.coords[0][0], h_line.coords[-1][0])
            h_x_max = max(h_line.coords[0][0], h_line.coords[-1][0])
            v_y_min = min(v_line.coords[0][1], v_line.coords[-1][1])
            v_y_max = max(v_line.coords[0][1], v_line.coords[-1][1])
            
            if h_x_min <= v_x <= h_x_max and v_y_min <= h_y <= v_y_max:
                intersection_id = f"{h_label}-{v_label}"
                intersections[intersection_id] = {
                    "x": v_x,
                    "y": h_y,
                    "horizontal_label": h_label,
                    "vertical_label": v_label
                }
    
    print(f"[GRID] Calculated {len(intersections)} grid intersections")
    return intersections


def map_bays(horizontal_grids, vertical_grids, dimensions, scale):
    """
    Map bays (rectangles between grids) and associate perimeter dimensions.
    
    Returns:
        bays: Dict with keys like "A-B/1-2" (between Grid A-B, spanning Grid 1-2)
              Values are {width_ft, height_ft, dimensions: [...]}
    """
    bays = {}
    
    # Sort grids
    h_sorted = sorted(horizontal_grids, key=lambda g: g["line"].coords[0][1])
    v_sorted = sorted(vertical_grids, key=lambda g: g["line"].coords[0][0])
    
    # Create bays between adjacent grids
    for i in range(len(h_sorted) - 1):
        h1 = h_sorted[i]
        h2 = h_sorted[i + 1]
        h1_label = h1["label"]
        h2_label = h2["label"]
        
        for j in range(len(v_sorted) - 1):
            v1 = v_sorted[j]
            v2 = v_sorted[j + 1]
            v1_label = v1["label"]
            v2_label = v2["label"]
            
            bay_id = f"{h1_label}-{h2_label}/{v1_label}-{v2_label}"
            
            # Calculate bay dimensions in pixels
            h1_y = h1["line"].coords[0][1]
            h2_y = h2["line"].coords[0][1]
            v1_x = v1["line"].coords[0][0]
            v2_x = v2["line"].coords[0][0]
            
            width_px = abs(v2_x - v1_x)
            height_px = abs(h2_y - h1_y)
            
            width_ft = width_px * scale
            height_ft = height_px * scale
            
            # Find dimensions near this bay (perimeter dimensions)
            bay_center_x = (v1_x + v2_x) / 2
            bay_center_y = (h1_y + h2_y) / 2
            
            bay_dimensions = []
            width_dimensions = []  # Dimensions for bay width
            height_dimensions = []  # Dimensions for bay height
            
            for dim in dimensions:
                dim_point = Point(dim["x"], dim["y"])
                # Check if dimension is on the perimeter of this bay
                # Horizontal dimensions (width) should be between horizontal grids
                # Vertical dimensions (height) should be between vertical grids
                
                # Check if it's a horizontal dimension (for width)
                if abs(dim_point.y - bay_center_y) < 200:  # Near horizontal center
                    if v1_x - 50 < dim_point.x < v2_x + 50:  # Between vertical grids
                        bay_dimensions.append(dim)
                        width_dimensions.append(dim)
                
                # Check if it's a vertical dimension (for height)
                if abs(dim_point.x - bay_center_x) < 200:  # Near vertical center
                    if h1_y - 50 < dim_point.y < h2_y + 50:  # Between horizontal grids
                        bay_dimensions.append(dim)
                        height_dimensions.append(dim)
            
            # Use pixel calculation from grid coordinates
            # Grid coordinates should be accurate - the issue was likely in how we were using them
            # Validate: bay dimensions should be reasonable (5-150 ft typically)
            final_width_ft = width_ft
            final_height_ft = height_ft
            
            # If calculated dimensions are unreasonable, try to use dimension text
            if width_ft > 150 or width_ft < 5:
                if width_dimensions:
                    width_values = [d["feet"] for d in width_dimensions if "feet" in d and 5 <= d["feet"] <= 150]
                    if width_values:
                        width_values.sort()
                        final_width_ft = width_values[len(width_values) // 2]
            
            if height_ft > 150 or height_ft < 5:
                if height_dimensions:
                    height_values = [d["feet"] for d in height_dimensions if "feet" in d and 5 <= d["feet"] <= 150]
                    if height_values:
                        height_values.sort()
                        final_height_ft = height_values[len(height_values) // 2]
            
            bays[bay_id] = {
                "width_ft": final_width_ft,
                "height_ft": final_height_ft,
                "width_px": width_px,
                "height_px": height_px,
                "dimensions": bay_dimensions,
                "width_dimensions": width_dimensions,
                "height_dimensions": height_dimensions,
                "horizontal_grids": (h1_label, h2_label),
                "vertical_grids": (v1_label, v2_label)
            }
    
    print(f"[BAY] Mapped {len(bays)} bays")
    return bays


def snap_beam_to_grids(beam_line, grid_intersections, horizontal_grids, vertical_grids, other_beams, scale):
    """
    Hierarchical snap logic for beam endpoints.
    
    Tier 1: Snap to grid intersections (within ~2 ft)
    Tier 2: Snap to grid lines (within ~2 ft)
    Tier 3: Snap to perpendicular beams (infill beams)
    
    Returns:
        {start_snap, end_snap, snap_type}
        snap_type: "primary" | "secondary" | "tertiary" | "none"
    """
    SNAP_DISTANCE_FT = 2.0  # 2 feet tolerance
    SNAP_DISTANCE_PX = SNAP_DISTANCE_FT / scale
    
    start_point = Point(beam_line.coords[0])
    end_point = Point(beam_line.coords[-1])
    
    start_snap = None
    end_snap = None
    start_type = "none"
    end_type = "none"
    
    # Determine beam orientation
    dx = abs(beam_line.coords[-1][0] - beam_line.coords[0][0])
    dy = abs(beam_line.coords[-1][1] - beam_line.coords[0][1])
    is_horizontal = dy < dx
    
    # Combine all grid lines
    all_grid_lines = horizontal_grids + vertical_grids
    
    # TIER 1: Check grid intersections
    for intersection_id, intersection in grid_intersections.items():
        int_point = Point(intersection["x"], intersection["y"])
        
        # Check start point
        if start_point.distance(int_point) < SNAP_DISTANCE_PX:
            start_snap = intersection_id
            start_type = "primary"
        
        # Check end point
        if end_point.distance(int_point) < SNAP_DISTANCE_PX:
            end_snap = intersection_id
            end_type = "primary"
    
    # TIER 2: Check grid lines (if not already snapped to intersection)
    if start_type == "none":
        for grid in all_grid_lines:
            grid_line = grid["line"]
            # Project point onto grid line
            projected = grid_line.interpolate(grid_line.project(start_point))
            dist = start_point.distance(projected)
            
            if dist < SNAP_DISTANCE_PX:
                # Check if projection is within line segment
                proj_coords = list(projected.coords)[0]
                grid_coords = list(grid_line.coords)
                if len(grid_coords) >= 2:
                    x_min = min(grid_coords[0][0], grid_coords[-1][0])
                    x_max = max(grid_coords[0][0], grid_coords[-1][0])
                    y_min = min(grid_coords[0][1], grid_coords[-1][1])
                    y_max = max(grid_coords[0][1], grid_coords[-1][1])
                    
                    if x_min - 10 <= proj_coords[0] <= x_max + 10 and \
                       y_min - 10 <= proj_coords[1] <= y_max + 10:
                        start_snap = f"grid-{grid['label']}"
                        start_type = "secondary"
                        break
    
    if end_type == "none":
        for grid in all_grid_lines:
            grid_line = grid["line"]
            projected = grid_line.interpolate(grid_line.project(end_point))
            dist = end_point.distance(projected)
            
            if dist < SNAP_DISTANCE_PX:
                grid_coords = list(grid_line.coords)
                if len(grid_coords) >= 2:
                    x_min = min(grid_coords[0][0], grid_coords[-1][0])
                    x_max = max(grid_coords[0][0], grid_coords[-1][0])
                    y_min = min(grid_coords[0][1], grid_coords[-1][1])
                    y_max = max(grid_coords[0][1], grid_coords[-1][1])
                    proj_coords = list(projected.coords)[0]
                    
                    if x_min - 10 <= proj_coords[0] <= x_max + 10 and \
                       y_min - 10 <= proj_coords[1] <= y_max + 10:
                        end_snap = f"grid-{grid['label']}"
                        end_type = "secondary"
                        break
    
    # TIER 3: Check perpendicular beams (infill beams)
    if start_type == "none" and other_beams:
        best_snap = None
        best_dist = SNAP_DISTANCE_PX
        
        for beam in other_beams:
            other_line = LineString([(beam["x1"], beam["y1"]), (beam["x2"], beam["y2"])])
            other_is_horizontal = abs(beam["y2"] - beam["y1"]) < abs(beam["x2"] - beam["x1"])
            
            # Must be perpendicular
            if is_horizontal == other_is_horizontal:
                continue
            
            # Project onto perpendicular beam
            projected = other_line.interpolate(other_line.project(start_point))
            dist = start_point.distance(projected)
            
            if dist < best_dist:
                best_dist = dist
                best_snap = f"beam-{beam['id']}"
        
        if best_snap:
            start_snap = best_snap
            start_type = "tertiary"
    
    if end_type == "none" and other_beams:
        best_snap = None
        best_dist = SNAP_DISTANCE_PX
        
        for beam in other_beams:
            other_line = LineString([(beam["x1"], beam["y1"]), (beam["x2"], beam["y2"])])
            other_is_horizontal = abs(beam["y2"] - beam["y1"]) < abs(beam["x2"] - beam["x1"])
            
            if is_horizontal == other_is_horizontal:
                continue
            
            projected = other_line.interpolate(other_line.project(end_point))
            dist = end_point.distance(projected)
            
            if dist < best_dist:
                best_dist = dist
                best_snap = f"beam-{beam['id']}"
        
        if best_snap:
            end_snap = best_snap
            end_type = "tertiary"
    
    # Determine overall snap type
    if start_type == "primary" and end_type == "primary":
        snap_type = "primary"
    elif start_type in ("primary", "secondary") or end_type in ("primary", "secondary"):
        snap_type = "secondary"
    elif start_type == "tertiary" or end_type == "tertiary":
        snap_type = "tertiary"
    else:
        snap_type = "none"
    
    return {
        "start_snap": start_snap,
        "end_snap": end_snap,
        "snap_type": snap_type,
        "start_type": start_type,
        "end_type": end_type
    }


def find_beam_bay(beam, horizontal_grids, vertical_grids, bays):
    """
    Find which bay a beam is in.
    
    Returns:
        (bay_id, bay_info) if beam is in a bay, or (None, None) if not found
    """
    beam_center_x = (beam["x1"] + beam["x2"]) / 2
    beam_center_y = (beam["y1"] + beam["y2"]) / 2
    
    all_grids = horizontal_grids + vertical_grids
    
    # Create a lookup dict for faster grid finding
    grid_lookup = {}
    for grid in all_grids:
        grid_lookup[grid["label"]] = grid["line"]
    
    for bay_id, bay_info in bays.items():
        # Check if beam center is in this bay
        h_grids = bay_info["horizontal_grids"]
        v_grids = bay_info["vertical_grids"]
        
        # Get grid line positions from lookup
        h1_line = grid_lookup.get(h_grids[0])
        h2_line = grid_lookup.get(h_grids[1])
        v1_line = grid_lookup.get(v_grids[0])
        v2_line = grid_lookup.get(v_grids[1])
        
        if h1_line and h2_line and v1_line and v2_line:
            h1_y = h1_line.coords[0][1]
            h2_y = h2_line.coords[0][1]
            v1_x = v1_line.coords[0][0]
            v2_x = v2_line.coords[0][0]
            
            # Check if beam center is within bay boundaries
            # Use inclusive boundaries with small tolerance for edge cases
            h_min = min(h1_y, h2_y)
            h_max = max(h1_y, h2_y)
            v_min = min(v1_x, v2_x)
            v_max = max(v1_x, v2_x)
            
            if h_min <= beam_center_y <= h_max and v_min <= beam_center_x <= v_max:
                return (bay_id, bay_info)
    
    return (None, None)


def calculate_beam_length_from_snap(beam, snap_result, grid_intersections, horizontal_grids, vertical_grids, bays, other_beams, scale):
    """
    Calculate beam length based on snap result.
    
    Priority order:
    1. Bay dimensions (if beam is in a bay) - MOST ACCURATE for primary beams
    2. Primary: Distance between grid intersections
    3. Secondary: Distance along grid line
    4. Tertiary: Distance between supporting beams
    5. Fallback: Pixel measurement
    """
    # PRIORITY 1: Always check bay dimensions first (regardless of snap type)
    # This is the most accurate method for primary beams
    if bays:
        bay_id, bay_info = find_beam_bay(beam, horizontal_grids, vertical_grids, bays)
        if bay_info:
            # Beam is in a bay - use bay dimension based on beam orientation
            dx = abs(beam["x2"] - beam["x1"])
            dy = abs(beam["y2"] - beam["y1"])
            is_horizontal = dy < dx
            
            if is_horizontal:
                bay_length = bay_info["width_ft"]
            else:
                bay_length = bay_info["height_ft"]
            
            # Validate bay dimension is reasonable
            beam_line = LineString([(beam["x1"], beam["y1"]), (beam["x2"], beam["y2"])])
            pixel_length_ft = beam_line.length * scale
            length_ratio = bay_length / pixel_length_ft if pixel_length_ft > 0 else 1.0
            
            # Use bay dimension if:
            # 1. Bay dimension is reasonable (5-150 ft)
            # 2. Ratio is reasonable (between 0.3x and 3x pixel length) - more lenient
            # 3. Bay dimension is not clearly wrong (not 0 or extremely large)
            if (5 <= bay_length <= 150 and 
                0.3 <= length_ratio <= 3.0 and
                bay_length > 0):
                return bay_length
            # Otherwise, continue to other methods
    
    # PRIORITY 2: Grid intersections (primary snap)
    if snap_result["snap_type"] == "primary" and snap_result["start_snap"] and snap_result["end_snap"]:
        start_int = grid_intersections.get(snap_result["start_snap"])
        end_int = grid_intersections.get(snap_result["end_snap"])
        
        if start_int and end_int:
            dx = end_int["x"] - start_int["x"]
            dy = end_int["y"] - start_int["y"]
            length_px = (dx**2 + dy**2)**0.5
            return length_px * scale
    
    # PRIORITY 3: Grid lines (secondary snap) - can also use bay dimensions
    elif snap_result["snap_type"] == "secondary":
        # Bay dimensions already checked above, so fall back to pixel measurement
        beam_line = LineString([(beam["x1"], beam["y1"]), (beam["x2"], beam["y2"])])
        return beam_line.length * scale
    
    # PRIORITY 4: Tertiary snap (beam-to-beam) - use pixel measurement
    elif snap_result["snap_type"] == "tertiary":
        beam_line = LineString([(beam["x1"], beam["y1"]), (beam["x2"], beam["y2"])])
        return beam_line.length * scale
    
    # PRIORITY 5: Fallback - pixel measurement
    beam_line = LineString([(beam["x1"], beam["y1"]), (beam["x2"], beam["y2"])])
    return beam_line.length * scale


def detect_beams(page_number: int = 6, auto_correct_lengths: bool = True, doc=None, page=None, use_grid_approach: bool = True):
    """
    Detect beams from PDF page using grid-based topology approach.
    
    Args:
        page_number: Page number to analyze (1-indexed)
        auto_correct_lengths: If True, auto-correct beam lengths when close to nearby dimensions
        doc: Optional already-opened PDF document (to avoid reopening)
        page: Optional already-opened PDF page (to avoid reopening)
        use_grid_approach: If True, use grid-based topology (default). If False or grid detection fails, fall back to pixel-based.
    """
    import time
    func_start = time.time()
    print(f"[DETECT_BEAMS] Starting detect_beams for page {page_number} (grid_approach={use_grid_approach})")
    
    # Use provided doc/page or open new ones
    should_close_doc = False
    open_start = time.time()
    try:
        if doc is None or page is None:
            doc = fitz.open(PDF_PATH)
            page = doc[page_number - 1]
            should_close_doc = True
            print(f"[DETECT_BEAMS] Opened PDF in {time.time() - open_start:.2f}s")
        else:
            print(f"[DETECT_BEAMS] Using provided PDF document/page")
    except Exception as e:
        print(f"[DETECT_BEAMS] ERROR opening PDF: {e}")
        import traceback
        traceback.print_exc()
        raise

    labels_start = time.time()
    try:
        labels = extract_labels(page)
        print(f"[DETECT_BEAMS] extract_labels: {len(labels)} labels in {time.time() - labels_start:.2f}s")
    except Exception as e:
        print(f"[DETECT_BEAMS] ERROR in extract_labels: {e}")
        import traceback
        traceback.print_exc()
        labels = []
    
    lines_start = time.time()
    try:
        lines = extract_beam_lines(page)
        print(f"[DETECT_BEAMS] extract_beam_lines: {len(lines)} lines in {time.time() - lines_start:.2f}s")
    except Exception as e:
        print(f"[DETECT_BEAMS] ERROR in extract_beam_lines: {e}")
        import traceback
        traceback.print_exc()
        lines = []
    
    attach_start = time.time()
    try:
        attached = attach_labels(lines, labels)
        print(f"[DETECT_BEAMS] attach_labels: {len(attached)} attached beams in {time.time() - attach_start:.2f}s")
    except Exception as e:
        print(f"[DETECT_BEAMS] ERROR in attach_labels: {e}")
        import traceback
        traceback.print_exc()
        attached = []
    
    # Get dimensions and dimension lines for potential refinement
    dim_texts_start = time.time()
    try:
        dimensions = extract_dimension_texts(page)
        print(f"[DETECT_BEAMS] extract_dimension_texts: {len(dimensions)} dimensions in {time.time() - dim_texts_start:.2f}s")
    except Exception as e:
        print(f"[DETECT_BEAMS] ERROR in extract_dimension_texts: {e}")
        import traceback
        traceback.print_exc()
        dimensions = []
    
    dim_lines_start = time.time()
    try:
        dim_lines = extract_dimension_lines(page)
        print(f"[DETECT_BEAMS] extract_dimension_lines: {len(dim_lines)} dimension lines in {time.time() - dim_lines_start:.2f}s")
    except Exception as e:
        print(f"[DETECT_BEAMS] ERROR in extract_dimension_lines: {e}")
        import traceback
        traceback.print_exc()
        dim_lines = []
    
    # STRATEGY 1: Parse scale notation from title block (most accurate)
    scale_parse_start = time.time()
    try:
        scale_val, notation = parse_scale_notation(page)
        scale_parse_time = time.time() - scale_parse_start
        print(f"[DETECT_BEAMS] parse_scale_notation: took {scale_parse_time:.2f}s")
    except Exception as e:
        print(f"[DETECT_BEAMS] ERROR in parse_scale_notation: {e}")
        import traceback
        traceback.print_exc()
        scale_val = None
        notation = "error"
    
    if scale_val:
        scale_to_use = scale_val
        scale_source = f"notation ({notation})"
        print(f"DEBUG: Found scale notation: '{notation}' -> {scale_to_use:.6f} ft/pixel")
    else:
        # STRATEGY 2: Calculate from geometric dimensions (fallback)
        calc_scale_start = time.time()
        try:
            calculated_scale = calculate_scale_from_dimensions(page)
            calc_scale_time = time.time() - calc_scale_start
            print(f"[DETECT_BEAMS] calculate_scale_from_dimensions: took {calc_scale_time:.2f}s")
        except Exception as e:
            print(f"[DETECT_BEAMS] ERROR in calculate_scale_from_dimensions: {e}")
            import traceback
            traceback.print_exc()
            calculated_scale = None
        
        if calculated_scale:
            scale_to_use = calculated_scale
            scale_source = "calculated from dimensions"
            print(f"DEBUG: Using geometric scale: {scale_to_use:.6f} ft/pixel (notation: {notation})")
        else:
            # STRATEGY 3: Default fallback
            scale_to_use = FT_PER_PIXEL
            scale_source = "default"
            print(f"DEBUG: Using default scale: {scale_to_use:.6f} ft/pixel (notation: {notation})")
    
    # Debug output (can be removed later)
    print(f"DEBUG: Found {len(labels)} labels, {len(lines)} lines, {len(attached)} attached beams")
    
    # Try grid-based approach if enabled
    grid_detection_success = False
    horizontal_grids = []
    vertical_grids = []
    grid_intersections = {}
    bays = {}
    
    if use_grid_approach:
        try:
            grid_start = time.time()
            horizontal_grids, vertical_grids = extract_grid_lines(page)
            grid_time = time.time() - grid_start
            print(f"[DETECT_BEAMS] Grid extraction took {grid_time:.2f}s")
            
            if len(horizontal_grids) >= 2 and len(vertical_grids) >= 2:
                # Calculate intersections
                intersections_start = time.time()
                grid_intersections = calculate_grid_intersections(horizontal_grids, vertical_grids)
                intersections_time = time.time() - intersections_start
                print(f"[DETECT_BEAMS] Grid intersections calculated in {intersections_time:.2f}s")
                
                # Map bays
                bays_start = time.time()
                bays = map_bays(horizontal_grids, vertical_grids, dimensions, scale_to_use)
                bays_time = time.time() - bays_start
                print(f"[DETECT_BEAMS] Bay mapping took {bays_time:.2f}s")
                
                grid_detection_success = True
                print(f"[DETECT_BEAMS] ✓ Grid-based approach enabled: {len(horizontal_grids)} horizontal, {len(vertical_grids)} vertical grids, {len(grid_intersections)} intersections, {len(bays)} bays")
            else:
                print(f"[DETECT_BEAMS] ⚠ Grid detection found insufficient grids ({len(horizontal_grids)} horizontal, {len(vertical_grids)} vertical), falling back to pixel-based")
        except Exception as e:
            print(f"[DETECT_BEAMS] ERROR in grid detection: {e}")
            import traceback
            traceback.print_exc()
            print(f"[DETECT_BEAMS] Falling back to pixel-based approach")
    
    # If grid approach failed or disabled, use old method
    use_old_method = not grid_detection_success

    # Get page dimensions to ensure coordinate system matches PDF.js
    # Both PyMuPDF and PDF.js use (0,0) at top-left, Y increases downward
    # PDF.js viewport at scale 1.0 should match PyMuPDF page.rect dimensions
    page_rect = page.rect
    page_width = page_rect.width
    page_height = page_rect.height
    
    beams = []
    beam_processing_start = time.time()
    print(f"[DETECT_BEAMS] Starting beam processing loop for {len(attached)} beams... (method: {'grid-based' if grid_detection_success else 'pixel-based'})")
    
    for i, b in enumerate(attached, start=1):
        beam_start = time.time()
        line = b["line"]
        x1, y1 = line.coords[0]
        x2, y2 = line.coords[-1]
        
        # Determine beam orientation
        is_horizontal = abs(y2 - y1) < abs(x2 - x1)
        
        # Use grid-based approach if available
        if grid_detection_success:
            # Try to snap beam to grids
            snap_result = snap_beam_to_grids(
                line, grid_intersections, horizontal_grids, vertical_grids, 
                [{"id": f"beam-{j}", "x1": attached[j-1]["line"].coords[0][0], 
                  "y1": attached[j-1]["line"].coords[0][1],
                  "x2": attached[j-1]["line"].coords[-1][0],
                  "y2": attached[j-1]["line"].coords[-1][1]} 
                 for j in range(1, i) if j != i],  # Other beams processed so far
                scale_to_use
            )
            
            # Calculate length from snap (this now checks bay dimensions first)
            beam_dict = {"x1": x1, "y1": y1, "x2": x2, "y2": y2}
            calculated_length = calculate_beam_length_from_snap(
                beam_dict, snap_result, grid_intersections, horizontal_grids, 
                vertical_grids, bays, [], scale_to_use
            )
            
            # Check if bay dimension was used
            bay_id, bay_info = find_beam_bay(beam_dict, horizontal_grids, vertical_grids, bays)
            if bay_info:
                dx = abs(x2 - x1)
                dy = abs(y2 - y1)
                is_horizontal = dy < dx
                bay_length = bay_info["width_ft"] if is_horizontal else bay_info["height_ft"]
                pixel_length = line.length * scale_to_use
                
                # If calculated length matches bay dimension, it was used
                if abs(calculated_length - bay_length) < 0.1:
                    use_old_method = False  # Bay dimension used - already accurate
                    print(f"[DETECT_BEAMS] Beam {i} ({b['label']}): Using bay dimension from {bay_id}: {calculated_length:.2f}ft (pixel: {pixel_length:.2f}ft)")
                elif snap_result["snap_type"] != "none":
                    use_old_method = False  # Grid-based length is already accurate
                    print(f"[DETECT_BEAMS] Beam {i} ({b['label']}): Grid snap type={snap_result['snap_type']}, length={calculated_length:.2f}ft")
                else:
                    use_old_method = True  # Fall back to old correction logic
            elif snap_result["snap_type"] != "none":
                use_old_method = False  # Grid-based length is already accurate
                print(f"[DETECT_BEAMS] Beam {i} ({b['label']}): Grid snap type={snap_result['snap_type']}, length={calculated_length:.2f}ft")
            else:
                # If snap failed, fall back to pixel measurement
                calculated_length = line.length * scale_to_use
                use_old_method = True  # Use old correction logic
        else:
            # Old pixel-based approach
            calculated_length = line.length * scale_to_use
            use_old_method = True
        
        # Auto-correct length (only if using old method or grid snap failed)
        final_length = calculated_length
        correction_applied = False
        correction_tier = None
        correction_confidence = 0.0
        
        if auto_correct_lengths and use_old_method:
            # Find dimensions that span the beam (more accurate than center distance)
            spanning_matches = []
            if dim_lines:
                spanning_start = time.time()
                try:
                    spanning_matches = find_dimensions_spanning_beam(
                        line, ((x1, y1), (x2, y2)), dimensions, dim_lines, is_horizontal, scale_to_use
                    )
                    spanning_time = time.time() - spanning_start
                    if spanning_time > 0.1:  # Log if it takes more than 100ms
                        print(f"[DETECT_BEAMS] Beam {i}: find_dimensions_spanning_beam took {spanning_time:.2f}s, found {len(spanning_matches)} matches")
                except Exception as e:
                    print(f"[DETECT_BEAMS] ERROR in find_dimensions_spanning_beam for beam {i}: {e}")
                    import traceback
                    traceback.print_exc()
                    spanning_matches = []
            
            # Also find nearby dimensions by center distance (fallback)
            try:
                line_center = Point((x1 + x2) / 2, (y1 + y2) / 2)
                nearby_dims = []
                for dim in dimensions:
                    if "feet" not in dim:
                        continue
                    dim_point = Point(dim["x"], dim["y"])
                    dist = line_center.distance(dim_point)
                    # Adaptive distance threshold: larger for horizontal beams
                    max_dist = 200 if is_horizontal else 150
                    if dist < max_dist:
                        nearby_dims.append((dim, dist))
                
                nearby_dims.sort(key=lambda x: x[1])
            except Exception as e:
                print(f"[DETECT_BEAMS] ERROR finding nearby_dims for beam {i}: {e}")
                import traceback
                traceback.print_exc()
                nearby_dims = []
            
            # Multi-tier confidence-based approach
            # TIER 1: High Confidence - Dimension line spans beam
            if spanning_matches:
                for dim, dim_line, confidence in spanning_matches[:3]:  # Check top 3 matches
                    dim_feet = dim["feet"]
                    length_diff = abs(calculated_length - dim_feet)
                    length_diff_percent = (length_diff / dim_feet * 100) if dim_feet > 0 else 100
                    
                    # High confidence criteria: spans beam AND within 8% AND confidence > 0.7
                    # Validation: Check reasonableness before applying
                    if (length_diff_percent <= 8.0 and 
                        confidence > 0.7 and
                        dim_feet > 5.0 and
                        dim_feet < 150.0 and  # Reasonable max length
                        abs(calculated_length - dim_feet) / calculated_length <= 0.20):  # Never >20% change
                        final_length = dim_feet
                        correction_applied = True
                        correction_tier = "Tier 1 (spanning)"
                        correction_confidence = confidence
                        print(f"DEBUG: Auto-corrected beam {i} ({b['label']}): {calculated_length:.2f}ft -> {dim_feet:.2f}ft ({correction_tier}, confidence: {confidence:.2f}, dimension: {dim['text']}, diff: {length_diff_percent:.1f}%)")
                        break
            
            # TIER 2: Medium Confidence - Dimension line spans beam OR very close text
            if not correction_applied:
                # Check spanning matches with lower threshold
                if spanning_matches:
                    for dim, dim_line, confidence in spanning_matches[:2]:
                        dim_feet = dim["feet"]
                        length_diff = abs(calculated_length - dim_feet)
                        length_diff_percent = (length_diff / dim_feet * 100) if dim_feet > 0 else 100
                        
                        # Medium confidence: spans beam OR (close text AND within 10%)
                        # Validation: Check reasonableness before applying
                        if (length_diff_percent <= 10.0 and 
                            confidence > 0.5 and
                            dim_feet > 5.0 and
                            dim_feet < 150.0 and  # Reasonable max length
                            abs(calculated_length - dim_feet) / calculated_length <= 0.20):  # Never >20% change
                            final_length = dim_feet
                            correction_applied = True
                            correction_tier = "Tier 2 (spanning/close)"
                            correction_confidence = confidence
                            print(f"DEBUG: Auto-corrected beam {i} ({b['label']}): {calculated_length:.2f}ft -> {dim_feet:.2f}ft ({correction_tier}, confidence: {confidence:.2f}, dimension: {dim['text']}, diff: {length_diff_percent:.1f}%)")
                            break
                
                # Check nearby dimensions with adaptive distance threshold
                # BE MORE CONSERVATIVE: If no spanning dimension found, require closer match
                if not correction_applied and nearby_dims:
                    closest_dim, closest_dist = nearby_dims[0]
                    dim_feet = closest_dim["feet"]
                    length_diff = abs(calculated_length - dim_feet)
                    length_diff_percent = (length_diff / dim_feet * 100) if dim_feet > 0 else 100
                    
                    # Adaptive distance: 200px for horizontal, 100px for vertical
                    # BUT: If no spanning dimension, be more strict (150px for horizontal)
                    max_allowed_dist = 150 if is_horizontal else 100
                    if not spanning_matches:  # No spanning dimension found - be more conservative
                        max_allowed_dist = 120 if is_horizontal else 80
                        # Also require smaller percentage difference if no spanning
                        max_pct_diff = 6.0  # Stricter: 6% instead of 10%
                    else:
                        max_pct_diff = 10.0
                    
                    # Validation: Check reasonableness before applying
                    if (length_diff_percent <= max_pct_diff and 
                        closest_dist < max_allowed_dist and
                        dim_feet > 5.0 and
                        dim_feet < 150.0 and  # Reasonable max length
                        abs(calculated_length - dim_feet) / calculated_length <= 0.20):  # Never >20% change
                        final_length = dim_feet
                        correction_applied = True
                        correction_tier = "Tier 2 (text proximity)"
                        correction_confidence = 0.5  # Lower confidence for text-only
                        print(f"DEBUG: Auto-corrected beam {i} ({b['label']}): {calculated_length:.2f}ft -> {dim_feet:.2f}ft ({correction_tier}, dimension: {closest_dim['text']}, diff: {length_diff_percent:.1f}%, dist: {closest_dist:.1f}px)")
            
            # TIER 3: Low Confidence - Sum of dimensions (beams spanning multiple sections)
            if not correction_applied and len(nearby_dims) >= 2:
                dim1_feet = nearby_dims[0][0]["feet"]
                dim2_feet = nearby_dims[1][0]["feet"]
                sum_feet = dim1_feet + dim2_feet
                
                length_diff = abs(calculated_length - sum_feet)
                length_diff_percent = (length_diff / sum_feet * 100) if sum_feet > 0 else 100
                
                # Stricter criteria for sum: within 8% and both close
                max_allowed_dist = 200 if is_horizontal else 100
                # Validation: Check reasonableness before applying
                if (length_diff_percent <= 8.0 and
                    nearby_dims[0][1] < max_allowed_dist and
                    nearby_dims[1][1] < max_allowed_dist and
                    dim1_feet > 5.0 and
                    dim2_feet > 5.0 and
                    sum_feet < 150.0 and  # Reasonable max length
                    abs(calculated_length - sum_feet) / calculated_length <= 0.20):  # Never >20% change
                    final_length = sum_feet
                    correction_applied = True
                    correction_tier = "Tier 3 (sum)"
                    correction_confidence = 0.6
                    print(f"DEBUG: Auto-corrected beam {i} ({b['label']}): {calculated_length:.2f}ft -> {sum_feet:.2f}ft ({correction_tier}, sum of {nearby_dims[0][0]['text']} + {nearby_dims[1][0]['text']}, diff: {length_diff_percent:.1f}%)")
        
        # Try to refine length using dimension lines if available (future enhancement)
        # Find dimension lines that might indicate the actual beam span
        # (Only if using old method)
        refined_line = line
        
        # Only do dimension line refinement if using old method
        if use_old_method and dim_lines:
            # Find dimension lines parallel to the beam that might indicate endpoints
            parallel_dim_lines = []
            for dim_line in dim_lines:
                dim_coords = list(dim_line.coords)
                if len(dim_coords) < 2:
                    continue
                dx1, dy1 = dim_coords[0]
                dx2, dy2 = dim_coords[-1]
                dim_is_horizontal = abs(dy2 - dy1) < abs(dx2 - dx1)
                
                # Dimension lines perpendicular to beam can indicate grid intersections
                if dim_is_horizontal != is_horizontal:
                    # Check if this dimension line is near the beam
                    if is_horizontal:
                        # Beam is horizontal, dimension line is vertical
                        beam_y = (y1 + y2) / 2
                        dim_y = (dy1 + dy2) / 2
                        if abs(beam_y - dim_y) < 100:  # Within 100 pixels
                            dim_x = (dx1 + dx2) / 2
                            beam_min_x = min(x1, x2)
                            beam_max_x = max(x1, x2)
                            # If dimension line is within beam span, it's a potential endpoint
                            if beam_min_x <= dim_x <= beam_max_x:
                                parallel_dim_lines.append((dim_line, dim_x, abs(beam_y - dim_y)))
                    else:
                        # Beam is vertical, dimension line is horizontal
                        beam_x = (x1 + x2) / 2
                        dim_x = (dx1 + dx2) / 2
                        if abs(beam_x - dim_x) < 100:
                            dim_y = (dy1 + dy2) / 2
                            beam_min_y = min(y1, y2)
                            beam_max_y = max(y1, y2)
                            if beam_min_y <= dim_y <= beam_max_y:
                                parallel_dim_lines.append((dim_line, dim_y, abs(beam_x - dim_x)))
            
            # If we found dimension lines that intersect the beam, we could use them
            # to refine endpoints, but for now we'll keep the original line
            # This is a future enhancement that requires more testing
        
        # Coordinates from get_drawings() are in page coordinates
        # These should match PDF.js viewport coordinates at scale 1.0
        # No transformation needed if both use the same coordinate system

        beams.append({
            "id": f"beam-{i}",
            "label": b["label"],
            "x1": x1,
            "y1": y1,
            "x2": x2,
            "y2": y2,
            "lengthFt": final_length,
            "source": "auto",
        })
        
        beam_time = time.time() - beam_start
        if beam_time > 0.5:  # Log if beam processing takes more than 500ms
            print(f"[DETECT_BEAMS] Beam {i} ({b['label']}) processing took {beam_time:.2f}s")
        
        # Log progress every 10 beams
        if i % 10 == 0:
            elapsed = time.time() - beam_processing_start
            print(f"[DETECT_BEAMS] Processed {i}/{len(attached)} beams in {elapsed:.2f}s")

    beam_processing_time = time.time() - beam_processing_start
    print(f"[DETECT_BEAMS] Beam processing complete: {len(beams)} beams in {beam_processing_time:.2f}s")
    
    # Only close if we opened it ourselves
    if should_close_doc:
        doc.close()
    total_time = time.time() - func_start
    print(f"[DETECT_BEAMS] Function complete: Total time {total_time:.2f}s")
    return beams, scale_to_use, scale_source


# ============================================================================
# OUTPUT FORMATTING FUNCTIONS
# ============================================================================

def format_dimension(label: str) -> str:
    """
    Format beam dimension label to match reference output.
    Example: "W30x116" -> "30X116"
    """
    # Remove "W" prefix and make X uppercase
    formatted = label.replace("W", "").replace("w", "")
    formatted = formatted.replace("x", "X").replace("X", "X")
    return formatted


def format_length_feet_inches(length_ft: float) -> str:
    """
    Format length in feet to feet-inches format.
    Example: 40.0 -> "40'-0""
    Example: 40.5 -> "40'-6""
    Example: 40.75 -> "40'-9""
    """
    feet = int(length_ft)
    inches = int((length_ft - feet) * 12)
    return f"{feet}'-{inches}\""


def find_labels_for_line(x1, y1, x2, y2, page_number: int = 6):
    """
    Find the best matching W-shape label for a manually drawn line.
    Uses smart orientation-aware matching to avoid distractions.
    
    Returns:
        dict with:
        - matchedLabel: Best matching label text (or None)
        - dimension: Nearby dimension text if found (or None)
        - lengthFt: Calculated length using detected scale
        - confidence: Match confidence score (0-1)
    """
    doc = fitz.open(PDF_PATH)
    page = doc[page_number - 1]
    
    # Get the scale first
    scale_val, notation = parse_scale_notation(page)
    if scale_val:
        scale_to_use = scale_val
    else:
        calculated_scale = calculate_scale_from_dimensions(page)
        scale_to_use = calculated_scale if calculated_scale else FT_PER_PIXEL
    
    # Create line from coordinates
    user_line = LineString([(x1, y1), (x2, y2)])
    line_length_pixels = user_line.length
    
    # Extract all labels
    all_labels = extract_labels(page)
    
    # Get auto-detected beams to exclude already-matched labels
    # We'll extract labels and check which ones are likely already used
    # by looking at nearby auto-detected beams (but we'll do this more efficiently)
    # For now, we'll just match the best label without excluding
    used_labels = set()  # Could be enhanced to track already-matched labels
    
    # Find labels near the line
    max_dist = 80  # Maximum distance to consider
    candidates = []
    
    # Determine line orientation
    dx = abs(x2 - x1)
    dy = abs(y2 - y1)
    is_horizontal = dy < dx
    is_vertical = dx < dy
    
    for lbl in all_labels:
        label_point = Point(lbl["x"], lbl["y"])
        
        # Calculate perpendicular distance from label to line
        line_coords = list(user_line.coords)
        if len(line_coords) >= 2:
            lx1, ly1 = line_coords[0]
            lx2, ly2 = line_coords[-1]
            px, py = label_point.x, label_point.y
            
            # Vector from line start to end
            line_dx = lx2 - lx1
            line_dy = ly2 - ly1
            line_len_sq = line_dx*line_dx + line_dy*line_dy
            
            if line_len_sq > 0:
                # Project point onto line
                t = max(0, min(1, ((px - lx1) * line_dx + (py - ly1) * line_dy) / line_len_sq))
                proj_x = lx1 + t * line_dx
                proj_y = ly1 + t * line_dy
                perp_dist = ((px - proj_x)**2 + (py - proj_y)**2)**0.5
                
                # Check if projection is within the line segment
                if 0 <= t <= 1:
                    effective_dist = perp_dist
                else:
                    # Label is beyond endpoints - use distance to nearest endpoint
                    dist_to_start = ((px - lx1)**2 + (py - ly1)**2)**0.5
                    dist_to_end = ((px - lx2)**2 + (py - ly2)**2)**0.5
                    effective_dist = min(dist_to_start, dist_to_end)
                
                # Orientation-aware matching
                orientation_score = 1.0
                if is_horizontal:
                    # For horizontal lines, prefer labels with small vertical offset
                    vertical_offset = abs(py - (ly1 + ly2) / 2)
                    if vertical_offset < max_dist * 0.8:
                        orientation_score = 0.8  # Bonus for good alignment
                elif is_vertical:
                    # For vertical lines, prefer labels with small horizontal offset
                    horizontal_offset = abs(px - (lx1 + lx2) / 2)
                    if horizontal_offset < max_dist * 0.8:
                        orientation_score = 0.8  # Bonus for good alignment
                
                # Penalize already-used labels (but don't exclude completely)
                usage_penalty = 1.5 if lbl["text"].split("-")[0] in used_labels else 1.0
                
                if effective_dist < max_dist:
                    # Calculate confidence (closer = higher confidence)
                    distance_score = 1.0 - (effective_dist / max_dist)
                    confidence = distance_score * orientation_score / usage_penalty
                    
                    candidates.append({
                        "label": lbl["text"],
                        "distance": effective_dist,
                        "confidence": confidence,
                        "base_label": lbl["text"].split("-")[0] if "-" in lbl["text"] else lbl["text"]
                    })
    
    # Sort by confidence (highest first)
    candidates.sort(key=lambda x: x["confidence"], reverse=True)
    
    # Get best match
    matched_label = None
    confidence = 0.0
    if candidates:
        best = candidates[0]
        matched_label = best["base_label"]
        confidence = min(best["confidence"], 1.0)
    
    # Also look for nearby dimension text
    dimensions = extract_dimension_texts(page)
    nearby_dimension = None
    nearby_dimension_feet = None
    print(f"DEBUG: Checking {len(dimensions)} dimensions for nearby match")
    print(f"DEBUG: User line from ({x1:.1f}, {y1:.1f}) to ({x2:.1f}, {y2:.1f})")
    
    # Calculate line midpoint for better dimension matching
    mid_x = (x1 + x2) / 2
    mid_y = (y1 + y2) / 2
    line_midpoint = Point(mid_x, mid_y)
    
    min_dist = float('inf')
    best_dim = None
    best_dist = None
    
    for dim in dimensions:
        dim_point = Point(dim["x"], dim["y"])
        # Check distance to line
        dist_to_line = user_line.distance(dim_point)
        # Also check distance to midpoint (dimensions are often near the middle)
        dist_to_midpoint = dim_point.distance(line_midpoint)
        # Use the minimum of the two distances
        dist = min(dist_to_line, dist_to_midpoint)
        
        if dist < min_dist:
            min_dist = dist
            best_dim = dim
            best_dist = dist
        
        if dist < 200:  # Increased to 200 pixels for better detection
            if nearby_dimension is None or dist < min_dist:  # Take the closest one
                nearby_dimension = dim["text"]
                nearby_dimension_feet = dim.get("feet")  # Get parsed feet value if available
                print(f"DEBUG: Found nearby dimension: '{nearby_dimension}', feet={nearby_dimension_feet}, dist={dist:.1f}px at ({dim['x']:.1f}, {dim['y']:.1f})")
    
    # If we found a dimension but no feet value, try to parse it
    if nearby_dimension and nearby_dimension_feet is None:
        nearby_dimension_feet = parse_dimension_text(nearby_dimension)
        print(f"DEBUG: Re-parsed dimension '{nearby_dimension}' -> {nearby_dimension_feet} ft")
    
    if best_dim and nearby_dimension is None:
        print(f"DEBUG: Closest dimension was '{best_dim['text']}' at {min_dist:.1f}px (too far, threshold is 200px)")
        print(f"DEBUG: Closest dimension location: ({best_dim['x']:.1f}, {best_dim['y']:.1f})")
    
    # Calculate accurate length
    length_ft = line_length_pixels * scale_to_use
    
    doc.close()
    
    return {
        "matchedLabel": matched_label,
        "dimension": nearby_dimension,
        "dimensionFeet": nearby_dimension_feet,  # Parsed feet value from dimension text
        "lengthFt": length_ft,
        "confidence": confidence
    }

