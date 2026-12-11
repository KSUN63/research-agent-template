# A roadmap figure shows the hypotheses, their verdicts and the way to the end goal

Used in: the README figure `docs/assets/hypothesis-map.png` of the research agent template,
2026-11-30, drawn by `diagnostics/workflow-figures/build_figures.py` there. Status: draft

## When to use it

Use it when a reader must understand in one look which ideas were tested, which held, and
what is left before the end goal: the first slide of a talk, the top of a report, a
progress update. It does not replace the research map (`/notebook`), which holds the
evidence; the figure tells the story and the map lets a reader check it.

## Steps

1. Build the map with `python3 tools/notebook.py build` and read the verdicts from it.
2. Choose at most six nodes: the hypotheses that changed the plan, one dead end, and the
   open step nearest to the end goal. Leave out steps that only set up tools.
3. Draw left to right, end goal on the right. One box per hypothesis, its verdict as the
   colour (confirmed green, contradicted red, undecided amber, open grey), and its claim as
   one short sentence inside the box.
4. Mark a revision as a new box joined to the old one, so that the dead end stays visible.
5. Add one number per box that a reader would ask for, with the record it comes from.
6. Write the caption as a full sentence that states the finding, not the topic.
7. Save the source of the figure (the script or the SVG) beside the image, so it can be
   redrawn when a verdict changes.

## What made it work

- The figure was drawn by a script (matplotlib), not by hand, so it can be redrawn when a
  verdict changes. The script measured each label after drawing and failed when one
  overflowed its box, which caught labels that looked fine in the code.
- Colour carried the verdict, so the text inside each box stayed short.

## Known limits

- The template's figure is an illustration: its hypotheses and verdicts are not data. The
  procedure has not yet been used on a project's real records (`not-verified`).
- The overflow check does not detect two boxes that overlap; the figure was also inspected
  by eye.
- Not tested with more than about eight boxes; above that the map is the better view.
- The colours have not been checked for colour-blind readers.
