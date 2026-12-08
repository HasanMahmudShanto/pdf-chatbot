# AI Usage Log

## 7 Dec 2026
- Used Claude to read the task, make a plan, and check the plan against the requirements.
- Claude wrote `scripts/inspect_pdf.py`. I ran it and read the output for pages 18, 33, 47.

## 8 Dec 2026
- Used Gemini (gemini-3.5-flash-lite) to describe the 18 figures. Claude wrote describe_figures.py.
- AI mistake: Gemini said the Entropy and Gini curves in Figure 7.1.2 cross near p = 0.35 and 0.65. I checked the image and they never cross (they only touch at 0, 0.5 and 1). I fixed the description by hand.
- AI mistake: Claude's script used the model "gemini-2.5-flash", which is no longer available. I found it from the 404 error and switched to gemini-3.5-flash-lite through .env.