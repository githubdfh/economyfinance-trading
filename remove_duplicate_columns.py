import pandas as pd
import re
import os
def detect_url_columns(df):
    """Identify columns that contain URL-like patterns"""
    url_pattern = re.compile(r'https?://\S+', re.IGNORECASE)
    url_columns = []
    
    for col in df.columns:
        # Skip if the column name itself is '原文链接'
        if col == '原文链接':
            continue
            
        # Sample first non-empty value
        sample_val = df[col].dropna().iloc[0] if not df[col].empty else ""
        
        # Check if values match URL pattern
        if isinstance(sample_val, str) and url_pattern.search(sample_val):
            url_columns.append(col)
            
    return url_columns
def process_excel_file(file_path):
    # Read Excel file
    df = pd.read_excel(file_path)
    
    # Check if correct header exists
    has_correct_header = '原文链接' in df.columns
    
    # Detect URL-like columns without correct header
    duplicate_columns = detect_url_columns(df)
    
    # Remove columns missing the correct header
    for col in duplicate_columns:
        df.drop(col, axis=1, inplace=True)
    
    # Save back to file
    df.to_excel(file_path, index=False)
    print(f"Processed {os.path.basename(file_path)}. Removed {len(duplicate_columns)} duplicate columns.")

if __name__ == "__main__":
    # Process all Excel files in the data directory
    for file in os.listdir("数据"):
        if file.endswith(".xlsx") and not file.startswith("~$"):
            process_excel_file(os.path.join("数据", file))