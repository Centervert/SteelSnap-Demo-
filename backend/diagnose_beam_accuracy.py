#!/usr/bin/env python3
"""
Diagnostic script to compare detected beam lengths with nearby dimension text in the PDF.
This helps identify why lengths are inaccurate.
"""
import fitz
from pdf_engine import (
    PDF_PATH, 
    detect_beams, 
    extract_dimension_texts,
    extract_dimension_lines,
    parse_scale_notation,
    calculate_scale_from_dimensions
)
from shapely.geometry import Point, LineString

def diagnose_beam_accuracy(page_number=6):
    """Compare detected beams with nearby dimension text."""
    doc = fitz.open(PDF_PATH)
    page = doc[page_number - 1]
    
    print(f"{'='*80}")
    print(f"BEAM ACCURACY DIAGNOSTIC - PAGE {page_number}")
    print(f"{'='*80}\n")
    
    # Get scale
    scale_result = parse_scale_notation(page)
    if scale_result[0]:
        scale_val, notation = scale_result
        print(f"Scale: {scale_val:.6f} ft/pixel from '{notation}'")
    else:
        calc_scale = calculate_scale_from_dimensions(page)
        if calc_scale:
            scale_val = calc_scale
            print(f"Scale: {scale_val:.6f} ft/pixel (calculated from dimensions)")
        else:
            scale_val = 0.1
            print(f"Scale: {scale_val:.6f} ft/pixel (DEFAULT - may be wrong!)")
    
    print()
    
    # Detect beams
    print("Detecting beams...")
    beams, detected_scale, scale_source = detect_beams(page_number=page_number, doc=doc, page=page)
    print(f"Detected {len(beams)} beams\n")
    
    # Get all dimension text
    dimensions = extract_dimension_texts(page)
    print(f"Found {len(dimensions)} dimension texts in PDF\n")
    
    # Analyze each beam
    print(f"{'='*80}")
    print("BEAM ANALYSIS")
    print(f"{'='*80}\n")
    
    for i, beam in enumerate(beams[:20], 1):  # Analyze first 20 beams
        label = beam.get('label', 'Unknown')
        x1, y1 = beam['x1'], beam['y1']
        x2, y2 = beam['x2'], beam['y2']
        detected_length = beam['lengthFt']
        
        # Calculate pixel length
        pixel_length = ((x2 - x1)**2 + (y2 - y1)**2)**0.5
        calculated_length = pixel_length * scale_val
        
        # Find nearby dimensions
        beam_center = Point((x1 + x2) / 2, (y1 + y2) / 2)
        nearby_dims = []
        
        for dim in dimensions:
            dim_point = Point(dim['x'], dim['y'])
            dist = beam_center.distance(dim_point)
            if dist < 300:  # Within 300 pixels
                length_diff = abs(detected_length - dim['feet'])
                length_diff_pct = (length_diff / dim['feet'] * 100) if dim['feet'] > 0 else 100
                nearby_dims.append({
                    'text': dim['text'],
                    'feet': dim['feet'],
                    'distance': dist,
                    'diff': length_diff,
                    'diff_pct': length_diff_pct
                })
        
        # Sort by distance
        nearby_dims.sort(key=lambda x: x['distance'])
        
        print(f"Beam {i}: {label}")
        print(f"  Coordinates: ({x1:.1f}, {y1:.1f}) to ({x2:.1f}, {y2:.1f})")
        print(f"  Pixel length: {pixel_length:.1f} px")
        print(f"  Calculated length: {calculated_length:.2f} ft")
        print(f"  Detected length: {detected_length:.2f} ft")
        print(f"  Difference: {abs(calculated_length - detected_length):.2f} ft")
        
        if nearby_dims:
            print(f"  Nearby dimensions (within 300px):")
            for dim in nearby_dims[:5]:  # Show top 5 closest
                match_status = "✓ MATCH" if dim['diff_pct'] < 10 else "✗ MISMATCH"
                print(f"    {match_status} '{dim['text']}' = {dim['feet']:.2f} ft")
                print(f"      Distance: {dim['distance']:.1f} px, Diff: {dim['diff']:.2f} ft ({dim['diff_pct']:.1f}%)")
        else:
            print(f"  ⚠ No nearby dimensions found (within 300px)")
        
        print()
    
    doc.close()
    
    # Summary statistics
    print(f"{'='*80}")
    print("SUMMARY STATISTICS")
    print(f"{'='*80}\n")
    
    if beams:
        lengths = [b['lengthFt'] for b in beams]
        print(f"Detected beam lengths:")
        print(f"  Count: {len(lengths)}")
        print(f"  Min: {min(lengths):.2f} ft")
        print(f"  Max: {max(lengths):.2f} ft")
        print(f"  Average: {sum(lengths)/len(lengths):.2f} ft")
    
    if dimensions:
        dim_lengths = [d['feet'] for d in dimensions]
        print(f"\nDimension text lengths:")
        print(f"  Count: {len(dim_lengths)}")
        print(f"  Min: {min(dim_lengths):.2f} ft")
        print(f"  Max: {max(dim_lengths):.2f} ft")
        print(f"  Average: {sum(dim_lengths)/len(dim_lengths):.2f} ft")

if __name__ == "__main__":
    diagnose_beam_accuracy()

