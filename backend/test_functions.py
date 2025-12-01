#!/usr/bin/env python3
"""
Test script to call each PDF processing function individually
to identify performance bottlenecks.
"""
import time
import fitz
from pdf_engine import (
    PDF_PATH,
    extract_labels,
    extract_beam_lines,
    extract_dimension_texts,
    extract_dimension_lines,
    attach_labels,
    parse_scale_notation,
    calculate_scale_from_dimensions,
    find_dimensions_spanning_beam,
    detect_beams
)
from shapely.geometry import LineString, Point

def test_function(func_name, func, *args, **kwargs):
    """Test a function and report timing"""
    print(f"\n{'='*60}")
    print(f"Testing: {func_name}")
    print(f"{'='*60}")
    start = time.time()
    try:
        result = func(*args, **kwargs)
        elapsed = time.time() - start
        print(f"✓ SUCCESS in {elapsed:.2f}s")
        
        # Try to get a meaningful result description
        if isinstance(result, (list, tuple)):
            print(f"  Result: {len(result)} items")
            if len(result) > 0 and isinstance(result[0], dict):
                print(f"  Sample keys: {list(result[0].keys())[:5]}")
        elif isinstance(result, dict):
            print(f"  Result keys: {list(result.keys())[:5]}")
        else:
            print(f"  Result type: {type(result)}")
            print(f"  Result: {str(result)[:100]}")
        
        return result, elapsed, None
    except Exception as e:
        elapsed = time.time() - start
        print(f"✗ ERROR after {elapsed:.2f}s: {e}")
        import traceback
        traceback.print_exc()
        return None, elapsed, str(e)

