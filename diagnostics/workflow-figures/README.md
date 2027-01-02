# diagnostics/workflow-figures

The two README figures, `docs/assets/workflow.gif` and `docs/assets/hypothesis-map.png`, are
built here. They use the colors of the reasonedtx.com stylesheet, which were read on
2026-11-30.

| File | Content |
| --- | --- |
| `build_figures.py` | Draws both figures with matplotlib and writes them to `out/`. Every label that must sit inside a box is measured after drawing, and the script fails when one overflows. A negative control first shows that the measurement finds a label that is too wide. |
| `output.txt` | The recorded output of the run of 2027-01-01, which rebuilt both figures for approval by task: 56 frames, 13.0 seconds, and no label that overflows its box. |
| `git show v0.0.2:diagnostics/workflow-figures/output.txt` | The recorded output of the first version of the figures, in the tag. That animation showed one step that the user approved by itself. |
| `out/` | The figures of the last run, not tracked by git. Copy them to `docs/assets/` after a change. |

```bash
uvx --with matplotlib --with pillow python diagnostics/workflow-figures/build_figures.py
cp diagnostics/workflow-figures/out/* docs/assets/
```

The fonts are Avenir Next, Helvetica Neue and Menlo from macOS, with DejaVu as the fallback
for the arrow and prime glyphs. On a machine without the macOS fonts the figures render in
DejaVu and look different. The overflow check measures text against boxes only. It does not
check that two boxes do not overlap, so the frames were also inspected by eye. The figures
are illustrations, and the hypotheses, verdicts and gauge levels in them are not data.
