#!/usr/bin/env python3
"""
Generate jianpu with individual verse offsets for precise spacing control

This allows different spacing for:
- Dots above (0.6 spacing)
- Underlines (0.15 spacing - very tight)
- Dots below (0.6 spacing)
"""

import xml.etree.ElementTree as ET
import zipfile
import shutil
import os
from mscz_to_jianpu import MuseScoreParser, JianpuConverter, Note


def add_jianpu_individual_offsets(mscz_path: str, output_path: str, target_key: str = None):
    """
    Create hybrid version with individual Y offsets for each verse
    
    Verse positioning (from verse 4 = main number at Y=0):
    - Dots above: spaced at 0.6 intervals
    - Underlines: spaced at 0.15 intervals (very tight)
    - Dots below: spaced at 0.6 intervals
    """
    # Parse the original file
    parser = MuseScoreParser(mscz_path)
    parser.parse()
    
    key_sig = parser.get_key_signature()
    measures = parser.get_notes()
    
    # Create converter
    converter = JianpuConverter(key_sig, target_key)
    
    # Extract the original .mscz file
    temp_dir = '/tmp/mscz_temp_individual'
    if os.path.exists(temp_dir):
        shutil.rmtree(temp_dir)
    os.makedirs(temp_dir)
    
    with zipfile.ZipFile(mscz_path, 'r') as zip_ref:
        zip_ref.extractall(temp_dir)
    
    # Find files
    mscx_files = [f for f in os.listdir(temp_dir) if f.endswith('.mscx')]
    if not mscx_files:
        raise ValueError("No .mscx file found")
    
    mscx_path = os.path.join(temp_dir, mscx_files[0])
    style_path = os.path.join(temp_dir, 'score_style.mss')
    
    # Modify style file for tighter system spacing
    if os.path.exists(style_path):
        tree = ET.parse(style_path)
        root = tree.getroot()
        
        # Set a baseline line height (won't matter much since we're using offsets)
        line_height_elem = root.find('.//lyricsLineHeight')
        if line_height_elem is not None:
            line_height_elem.text = '0.5'
            print(f"  Set lyricsLineHeight to 0.5")
        
        # CRITICAL: Reduce minimum space between lyrics!
        # This is what prevents tight stacking - default is 0.25sp
        min_distance_elem = root.find('.//lyricsMinDistance')
        if min_distance_elem is not None:
            min_distance_elem.text = '0.0'  # Allow complete overlap!
            print(f"  Set lyricsMinDistance to 0.0 (was 0.25 - THIS IS THE KEY!)")
        
        # Reduce system distance
        min_sys_dist = root.find('.//minSystemDistance')
        if min_sys_dist is not None:
            min_sys_dist.text = '6.5'
        
        max_sys_dist = root.find('.//maxSystemDistance')
        if max_sys_dist is not None:
            max_sys_dist.text = '10'
        
        tree.write(style_path, encoding='UTF-8', xml_declaration=True)
    
    # Define Y offsets for each verse
    # Verse 4 (main number) is at Y=0 as reference
    # Negative = above, Positive = below
    
    DOT_SPACING = 0.5       # Spacing between stacked dots (always consistent)
    
    # Base position for first dot below, depending on number of underlines
    # More negative = higher on page (closer to number)
    # Based on user's manual adjustments from bar 8
    FIRST_DOT_BELOW_NO_UNDERLINES = -3.3     # When note has no underlines (user set to ~-3.3)
    FIRST_DOT_BELOW_1_UNDERLINE = -3.2       # When note has 1 underline (user set to ~-3.2)
    FIRST_DOT_BELOW_2_UNDERLINES = -2.7      # When note has 2 underlines (estimated)
    FIRST_DOT_BELOW_3_UNDERLINES = -2.2      # When note has 3 underlines (estimated)
    
    # Underline offsets
    UNDERLINE_1_OFFSET = 0.40     # First underline
    UNDERLINE_2_OFFSET = -0.54    # Second underline - tight spacing
    UNDERLINE_3_OFFSET = -0.56    # Third underline - very close to second
    
    verse_offsets = {
        0: 2.75,  # 4th dot above (octave 8): 1.25 + 3*0.5
        1: 2.25,  # 3rd dot above (octave 7): 1.25 + 2*0.5
        2: 1.75,  # 2nd dot above (octave 6): 1.25 + 1*0.5
        3: 1.25,  # 1st dot above (octave 5): base at 1.25
        4: 0.0,   # Main number (with duration dashes) - LEFT-aligned
        5: UNDERLINE_1_OFFSET,  # 1st underline: 0.40
        6: UNDERLINE_2_OFFSET,  # 2nd underline: -0.54
        7: UNDERLINE_3_OFFSET,  # 3rd underline: -0.56
        # Verses 8-11 (dots below) will be calculated dynamically per note
        8: None,  # 1st dot below - will be set based on lowest element
        9: None,  # 2nd dot below - will be set based on lowest element
        10: None, # 3rd dot below - will be set based on lowest element
        11: None, # 4th dot below - will be set based on lowest element
    }
    
    # Parse and modify score
    tree = ET.parse(mscx_path)
    root = tree.getroot()
    
    # Add jianpu key signature
    first_measure = root.find('.//Measure')
    if first_measure is not None:
        staff_text = ET.Element('StaffText')
        eid = ET.SubElement(staff_text, 'eid')
        eid.text = 'jianpu_key_text'
        
        text_elem = ET.SubElement(staff_text, 'text')
        text_elem.text = f'1={converter.target_key}'
        
        voice = first_measure.find('voice')
        if voice is not None:
            voice.insert(0, staff_text)
    
    # Process each measure
    all_measures = root.findall('.//Measure')
    
    for measure_idx, (measure_elem, measure_notes) in enumerate(zip(all_measures, measures)):
        chords = measure_elem.findall('.//Chord')
        
        note_idx = 0
        for chord in chords:
            if note_idx >= len(measure_notes):
                break
            
            note = measure_notes[note_idx]
            
            # Skip grace notes
            if note.is_grace:
                note_idx += 1
                continue
            
            # Convert to jianpu
            jianpu = converter.convert_to_jianpu(note)
            
            # Parse octave_dots to determine which verses get dots
            # octave_dots is a string like '', '˙', '˙˙', '.', '..' etc
            # '˙' (U+02D9 DOT ABOVE) = dots above, '.' = dots below
            num_dots_above = jianpu.octave_dots.count('˙')
            num_dots_below = jianpu.octave_dots.count('.')
            
            # Calculate content for dot verses based on jianpu.octave_dots
            dot_above_4 = '·' if num_dots_above >= 4 else ' '  # verse 0: 4th dot above (octave 8)
            dot_above_3 = '·' if num_dots_above >= 3 else ' '  # verse 1: 3rd dot above (octave 7)
            dot_above_2 = '·' if num_dots_above >= 2 else ' '  # verse 2: 2nd dot above (octave 6)
            dot_above_1 = '·' if num_dots_above >= 1 else ' '  # verse 3: 1st dot above (octave 5)
            
            # For dots below, we need to calculate position based on the LOWEST element
            # Count underlines first to determine the lowest point
            num_underlines = 0
            if jianpu.rhythm_notation and '_' in jianpu.rhythm_notation:
                num_underlines = jianpu.rhythm_notation.count('_')
            
            dot_below_1 = '·' if num_dots_below >= 1 else ' '  # verse 8: 1st dot below (octave 3)
            dot_below_2 = '·' if num_dots_below >= 2 else ' '  # verse 9: 2nd dot below (octave 2)
            dot_below_3 = '·' if num_dots_below >= 3 else ' '  # verse 10: 3rd dot below (octave 1)
            dot_below_4 = '·' if num_dots_below >= 4 else ' '  # verse 11: 4th dot below (octave 0)
            
            # Extract accidental and format with MuseScore's <sup> tag
            has_accidental = False
            if not note.is_rest:
                scale_degree = jianpu.scale_degree
                if scale_degree.startswith('#'):
                    main_number = '<sup>♯</sup>' + scale_degree[1:]
                    has_accidental = True
                elif scale_degree.startswith('b'):
                    main_number = '<sup>♭</sup>' + scale_degree[1:]
                    has_accidental = True
                elif scale_degree.startswith('♮'):
                    main_number = '<sup>♮</sup>' + scale_degree[1:]
                    has_accidental = True
                elif scale_degree.startswith('𝄪'):
                    main_number = '<sup>𝄪</sup>' + scale_degree[1:]
                    has_accidental = True
                elif scale_degree.startswith('𝄫'):
                    main_number = '<sup>♭♭</sup>' + scale_degree[1:]
                    has_accidental = True
                else:
                    main_number = scale_degree
            else:
                main_number = '0'
            
            # Parse rhythm notation to separate underlines, duration dashes, and rhythm dots
            num_underlines = 0
            rhythm_dot = ''
            duration_dashes = ''
            
            if jianpu.rhythm_notation:
                # Count underlines
                if '_' in jianpu.rhythm_notation:
                    num_underlines = jianpu.rhythm_notation.count('_')
                
                # Check for rhythm dot (·) - this goes with the number
                # Note: rhythm dot is different from octave dots
                if '·' in jianpu.rhythm_notation:
                    rhythm_dot = ' ·'  # Add space before rhythm dot
                
                # Check for duration dashes (–) - these also go with the number
                if '–' in jianpu.rhythm_notation or '—' in jianpu.rhythm_notation or ('-' in jianpu.rhythm_notation and '_' not in jianpu.rhythm_notation):
                    duration_dashes = ' ' + jianpu.rhythm_notation.replace('_', '').replace('·', '').strip()
            
            # Build main_number with duration dashes and rhythm dot
            if duration_dashes:
                main_number = main_number + duration_dashes
            if rhythm_dot:
                main_number = main_number + rhythm_dot
            
            # Use regular underscore
            underline_1 = '_' if num_underlines >= 1 else ' '
            underline_2 = '_' if num_underlines >= 2 else ' '
            underline_3 = '_' if num_underlines >= 3 else ' '
            
            # Dot variables (dot_above_1-4, dot_below_1-4) were already set above
            # based on jianpu.octave_dots from the converter
            
            verses_content = [
                dot_above_4,   # verse 0: octave 8
                dot_above_3,   # verse 1: octave 7  
                dot_above_2,   # verse 2: octave 6
                dot_above_1,   # verse 3: octave 5
                main_number,   # verse 4: main number WITH duration dashes
                underline_1,   # verse 5: first underline (back to verse 5!)
                underline_2,   # verse 6: second underline
                underline_3,   # verse 7: third underline
                dot_below_1,   # verse 8: octave 3
                dot_below_2,   # verse 9: octave 2
                dot_below_3,   # verse 10: octave 1
                dot_below_4,   # verse 11: octave 0
            ]
            
            # Create all 12 verses with individual offsets
            for verse_num, content in enumerate(verses_content):
                lyrics = ET.Element('Lyrics')
                ET.SubElement(lyrics, 'no').text = str(verse_num)
                ET.SubElement(lyrics, 'syllabic').text = 'single'
                
                # Handle content with <sup> tags
                text_elem = ET.SubElement(lyrics, 'text')
                if '<sup>' in content and '</sup>' in content:
                    # Parse the superscript format: <sup>X</sup>Y
                    # Extract the superscript content and the rest
                    start_tag = content.index('<sup>') + 5
                    end_tag = content.index('</sup>')
                    sup_content = content[start_tag:end_tag]
                    after_sup = content[end_tag + 6:]  # After </sup>
                    
                    # Create <sup> element as child of <text>
                    sup_elem = ET.SubElement(text_elem, 'sup')
                    sup_elem.text = sup_content
                    sup_elem.tail = after_sup
                else:
                    # Plain text
                    text_elem.text = content
                
                # All verses same font size now
                ET.SubElement(lyrics, 'fontSize').text = '9'
                
                # Special handling for verse 4 (main number with duration dashes)
                # Left-align it so octave dots stay over the number, not centered over "number + dashes"
                if verse_num == 4:
                    ET.SubElement(lyrics, 'align').text = 'left'
                # Center-align underlines (verses 5-7) so they're centered under the number
                elif verse_num in [5, 6, 7]:
                    ET.SubElement(lyrics, 'align').text = 'center'
                
                # Apply Y offset
                offset = ET.SubElement(lyrics, 'offset')
                
                # For verse 4 with accidentals:
                # - Shift left (negative X) so the NUMBER stays centered (accidental sticks out left)
                # - Shift up (negative Y) to align baselines
                if verse_num == 4 and has_accidental:
                    offset.set('x', '-0.3')  # Shift left so number portion stays centered
                    adjusted_y = verse_offsets[verse_num] - 0.35  # Shift up by 0.35
                    offset.set('y', str(adjusted_y))
                # For verses 8-11 (dots below), calculate position based on number of underlines
                elif verse_num >= 8 and verse_num <= 11:
                    dot_number = verse_num - 8  # 0 for verse 8, 1 for verse 9, etc.
                    
                    # Choose base position based on number of underlines
                    if num_underlines == 0:
                        base_dot_position = FIRST_DOT_BELOW_NO_UNDERLINES
                    elif num_underlines == 1:
                        base_dot_position = FIRST_DOT_BELOW_1_UNDERLINE
                    elif num_underlines == 2:
                        base_dot_position = FIRST_DOT_BELOW_2_UNDERLINES
                    else:  # num_underlines >= 3
                        base_dot_position = FIRST_DOT_BELOW_3_UNDERLINES
                    
                    # Stack dots with consistent spacing
                    dots_below_offset = base_dot_position + (dot_number * DOT_SPACING)
                    
                    offset.set('x', '-0.15')  # Shift octave dots slightly left
                    offset.set('y', str(dots_below_offset))
                # For verses 0-3 (dots above), add small left shift
                elif verse_num >= 0 and verse_num <= 3:
                    offset.set('x', '-0.15')  # Shift octave dots slightly left
                    offset.set('y', str(verse_offsets[verse_num]))
                else:
                    offset.set('x', '0')
                    offset.set('y', str(verse_offsets[verse_num]))
                
                chord.append(lyrics)
            
            note_idx += 1
    
    # Write modified XML
    tree.write(mscx_path, encoding='UTF-8', xml_declaration=True)
    
    # Repackage as .mscz
    with zipfile.ZipFile(output_path, 'w', zipfile.ZIP_DEFLATED) as zip_out:
        for root_dir, dirs, files in os.walk(temp_dir):
            for file in files:
                file_path = os.path.join(root_dir, file)
                arcname = os.path.relpath(file_path, temp_dir)
                zip_out.write(file_path, arcname)
    
    # Cleanup
    shutil.rmtree(temp_dir)
    
    print(f"\nHybrid version created: {output_path}")
    print(f"  - Dot spacing: 0.6 (relaxed)")
    print(f"  - Underline spacing: 0.1 (extremely tight)")
    print(f"  - Underline start: 0.2 below number (very close)")
    print(f"  - Key: 1={converter.target_key}")


def main():
    import sys
    
    input_file = sys.argv[1] if len(sys.argv) >= 2 else "TwinkleTwinkleLittleStarCipherTest.mscz"
    
    base_name = os.path.splitext(input_file)[0]
    
    print("="*60)
    print("Generating jianpu with individual verse offsets")
    print("="*60)
    print("\nVerse positioning:")
    print("  Dots above:  0.6 spacing (relaxed)")
    print("  Main number: reference point")
    print("  Underlines:  0.1 spacing, start at 0.2 below number (extremely tight)")
    print("  Dots below:  0.6 spacing (relaxed)")
    print()
    
    add_jianpu_individual_offsets(input_file, f"{base_name}_individual_offsets.mscz", None)
    
    print("\n" + "="*60)
    print("Done!")
    print("="*60)


if __name__ == '__main__':
    main()
