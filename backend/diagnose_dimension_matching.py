#!/usr/bin/env python3
"""
Advanced diagnostic to understand dimension-to-beam matching.
Shows which dimension lines actually span beams and why matching fails.
"""
import fitz
from pdf_engine import (
    PDF_PATH, 
    detect_beams, 
    extract_dimension_texts,
    extract_dimension_lines,
    parse_scale_notation,
    find_dimensions_spanning_beam
)
from shapely.geometry import Point, LineString

def diagnose_dimension_matching(page_number=6, beam_limit=10):
    """Detailed analysis of dimension-to-beam matching."""
    doc = fitz.open(PDF_PATH)
    page = doc[page_number - 1]
    
    print(f"{'='*80}")
    print(f"DIMENSION MATCHING DIAGNOSTIC - PAGE {page_number}")
    print(f"{'='*80}\n")
    
    # Get scale
    scale_result = parse_scale_notation(page)
    if scale_result[0]:
        scale_val, notation = scale_result
        print(f"Scale: {scale_val:.6f} ft/pixel from '{notation}'\n")
    else:
        scale_val = 0.1
        print(f"Scale: {scale_val:.6f} ft/pixel (DEFAULT)\n")
    
    # Get data
    beams, _, _ = detect_beams(page_number=page_number, doc=doc, page=page)
    dimensions = extract_dimension_texts(page)
    dim_lines = extract_dimension_lines(page)
    
    print(f"Detected {len(beams)} beams")
    print(f"Found {len(dimensions)} dimension texts")
    print(f"Found {len(dim_lines)} dimension lines\n")
    
    # Analyze first N beams in detail
    for i, beam in enumerate(beams[:beam_limit], 1):
        label = beam.get('label', 'Unknown')
        x1, y1 = beam['x1'], beam['y1']
        x2, y2 = beam['x2'], beam['y2']
        detected_length = beam['lengthFt']
        
        beam_line = LineString([(x1, y1), (x2, y2)])
        is_horizontal = abs(y2 - y1) < abs(x2 - x1)
        
        print(f"{'='*80}")
        print(f"Beam {i}: {label} - {detected_length:.2f} ft")
        print(f"{'='*80}")
        print(f"Coordinates: ({x1:.1f}, {y1:.1f}) to ({x2:.1f}, {y2:.1f})")
        print(f"Orientation: {'Horizontal' if is_horizontal else 'Vertical'}")
        print(f"Pixel length: {beam_line.length:.1f} px")
        print(f"Calculated length: {beam_line.length * scale_val:.2f} ft")
        print()
        
        # Find spanning dimensions
        spanning_matches = find_dimensions_spanning_beam(
            beam_line, ((x1, y1), (x2, y2)), dimensions, dim_lines, is_horizontal, scale_val
        )
        
        print(f"Spanning dimension matches: {len(spanning_matches)}")
        if spanning_matches:
            for j, (dim, dim_line, confidence) in enumerate(spanning_matches[:5], 1):
                print(f"  Match {j}:")
                print(f"    Dimension text: '{dim['text']}' = {dim['feet']:.2f} ft")
                print(f"    Confidence: {confidence:.3f}")
                print(f"    Distance from beam center: {Point((x1+x2)/2, (y1+y2)/2).distance(Point(dim['x'], dim['y'])):.1f} px")
                print(f"    Length difference: {abs(detected_length - dim['feet']):.2f} ft ({abs(detected_length - dim['feet'])/dim['feet']*100:.1f}%)")
        else:
            print("  ⚠ No spanning dimensions found")
        
        print()
        
        # Find all nearby dimension text (not just spanning)
        beam_center = Point((x1 + x2) / 2, (y1 + y2) / 2)
        nearby_dims = []
        for dim in dimensions:
            dim_point = Point(dim['x'], dim['y'])
            dist = beam_center.distance(dim_point)
            if dist < 400:  # Larger radius
                # Check if dimension is oriented correctly
                # For horizontal beams, we want horizontal dimensions
                # For vertical beams, we want vertical dimensions
                dim_orientation = "unknown"
                # Try to infer from position - if dimension is above/below horizontal beam, it's probably vertical
                if is_horizontal:
                    if abs(dim_point.y - beam_center.y) > abs(dim_point.x - beam_center.x):
                        dim_orientation = "vertical (wrong for horizontal beam)"
                    else:
                        dim_orientation = "horizontal (possibly correct)"
                else:
                    if abs(dim_point.x - beam_center.x) > abs(dim_point.y - beam_center.y):
                        dim_orientation = "horizontal (wrong for vertical beam)"
                    else:
                        dim_orientation = "vertical (possibly correct)"
                
                nearby_dims.append({
                    'text': dim['text'],
                    'feet': dim['feet'],
                    'distance': dist,
                    'orientation': dim_orientation
                })
        
        nearby_dims.sort(key=lambda x: x['distance'])
        
        print(f"All nearby dimensions (within 400px): {len(nearby_dims)}")
        for dim in nearby_dims[:10]:
            match_status = "✓" if abs(detected_length - dim['feet']) / dim['feet'] < 0.1 else "✗"
            print(f"  {match_status} '{dim['text']}' = {dim['feet']:.2f} ft")
            print(f"      Distance: {dim['distance']:.1f} px, {dim['orientation']}")
        print()
    
    doc.close()

if __name__ == "__main__":
    diagnose_dimension_matching(beam_limit=5)

