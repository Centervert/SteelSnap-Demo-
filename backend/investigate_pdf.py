#!/usr/bin/env python3
"""
Investigation script to analyze the entire PDF document.
This script does NOT modify any existing code - it's for investigation only.
"""
import fitz
import re
from pdf_engine import PDF_PATH, parse_scale_notation, parse_dimension_text, extract_dimension_texts

def analyze_full_pdf():
    """Analyze all pages of the PDF for scale information and patterns."""
    doc = fitz.open(PDF_PATH)
    total_pages = len(doc)
    
    print(f"PDF: {PDF_PATH}")
    print(f"Total pages: {total_pages}")
    print(f"{'='*80}\n")
    
    # Analyze each page
    scale_info = []
    dimension_samples_by_page = {}
    
    for page_num in range(total_pages):
        page = doc[page_num]
        page_text = page.get_text("text")
        
        # Look for scale notation
        scale_result = parse_scale_notation(page)
        if scale_result[0]:  # Found scale
            scale_val, notation = scale_result
            scale_info.append({
                'page': page_num + 1,
                'scale': scale_val,
                'notation': notation
            })
            print(f"Page {page_num + 1}: Found scale {scale_val:.6f} ft/pixel from '{notation}'")
        
        # Extract dimension text samples
        dimensions = extract_dimension_texts(page)
        if dimensions:
            dimension_samples_by_page[page_num + 1] = dimensions
            print(f"Page {page_num + 1}: Found {len(dimensions)} dimension texts")
    
    doc.close()
    
    # Summary
    print(f"\n{'='*80}")
    print("SCALE SUMMARY")
    print(f"{'='*80}")
    if scale_info:
        print(f"Found scale on {len(scale_info)} page(s):")
        for info in scale_info:
            print(f"  Page {info['page']}: {info['scale']:.6f} ft/pixel - '{info['notation']}'")
        
        # Check for consistency
        scales = [s['scale'] for s in scale_info]
        unique_scales = set(scales)
        if len(unique_scales) == 1:
            print(f"\n✓ All pages use the same scale: {scales[0]:.6f} ft/pixel")
        else:
            print(f"\n⚠ WARNING: Different scales found across pages!")
            for scale in unique_scales:
                pages_with_scale = [s['page'] for s in scale_info if s['scale'] == scale]
                print(f"    {scale:.6f} ft/pixel on pages: {pages_with_scale}")
    else:
        print("No scale notation found in any page")
    
    # Page 6 detailed analysis
    print(f"\n{'='*80}")
    print("PAGE 6 DETAILED ANALYSIS")
    print(f"{'='*80}")
    doc = fitz.open(PDF_PATH)
    page6 = doc[5]  # 0-indexed
    page6_text = page6.get_text("text")
    
    # Find all scale mentions
    scale_mentions = re.findall(r"SCALE[:\s]*[\d/]+[\s]*=[\s]*[\d'-]+", page6_text, re.IGNORECASE)
    print(f"Scale mentions in page 6 text: {scale_mentions}")
    
    # Show title block area (usually bottom right)
    page_rect = page6.rect
    print(f"\nPage 6 dimensions: {page_rect.width:.1f} x {page_rect.height:.1f} points")
    
    # Extract text from title block area (bottom right)
    title_block_rect = fitz.Rect(
        page_rect.width - 400,  # Right side
        page_rect.height - 200,  # Bottom
        page_rect.width,
        page_rect.height
    )
    title_block_text = page6.get_text("text", clip=title_block_rect)
    print(f"\nTitle block area text (bottom right):")
    print("-" * 80)
    print(title_block_text[:500])  # First 500 chars
    print("-" * 80)
    
    # Show dimension samples from page 6
    if 6 in dimension_samples_by_page:
        dims = dimension_samples_by_page[6]
        print(f"\nPage 6 dimension text samples (first 30):")
        for i, dim in enumerate(dims[:30], 1):
            print(f"  {i:2d}. '{dim['text']}' = {dim['feet']:.2f} ft at ({dim['x']:.1f}, {dim['y']:.1f})")
    
    doc.close()
    
    return scale_info, dimension_samples_by_page

if __name__ == "__main__":
    analyze_full_pdf()

