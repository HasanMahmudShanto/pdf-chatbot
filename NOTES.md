# Extraction Notes (7 Dec)

- In `inspect_pdf.py`, when the script extracted the raw text without using the `find_tables()` function, the table clearly broke down and the output became unreadable. Each value loses its row and column, so the chatbot may not be able to find or locate the answer. The `find_tables()` function does the heavy lifting by properly separating the table's rows and columns, which makes it readable.
- On page 47 too, the table structure breaks without `find_tables()`. However, even the output from `find_tables()` is messy: long cells wrap onto extra rows and some words are split (e.g. "neigh-" / "bours"). It is much more readable than before, but it needs some data cleaning before I can use it.
- The code still can't properly read figures. It is unable to capture the decision tree on page 33 because the arrows are not visible in the raw extraction. The labels come out, but not the connections between them.
- Formulas and equations are also slightly affected by raw extraction. Simple inline formulas tend to survive (e.g. `40 + 210 − 30 = 220`), but fractions such as the sigmoid (p. 20) and Bayes' theorem (p. 11) lose their structure, because the numerator and denominator end up on separate lines.

# Extractor Notes (8 Dec)

## What extract.py does
- The script goes through all 48 pages once and saves everything into `data/extracted.json` in three lists: text blocks, tables and figures. Every item has its PDF page and section, so later the chatbot can show where an answer came from.
- Result: 359 text blocks, 15 tables and 18 figures. This matches the task, which says the book has 15 tables and 18 figures.

## Tables
- I only accept a table if the page has a "Table X.Y.Z." caption. Without this check, `find_tables()` also picked up the contents pages (pages 3 and 4) as tables, because the dotted lines look like a grid to it.
- Each table is matched to the nearest caption above it, so it gets the right label and caption.
- Cleaning steps after `find_tables()`:
  - A header written on two lines ("Interpret-" / "ability") is merged into one header.
  - A body row that wrapped onto the next line ("k-nearest neigh-" / "bours") is merged back into the row above.
  - A column that is empty in every body row is just a piece of a wrapped header ("Scales" / "to" / "big data"), so it is removed and its text joined to the column on its left.
- To repair split words, the script checks the book's own vocabulary. If the hyphenated word exists somewhere in the book (like "high-dimensional"), the hyphen stays. If not, it was only a line-break hyphen, so it is removed ("neigh-" + "bours" = "neighbours").
- Each table is saved both as rows and as a markdown table, so the rows and columns stay together.

## Figures
- All figures in this book are vector drawings, not image files, so there is nothing to "extract" directly. Instead, the script finds each "Figure X.Y.Z." caption and crops the area between the paragraph above it and the caption, and saves it as a PNG.
- The words drawn inside the figure (like "Income above 40k?") are saved with the figure and removed from the normal text, so plot numbers don't pollute the text chunks.
- I checked all 18 crops by eye, and every figure was cropped correctly.

## Sections
- Section headings are found by font size: chapter titles are above 20pt, section headings are about 14pt, and normal text is about 10pt.
- A table or figure takes its section from its own number (Figure 3.4.1 belongs to section 3.4), not from where it is printed. Figure 3.4.1 is printed on the page where section 3.5 starts, so using its position gave the wrong section.

## Formulas
- A text block is marked `has_formula` if it uses the LaTeX maths fonts or has an equation number like "(4.1.1)". This lets me tag those chunks as type "formula" later.

## Problems I found
1. Table A.1.1's header first came out as "Scales big data to" because I merged the header rows before removing the empty column. Fixed by changing the order.
2. Table 5.3.1 (confusion matrix) has a two-level header, and `find_tables()` squashed "Positive" and "Negative" into one cell. No simple rule could fix it, so I corrected it by hand in `MANUAL_TABLES` after checking the PDF. This is 1 of the 15 tables.
3. Figure 3.4.1 was given section 3.5 because of its position. Fixed by using the figure number.