def main():
    page_number = 6
    print(f"Testing PDF processing functions on page {page_number}")
    print(f"PDF Path: {PDF_PATH}")
    
    # Open PDF once
    print(f"\n{'='*60}")
    print("Opening PDF...")
    print(f"{'='*60}")
    doc_start = time.time()
    try:
        doc = fitz.open(PDF_PATH)
        page = doc[page_number - 1]
        doc_time = time.time() - doc_start
        print(f"✓ PDF opened in {doc_time:.2f}s")
    except Exception as e:
        print(f"✗ ERROR opening PDF: {e}")
        return
    
    results = {}
    
    # Test 1: extract_labels
    labels, elapsed, error = test_function("extract_labels", extract_labels, page)
    results['extract_labels'] = {'time': elapsed, 'error': error, 'count': len(labels) if labels else 0}
    
    # Test 2: extract_beam_lines
    lines, elapsed, error = test_function("extract_beam_lines", extract_beam_lines, page)
    results['extract_beam_lines'] = {'time': elapsed, 'error': error, 'count': len(lines) if lines else 0}
    
    # Test 3: attach_labels (requires labels and lines)
    if labels and lines:
        attached, elapsed, error = test_function("attach_labels", attach_labels, lines, labels)
        results['attach_labels'] = {'time': elapsed, 'error': error, 'count': len(attached) if attached else 0}
    else:
        print("\n⚠ Skipping attach_labels (missing labels or lines)")
        results['attach_labels'] = {'time': 0, 'error': 'skipped', 'count': 0}
    
    # Test 4: extract_dimension_texts
    dimensions, elapsed, error = test_function("extract_dimension_texts", extract_dimension_texts, page)
    results['extract_dimension_texts'] = {'time': elapsed, 'error': error, 'count': len(dimensions) if dimensions else 0}
    
    # Test 5: extract_dimension_lines
    dim_lines, elapsed, error = test_function("extract_dimension_lines", extract_dimension_lines, page)
    results['extract_dimension_lines'] = {'time': elapsed, 'error': error, 'count': len(dim_lines) if dim_lines else 0}
    
    # Test 6: parse_scale_notation
    scale_result, elapsed, error = test_function("parse_scale_notation", parse_scale_notation, page)
    if scale_result:
        scale_val, notation = scale_result
        results['parse_scale_notation'] = {'time': elapsed, 'error': error, 'scale': scale_val, 'notation': notation}
    else:
        results['parse_scale_notation'] = {'time': elapsed, 'error': error}
    
    # Test 7: calculate_scale_from_dimensions
    calc_scale, elapsed, error = test_function("calculate_scale_from_dimensions", calculate_scale_from_dimensions, page)
    results['calculate_scale_from_dimensions'] = {'time': elapsed, 'error': error, 'scale': calc_scale}
    
    # Test 8: find_dimensions_spanning_beam (requires sample data)
    if lines and dimensions and dim_lines:
        # Test with first beam line if available
        if len(lines) > 0:
            test_line = lines[0]
            x1, y1 = test_line.coords[0]
            x2, y2 = test_line.coords[-1]
            is_horizontal = abs(y2 - y1) < abs(x2 - x1)
            scale = calc_scale if calc_scale else 0.1
            
            spanning, elapsed, error = test_function(
                "find_dimensions_spanning_beam",
                find_dimensions_spanning_beam,
                test_line,
                ((x1, y1), (x2, y2)),
                dimensions,
                dim_lines,
                is_horizontal,
                scale
            )
            results['find_dimensions_spanning_beam'] = {
                'time': elapsed,
                'error': error,
                'matches': len(spanning) if spanning else 0
            }
        else:
            print("\n⚠ Skipping find_dimensions_spanning_beam (no lines available)")
            results['find_dimensions_spanning_beam'] = {'time': 0, 'error': 'skipped', 'matches': 0}
    else:
        print("\n⚠ Skipping find_dimensions_spanning_beam (missing required data)")
        results['find_dimensions_spanning_beam'] = {'time': 0, 'error': 'skipped', 'matches': 0}
    
    # Test 9: Full detect_beams (this might hang, so we'll timeout it)
    print(f"\n{'='*60}")
    print("Testing: detect_beams (full function)")
    print(f"{'='*60}")
    print("⚠ WARNING: This may take a long time or hang...")
    detect_start = time.time()
    try:
        beams, scale, scale_source = detect_beams(page_number=page_number, auto_correct_lengths=True)
        detect_time = time.time() - detect_start
        print(f"✓ SUCCESS in {detect_time:.2f}s")
        print(f"  Found {len(beams)} beams")
        print(f"  Scale: {scale}, Source: {scale_source}")
        results['detect_beams'] = {'time': detect_time, 'error': None, 'beams': len(beams)}
    except Exception as e:
        detect_time = time.time() - detect_start
        print(f"✗ ERROR after {detect_time:.2f}s: {e}")
        import traceback
        traceback.print_exc()
        results['detect_beams'] = {'time': detect_time, 'error': str(e), 'beams': 0}
    
    doc.close()
    
    # Summary
    print(f"\n{'='*60}")
    print("SUMMARY")
    print(f"{'='*60}")
    print(f"{'Function':<35} {'Time (s)':<12} {'Count':<10} {'Status'}")
    print("-" * 60)
    for func_name, data in results.items():
        time_str = f"{data['time']:.2f}" if data['time'] > 0 else "N/A"
        count_str = str(data.get('count', data.get('matches', data.get('beams', 'N/A'))))
        status = "✓ OK" if not data.get('error') else f"✗ {data['error'][:20]}"
        print(f"{func_name:<35} {time_str:<12} {count_str:<10} {status}")
    
    # Identify slowest functions
    print(f"\n{'='*60}")
    print("SLOWEST FUNCTIONS (> 0.5s)")
    print(f"{'='*60}")
    slow_functions = [(name, data['time']) for name, data in results.items() 
                     if data.get('time', 0) > 0.5]
    slow_functions.sort(key=lambda x: x[1], reverse=True)
    if slow_functions:
        for name, elapsed in slow_functions:
            print(f"  {name}: {elapsed:.2f}s")
    else:
        print("  None found")

if __name__ == "__main__":
    main()

