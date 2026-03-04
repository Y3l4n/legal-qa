import re
import tiktoken
from pathlib import Path


def count_tokens(text, encoding_name="cl100k_base"):
    encoding = tiktoken.get_encoding(encoding_name)
    return len(encoding.encode(text))


def analyze_text_file(file_path, encoding_name="cl100k_base"):
    """
    Analyze a single text file for tokens, characters, and section counts.
    
    Returns a dictionary with:
    - token_count: number of tokens
    - char_count: number of characters
    - chapter_count: number of "Chương" sections
    - section_count: number of "Mục" sections
    - article_count: number of "Điều" sections
    """
    # Regex patterns for sections
    chapter_pattern = re.compile(r'^Chương\s+[IVXLCDM]+', re.IGNORECASE | re.MULTILINE)
    section_pattern = re.compile(r'^Mục\s+\d+', re.IGNORECASE | re.MULTILINE)
    article_pattern = re.compile(r'^Điều\s+\d+\.', re.IGNORECASE | re.MULTILINE)
    
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Count tokens
    token_count = count_tokens(content, encoding_name)
    
    # Count characters
    char_count = len(content)
    
    # Count sections
    chapter_count = len(chapter_pattern.findall(content))
    section_count = len(section_pattern.findall(content))
    article_count = len(article_pattern.findall(content))
    
    return {
        "file_name": Path(file_path).name,
        "token_count": token_count,
        "char_count": char_count,
        "chapter_count": chapter_count,
        "section_count": section_count,
        "article_count": article_count
    }


def analyze_directory(input_dir, encoding_name="cl100k_base", verbose=True):
    """
    Analyze all .txt files in a directory for tokens, characters, and section counts.
    
    Args:
        input_dir: Path to directory containing .txt files
        encoding_name: Tiktoken encoding name (default: cl100k_base)
        verbose: Print detailed output
    
    Returns:
        List of analysis results for each file
    """
    input_path = Path(input_dir)
    txt_files = list(input_path.glob("*.txt"))
    
    if verbose:
        print(f"Found {len(txt_files)} .txt files in {input_dir}")
        print("=" * 100)
    
    results = []
    totals = {
        "token_count": 0,
        "char_count": 0,
        "chapter_count": 0,
        "section_count": 0,
        "article_count": 0
    }
    
    for txt_file in txt_files:
        try:
            analysis = analyze_text_file(str(txt_file), encoding_name)
            results.append(analysis)
            
            # Accumulate totals
            for key in totals:
                totals[key] += analysis[key]
            
            if verbose:
                print(f"\nFile: {analysis['file_name']}")
                print(f"  Tokens: {analysis['token_count']:,}")
                print(f"  Characters: {analysis['char_count']:,}")
                print(f"  Chương (Chapters): {analysis['chapter_count']}")
                print(f"  Mục (Sections): {analysis['section_count']}")
                print(f"  Điều (Articles): {analysis['article_count']}")
                
        except Exception as e:
            print(f"ERROR processing {txt_file.name}: {e}")
            results.append({
                "file_name": txt_file.name,
                "error": str(e)
            })
    
    if verbose:
        print("\n" + "=" * 100)
        print("SUMMARY")
        print("=" * 100)
        print(f"Total files analyzed: {len(results)}")
        print(f"Total tokens: {totals['token_count']:,}")
        print(f"Total characters: {totals['char_count']:,}")
        print(f"Total Chương (Chapters): {totals['chapter_count']}")
        print(f"Total Mục (Sections): {totals['section_count']}")
        print(f"Total Điều (Articles): {totals['article_count']}")
    
    return results, totals


if __name__ == "__main__":
    # Analyze directory for tokens, characters, and sections
    input_dir = "c:/Users/Admin/Downloads/water/z-report-stuff/land-law-2"
    results, totals = analyze_directory(input_dir)