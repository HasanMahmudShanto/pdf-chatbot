"""
Step 1: look at what the computer actually "sees" in the PDF.
Run:  python inspect_pdf.py 18 33
"""
import sys
import pymupdf as fitz  # PyMuPDF, the PDF-reading library

PDF_PATH = "data/Machine_Learning_Essentials.pdf"

doc = fitz.open(PDF_PATH)                       # open the PDF
print(f"Pages in the PDF: {len(doc)}")

# which pages to look at: from the command line, or 18 and 33 by default
pages = [int(p) for p in sys.argv[1:]] or [18, 33]

for page_no in pages:                           # page_no is the PDF page, 1 to 48
    page = doc[page_no - 1]                     # Python counts from 0, so page 18 is doc[17]
    print("\n" + "=" * 70)
    print(f"PDF PAGE {page_no}")
    print("=" * 70)

    # 1) the plain text, exactly as a naive chatbot would get it
    print("\n--- PLAIN TEXT ---")
    print(page.get_text())

    # 2) tables that PyMuPDF can detect (rows and columns kept)
    tables = page.find_tables()
    print(f"--- TABLES FOUND: {len(tables.tables)} ---")
    for t in tables.tables:
        for row in t.extract():                 # each row is a list of cells
            print(row)
        print()

    # 3) vector drawings = lines/boxes/curves. Figures in this book are made of these.
    drawings = page.get_drawings()
    print(f"--- VECTOR DRAWING PIECES ON THIS PAGE: {len(drawings)} ---")