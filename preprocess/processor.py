import re
import json
import tiktoken
from pathlib import Path

def parse_file(file_path):
    doc_meta = {}
    current_chapter = {"index": None, "name": None}
    current_section = {"index": None, "name": None}
    current_article = {"index": None, "name": None, "content": []}
    
    # Regex patterns
    chapter_pattern = re.compile(r'^(Chương\s+[IVXLCDM]+)$', re.IGNORECASE) 
    section_pattern = re.compile(r'^(Mục\s+\d+)\.?\s*(.*)', re.IGNORECASE)
    article_header_pattern = re.compile(r'^(Điều\s+\d+)\.\s*(.*)', re.IGNORECASE) 
    
    with open(file_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
        
        doc_meta['doc_type'] = lines[0].strip()
        doc_meta['doc_name'] = lines[1].strip()
        
        i = 2
        while i < len(lines):
            line = lines[i].strip()
            i += 1
            
            if not line: 
                continue
            
            # check chuong
            if chapter_pattern.match(line):
                if current_article['index']:
                    yield _create_article_object(doc_meta, current_chapter, current_section, current_article)
                    current_article = {"index": None, "name": None, "content": []}
                
                current_chapter['index'] = line
                
                while i < len(lines):
                    next_line = lines[i].strip()
                    i += 1
                    if next_line:
                        current_chapter['name'] = next_line
                        break
                
                current_section = {"index": None, "name": None}
                continue 
            
            # check muc
            match_sec = section_pattern.match(line)
            if match_sec:
                if current_article['index']:
                    yield _create_article_object(doc_meta, current_chapter, current_section, current_article)
                    current_article = {"index": None, "name": None, "content": []}
                current_section['index'] = match_sec.group(1)
                current_section['name'] = match_sec.group(2)
                continue
            
            # check dieu
            match_art = article_header_pattern.match(line)
            if match_art:
                if current_article['index']:
                    yield _create_article_object(doc_meta, current_chapter, current_section, current_article)
                
                # start new
                current_article['index'] = match_art.group(1)
                current_article['name'] = match_art.group(2)
                current_article['content'] = []
                continue
            
            # contents
            if current_article['index']:
                current_article['content'].append(line)
                
        # dieu cuoi        
        if current_article['index']:
            yield _create_article_object(doc_meta, current_chapter, current_section, current_article)
            
def _create_article_object(doc, chap, sec, art):
    full_text = "\n".join(art['content'])
    return {
        "text": full_text,
        "metadata": {
            "doc": f"{doc['doc_type']} {doc['doc_name']}",
            "chapter": f"{chap['index']}: {chap.get('name', '')}",
            "section": f"{sec['index']}: {sec['name']}" if sec['index'] else None,
            "article_id": f"{art['index']}: {art['name']}"
        }
    }

def count_tokens(text, encoding_name="cl100k_base"):
    encoding = tiktoken.get_encoding(encoding_name)
    return len(encoding.encode(text))

def split_text_by_tokens(text, max_tokens, encoding_name="cl100k_base"):

    encoding = tiktoken.get_encoding(encoding_name)
    tokens = encoding.encode(text)
    
    if len(tokens) <= max_tokens:
        return [text]
    
    chunks = []
    current_start = 0
    
    while current_start < len(tokens):
        current_end = min(current_start + max_tokens, len(tokens))
        
        if current_end < len(tokens):
            chunk_text = encoding.decode(tokens[current_start:current_end])
            
            # Try to find the last sentence boundary
            last_boundary = -1
            for boundary_char in ['\n', '.', '!', '?', ';']:
                pos = chunk_text.rfind(boundary_char)
                if pos > len(chunk_text) * 0.5:
                    if pos > last_boundary:
                        last_boundary = pos
            
            if last_boundary > 0:
                chunk_text = chunk_text[:last_boundary + 1]
                chunk_tokens = encoding.encode(chunk_text)
                current_end = current_start + len(chunk_tokens)
        
        chunk_text = encoding.decode(tokens[current_start:current_end])
        chunks.append(chunk_text.strip())
        current_start = current_end
    
    return [c for c in chunks if c]

def separate_long_articles(data, max_tokens, encoding_name="cl100k_base"):
    
    result = []
    for entry in data:
        text = entry.get("text", "")
        metadata = entry.get("metadata", {}).copy()
        article_id = metadata.pop("article_id", None)
        
        token_count = count_tokens(text, encoding_name)
        
        if token_count <= max_tokens:
            new_entry = {
                "text": text,
                "metadata": {
                    **metadata,
                    "parent_links": article_id
                }
            }
            result.append(new_entry)
        else:
            chunks = split_text_by_tokens(text, max_tokens, encoding_name)
            
            for chunk in chunks:
                new_entry = {
                    "text": chunk,
                    "metadata": {
                        **metadata,
                        "parent_links": article_id
                    }
                }
                result.append(new_entry)
    
    return result

def _get_grouping_key(entry):

    metadata = entry.get("metadata", {})
    doc = metadata.get("doc", "")
    chapter = metadata.get("chapter", "")
    section = metadata.get("section") # co the co hoac ko
    
    if section is not None:
        return (doc, chapter, section)
    else:
        return (doc, chapter, None)
    

def _create_merged_entry(texts, parent_links, metadata, token_count, min_tokens):
    
    merged_text = "\n".join(texts)

    # Remove duplicates while preserving order
    seen = set()
    unique_parent_links = []
    for link in parent_links:
        if link not in seen:
            seen.add(link)
            unique_parent_links.append(link)
    
    is_merged = len(texts) > 1 or len(unique_parent_links) > 1
    
    if token_count < min_tokens and len(unique_parent_links) == 1:
        is_merged = False
    
    if is_merged:
        article_ids = unique_parent_links
    else:
        article_ids = unique_parent_links[0] if unique_parent_links else None
    
    return {
        "text": merged_text,
        "metadata": {
            **metadata,
            "article_ids": article_ids,
            "is_merged": is_merged
        }
    }
    
def _merge_group(entries,
                 min_tokens, max_tokens,
                 encoding_name="cl100k_base"):

    if not entries:
        return []
    
    result = []
    buffer_texts = []
    buffer_parent_links = []
    buffer_token_count = 0
    buffer_metadata = None
    
    for entry in entries:
        text = entry.get("text", "")
        metadata = entry.get("metadata", {})
        parent_links = metadata.get("parent_links")
        token_count = count_tokens(text, encoding_name)
        
        if buffer_metadata is None:
            buffer_metadata = {k: v for k, v in metadata.items() if k != "parent_links"}
        
        if buffer_token_count + token_count > max_tokens and buffer_texts:
            merged_entry = _create_merged_entry(buffer_texts, buffer_parent_links, buffer_metadata, buffer_token_count, min_tokens)
            result.append(merged_entry)
            
            buffer_texts = []
            buffer_parent_links = []
            buffer_token_count = 0
        
        buffer_texts.append(text)
        if isinstance(parent_links, list):
            buffer_parent_links.extend(parent_links)
        else:
            buffer_parent_links.append(parent_links)
        buffer_token_count += token_count
    
    if buffer_texts:
        merged_entry = _create_merged_entry(buffer_texts, buffer_parent_links, buffer_metadata, buffer_token_count, min_tokens)
        result.append(merged_entry)
    
    return result

def merge_short_articles(data,
                        min_tokens, max_tokens,
                        encoding_name="cl100k_base"):
    
    if not data:
        return []
    
    groups = {}
    group_order = []
    
    for entry in data:
        key = _get_grouping_key(entry)
        if key not in groups:
            groups[key] = []
            group_order.append(key)
        groups[key].append(entry)
    
    result = []
    
    for key in group_order:
        group_entries = groups[key]
        result.extend(_merge_group(group_entries, min_tokens, max_tokens, encoding_name))
    
    return result

def clean_text_newlines(data):
    result = []
    for entry in data:
        text = entry.get("text", "")
        # Replace newlines with spaces and collapse multiple spaces
        cleaned_text = " ".join(text.split())
        result.append({
            "text": cleaned_text,
            "metadata": entry.get("metadata", {})
        })
    return result


# processing

def process_single_file(
    input_txt_path,
    output_json_path,
    min_tokens=512,
    max_tokens=1024,
    encoding_name="cl100k_base",
    verbose=True
):
    parsed_data = list(parse_file(input_txt_path))
    separated_data = separate_long_articles(parsed_data, max_tokens, encoding_name)
    merged_data = merge_short_articles(separated_data, min_tokens, max_tokens, encoding_name)
    final_data = clean_text_newlines(merged_data)
    
    with open(output_json_path, 'w', encoding='utf-8') as f:
        json.dump(final_data, f, ensure_ascii=False, indent=2)
        
    print(f"Output saved to: {output_json_path}")
    
    if verbose:
        _print_statistics(final_data, encoding_name)
        
    return final_data

def _print_statistics(data, encoding_name: str = "cl100k_base"):
    """Print statistics about the processed data."""
    if not data:
        print("  No data to analyze.")
        return
    
    token_counts = [count_tokens(entry.get("text", ""), encoding_name) for entry in data]
    merged_count = sum(1 for entry in data if entry.get("metadata", {}).get("is_merged", False))
    
    print(f"\n  === Statistics ===")
    print(f"  Total entries: {len(data)}")
    print(f"  Merged entries: {merged_count}")
    print(f"  Non-merged entries: {len(data) - merged_count}")
    print(f"  Min tokens: {min(token_counts)}")
    print(f"  Max tokens: {max(token_counts)}")
    print(f"  Avg tokens: {sum(token_counts) / len(token_counts):.2f}")
    

def process_directory(
    input_dir,
    output_dir,
    min_tokens=512,
    max_tokens=1024,
    encoding_name="cl100k_base",
    verbose=True,
    merge_output=True,
    merged_filename="merged_all.json"
):

    input_path = Path(input_dir)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    results = {}
    txt_files = list(input_path.glob("*.txt"))

    if verbose:
        print(f"Found {len(txt_files)} .txt files in {input_dir}")
        print("=" * 60)
    
    for txt_file in txt_files:
        output_file = output_path / f"{txt_file.stem}.json"
        
        try:
            data = process_single_file(
                str(txt_file),
                str(output_file),
                min_tokens,
                max_tokens,
                encoding_name,
                verbose
            )
            results[txt_file.name] = data
        except Exception as e:
            print(f"  ERROR processing {txt_file.name}: {e}")
            results[txt_file.name] = []
        
        if verbose:
            print("-" * 60)
    
    if verbose:
        print(f"\nProcessed {len(results)} files")
    
    # Merge all outputs into a single JSON file
    if merge_output:
        merge_json_files(output_dir, merged_filename, verbose)
    
    return results

def merge_json_files(json_dir,output_filename,verbose=True):
    
    json_path = Path(json_dir)
    merged_data = []
    
    json_files = sorted(json_path.glob("*.json"))
    # Exclude the merged file itself if it exists
    json_files = [f for f in json_files if f.name != output_filename]
    
    if verbose:
        print(f"\nMerging {len(json_files)} JSON files...")
    
    for json_file in json_files:
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if isinstance(data, list):
                    merged_data.extend(data)
                else:
                    merged_data.append(data)
            if verbose:
                print(f"  Added {len(data) if isinstance(data, list) else 1} entries from {json_file.name}")
        except Exception as e:
            print(f"  ERROR reading {json_file.name}: {e}")
    
    # Save merged file
    merged_output_path = json_path / output_filename
    with open(merged_output_path, 'w', encoding='utf-8') as f:
        json.dump(merged_data, f, ensure_ascii=False, indent=2)
    
    if verbose:
        print(f"\nMerged output saved to: {merged_output_path}")
        print(f"Total entries in merged file: {len(merged_data)}")
    
    return merged_data

if __name__ == "__main__":
    # Configuration
    MIN_TOKENS = 512
    MAX_TOKENS = 1024
    
    # Example 1: Process a single file
    # input_txt = "c:/Users/Admin/Downloads/demo_copy/land-law-2/88_2024_ND-CP_600715.txt"
    # output_json = "c:/Users/Admin/Downloads/demo_copy/prep/preprocess/output_unified.json"
    
    # process_single_file(input_txt, output_json, MIN_TOKENS, MAX_TOKENS)
    
    # Example 2: Process entire directory (uncomment to use)
    input_dir = "c:/Users/Admin/Downloads/flow/land-law-2"
    output_dir = "c:/Users/Admin/Downloads/flow/land-law-procs"
    
    # Default behavior (process all files then merges it into 1 large json in output_dir)
    process_directory(input_dir, output_dir, MIN_TOKENS, MAX_TOKENS)
    # Creates: merged_all.json in output_dir
    
    # Process without merging (will return all json files in directory)
    # process_directory(input_dir, output_dir, merge_output=False)