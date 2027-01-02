#!/usr/bin/env python3
"""Build the README workflow figures in the colours of reasonedtx.com.

The script writes two files. ``workflow.gif`` animates one task: the user approves it with
one answer, three steps then go around five stages without the user, and the user accepts
the task once. Beside it, hypotheses are confirmed or contradicted while a gauge climbs
toward the end goal. ``hypothesis-map.png`` draws one illustrative project as a path of hypotheses
toward the end goal. Each label that is declared to sit inside a box is measured after
drawing, and the script fails when a label overflows its box. A negative control first
shows that this measurement detects an overflow.

Usage: ``uvx --with matplotlib --with pillow python diagnostics/workflow-figures/build_figures.py [OUT_DIR]``
"""

from __future__ import annotations

import io
import math
import sys
import textwrap
from dataclasses import dataclass, field
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch  # noqa: E402
from PIL import Image  # noqa: E402

HERE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Palette:
    """Colours taken from the stylesheet of reasonedtx.com on 2026-11-30."""

    canvas: str = "#f1f2ee"  # --palette-mist
    paper: str = "#fafaf8"  # --palette-paper
    surface: str = "#ffffff"  # --palette-surface
    line: str = "#dfe4e9"
    ink: str = "#11151a"  # --palette-ink
    muted: str = "#5d6771"  # --palette-muted
    teal: str = "#0e9e8a"  # --palette-teal
    teal_ink: str = "#0b7d6d"  # --palette-teal-ink
    teal_wash: str = "#e3f7f3"  # --palette-teal-wash
    teal_bright: str = "#3fd0bb"  # --palette-teal-bright
    peri: str = "#5b7bd5"  # --palette-periwinkle
    peri_ink: str = "#4462b8"  # --palette-periwinkle-ink
    peri_wash: str = "#e8edfb"  # --palette-periwinkle-wash
    green: str = "#3f9e63"
    red: str = "#d4584a"
    amber: str = "#c89b2a"


P = Palette()
SANS = ["Helvetica Neue", "DejaVu Sans"]
DISPLAY = ["Avenir Next", "DejaVu Sans"]
MONO = ["Menlo", "DejaVu Sans Mono"]
VERDICT_COLOURS = {"confirmed": P.green, "contradicted": P.red, "undecided": P.amber, "open": P.muted}


def blend(colour: str, onto: str, amount: float) -> str:
    """Return ``colour`` mixed onto ``onto``; ``amount`` 1 gives ``colour`` and 0 gives ``onto``."""
    a = [int(colour[i : i + 2], 16) for i in (1, 3, 5)]
    b = [int(onto[i : i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x * amount + y * (1 - amount)):02x}" for x, y in zip(a, b))


def ease(t: float) -> float:
    """Return a smooth ease-in-out of ``t`` clipped to the range 0 to 1."""
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


@dataclass
class Canvas:
    """A matplotlib figure addressed in pixels, with y pointing down.

    The canvas records every label that must stay inside a box, so that
    :meth:`overflows` can report the labels that do not fit.
    """

    width: int
    height: int
    scale: float = 1.0
    background: str = P.canvas
    _boxed: list[tuple[object, tuple[float, float, float, float], str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0 or self.scale <= 0:
            raise ValueError("The canvas needs a positive width, height and scale.")
        self.fig = plt.figure(figsize=(self.width / 100, self.height / 100), dpi=100 * self.scale)
        self.fig.patch.set_facecolor(self.background)
        self.ax = self.fig.add_axes((0, 0, 1, 1))
        self.ax.set_xlim(0, self.width)
        self.ax.set_ylim(self.height, 0)
        self.ax.axis("off")

    def box(self, x: float, y: float, w: float, h: float, fill: str, edge: str | None = None,
            radius: float = 10, lw: float = 1.4, dashed: bool = False, alpha: float = 1.0) -> None:
        """Draw a rounded rectangle with its top-left corner at ``(x, y)``."""
        self.ax.add_patch(FancyBboxPatch(
            (x, y), w, h, boxstyle=f"round,pad=0,rounding_size={radius}", facecolor=fill,
            edgecolor=edge or "none", linewidth=lw, linestyle=(0, (4, 3)) if dashed else "-", alpha=alpha))

    def text(self, x: float, y: float, s: str, size: float = 13, colour: str = P.ink,
             family: str | list[str] = SANS, weight: str = "normal", ha: str = "left", va: str = "baseline",
             alpha: float = 1.0, within: tuple[float, float, float, float] | None = None) -> None:
        """Write ``s`` at ``(x, y)`` with a size in pixels; ``within`` is the box it must fit."""
        label = self.ax.text(x, y, s, fontsize=size * 0.72, color=colour, family=family,
                             weight=weight, ha=ha, va=va, alpha=alpha)
        if within is not None:
            self._boxed.append((label, within, s))

    def arrow(self, start: tuple[float, float], end: tuple[float, float], colour: str = P.muted,
              lw: float = 1.6, rad: float = 0.0, dashed: bool = False, head: float = 9) -> None:
        """Draw an arrow from ``start`` to ``end``; ``rad`` bends it."""
        self.ax.add_patch(FancyArrowPatch(
            start, end, connectionstyle=f"arc3,rad={rad}", arrowstyle=f"-|>,head_length={head / 10},head_width={head / 20}",
            color=colour, linewidth=lw, linestyle=(0, (4, 3)) if dashed else "-", mutation_scale=10))

    def circle(self, x: float, y: float, r: float, fill: str, edge: str | None = None,
               lw: float = 1.6, dashed: bool = False, alpha: float = 1.0) -> None:
        """Draw a circle of radius ``r`` centred on ``(x, y)``."""
        self.ax.add_patch(Circle((x, y), r, facecolor=fill, edgecolor=edge or "none", linewidth=lw,
                                 linestyle=(0, (3, 2)) if dashed else "-", alpha=alpha))

    def chip(self, x: float, y: float, verdict: str, alpha: float = 1.0) -> float:
        """Draw a verdict pill whose right edge is at ``x``, and return its width."""
        colour = VERDICT_COLOURS[verdict]
        width = 14 + 6.6 * len(verdict)
        self.box(x - width, y, width, 20, blend(colour, P.surface, 0.14), None, radius=10, alpha=alpha)
        self.text(x - width / 2, y + 14.5, verdict, 11, colour, weight="bold", ha="center", alpha=alpha)
        return width

    def overflows(self) -> list[str]:
        """Return each boxed label that extends past its box, measured on the drawn figure."""
        renderer = self.fig.canvas.get_renderer()
        inverse = self.ax.transData.inverted()
        found = []
        for label, (x, y, w, h), s in self._boxed:
            extent = label.get_window_extent(renderer)
            (x0, y0), (x1, y1) = inverse.transform([(extent.x0, extent.y0), (extent.x1, extent.y1)])
            left, right, top, bottom = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
            if left < x - 0.5 or right > x + w + 0.5 or top < y - 0.5 or bottom > y + h + 0.5:
                found.append(f"{s!r} spans x {left:.0f}-{right:.0f}, y {top:.0f}-{bottom:.0f}; box x {x}-{x + w}, y {y}-{y + h}")
        return found

    def image(self) -> Image.Image:
        """Render the figure and return it as an RGB image, then close the figure."""
        buffer = io.BytesIO()
        self.fig.savefig(buffer, format="png", facecolor=self.background)
        plt.close(self.fig)
        buffer.seek(0)
        return Image.open(buffer).convert("RGB")


@dataclass(frozen=True)
class Stage:
    """One of the seven stages of a task: two that the user decides, and five of each step."""

    title: str
    detail: str
    caption: str
    by_user: bool


STAGES = (
    Stage("Approve task", "one answer", "You approve the task with one answer: its endpoint, its folders and its budget.", True),
    Stage("Register", "/register-step", "The agent writes what it expects. The tool locks it before the work.", False),
    Stage("Work", "/work", "The agent does the work and its tests.", False),
    Stage("Result", "/reevaluate", "The agent records what was observed, with its evidence.", False),
    Stage("Proof", "tools/review.py", "Another agent files the review, and a tool runs each reported number again.", False),
    Stage("Analysis", "verdict", "The result is judged against the locked expectation. The agent records what it changes.", False),
    Stage("Accept task", "tasks.py report", "You accept the task once, against a report of every result and decision.", True),
)
APPROVE, REGISTER, ANALYSIS, ACCEPT = 0, 1, 5, 6


@dataclass(frozen=True)
class Hypothesis:
    """One illustrative step of a project: its task, hypothesis, verdict and consequence."""

    name: str
    claim: str
    verdict: str
    consequence: str
    level: float
    task: int


HYPOTHESES = (
    Hypothesis("H1", "The baseline matches the published number.", "confirmed", "the plan holds", 0.30, 0),
    Hypothesis("H2", "Method A beats the baseline everywhere.", "contradicted", "hypothesis revised", 0.45, 0),
    Hypothesis("H2′", "A beats the baseline on small systems only.", "confirmed", "row added to the task", 0.72, 0),
    Hypothesis("H3", "Registered in task 2; the work comes next.", "open", "in progress", 0.90, 1),
)


@dataclass(frozen=True)
class Frame:
    """What one frame of the animation shows."""

    step: int
    stage: int
    progress: float
    since_stage: int


class WorkflowAnimation:
    """Draw the animated workflow: one task's loop on the left, the climb to the goal on the right."""

    WIDTH, HEIGHT = 1200, 720
    CENTRE, RADIUS, INNER = (330.0, 418.0), 205.0, 106.0
    NODE_W, NODE_H = 166.0, 62.0
    CARD_X, CARD_W, CARD_H = 664.0, 404.0, 86.0
    GAUGE_X, GAUGE_TOP, GAUGE_BOTTOM = 1124.0, 182.0, 604.0
    MS_PER_FRAME = 100

    def __init__(self) -> None:
        self.overflow_reports: list[str] = []

    def timeline(self) -> list[Frame]:
        """Return the frames in order.

        The user approves task 1, and its first step runs slowly. Two more steps run
        quickly without the user, and the user accepts the task once. The user then
        approves task 2, whose first step is held in work.
        """
        frames: list[Frame] = []
        parts = (
            (0, range(APPROVE, ACCEPT), 7),
            (1, range(REGISTER, ACCEPT), 3),
            (2, range(REGISTER, ACCEPT), 3),
            (2, range(ACCEPT, ACCEPT + 1), 10),
            (3, range(APPROVE, REGISTER + 2), 6),
        )
        for step, stages, per_stage in parts:
            for stage in stages:
                for i in range(per_stage):
                    frames.append(Frame(step, stage, (i + 1) / per_stage, i))
        last = frames[-1]
        frames += [Frame(last.step, last.stage, 1.0, last.since_stage + 1 + i) for i in range(24)]
        return frames

    def node_centre(self, stage: int) -> tuple[float, float]:
        """Return the centre of a stage on the ring; stage 0 is at the top."""
        angle = -math.pi / 2 + 2 * math.pi * stage / len(STAGES)
        return self.CENTRE[0] + self.RADIUS * math.cos(angle), self.CENTRE[1] + self.RADIUS * math.sin(angle)

    def render(self, frame: Frame) -> Image.Image:
        """Draw one frame and return it as an image."""
        c = Canvas(self.WIDTH, self.HEIGHT)
        self._goal_band(c)
        self._ring(c, frame)
        self._steps(c, frame)
        self._gauge(c, frame)
        self._footer(c)
        self.overflow_reports += c.overflows()
        return c.image()

    def _goal_band(self, c: Canvas) -> None:
        c.box(24, 20, 1152, 66, P.teal_wash, blend(P.teal, P.teal_wash, 0.35), radius=14)
        c.text(46, 46, "END GOAL", 11.5, P.teal_ink, DISPLAY, "bold")
        c.text(46, 72, "One sentence in CLAUDE.md that a result could show to be false. Every step is judged against it.", 15, P.ink)
        c.text(1154, 46, "Only you change it, and each change is logged.", 12, P.muted, ha="right")
        c.text(40, 122, "ONE TASK", 11.5, P.teal_ink, DISPLAY, "bold")
        c.text(664, 122, "ACROSS STEPS", 11.5, P.teal_ink, DISPLAY, "bold")

    @staticmethod
    def step_in_task(step: int) -> int:
        """Return the position of a step inside its task, counted from 1."""
        task = HYPOTHESES[step].task
        return 1 + sum(1 for h in HYPOTHESES[:step] if h.task == task)

    @staticmethod
    def task_accepted(f: Frame, task: int) -> bool:
        """Return whether the user has accepted ``task`` by this frame."""
        current = HYPOTHESES[f.step].task
        return task < current or (task == current and f.stage == ACCEPT)

    def _next_step_arc(self, c: Canvas, f: Frame) -> None:
        """Draw the way back from the analysis to the next registration, inside the ring."""
        cx, cy = self.CENTRE
        active = f.stage == REGISTER and self.step_in_task(f.step) > 1
        colour = P.teal if active else blend(P.muted, P.canvas, 0.5)
        first = -math.pi / 2 + 2 * math.pi * ANALYSIS / len(STAGES)
        last = math.radians(290)
        angles = [first + (last - first) * t / 60 for t in range(61)]
        points = [(cx + self.INNER * math.cos(a), cy + self.INNER * math.sin(a)) for a in angles]
        c.ax.plot([x for x, _ in points], [y for _, y in points], color=colour,
                  linewidth=2.6 if active else 1.5, linestyle="-" if active else (0, (4, 3)), zorder=1)
        register_x, register_y = self.node_centre(REGISTER)
        c.arrow(points[-1], (register_x - self.NODE_W / 2 - 4, register_y + 8), colour, lw=2.6 if active else 1.5)
        c.text(cx, cy - self.INNER - 12, "next step, without you", 11.5, P.teal_ink if active else P.muted,
               ha="center", weight="medium")

    def _centre(self, c: Canvas, f: Frame) -> None:
        """Write the task, the step and the caption of the current stage inside the ring."""
        cx, cy = self.CENTRE
        stage = STAGES[f.stage]
        position = self.step_in_task(f.step)
        where = {APPROVE: ("not started", "docs/plan/PLAN.md"),
                 ACCEPT: (f"{position} steps have a result", "docs/plan/approvals.jsonl")}
        note, path = where.get(f.stage, (f"step {position}", f"docs/plan/steps/0{f.step + 1}.md"))
        c.text(cx, cy - 58, f"Task {HYPOTHESES[f.step].task + 1}", 24, P.ink, DISPLAY, "demibold", ha="center")
        c.text(cx, cy - 37, note, 12.5, P.muted, ha="center")
        c.text(cx, cy - 18, path, 11, P.muted, MONO, ha="center")
        for k, line in enumerate(textwrap.wrap(stage.caption, 26)):
            c.text(cx, cy + 10 + 20 * k, line, 14, P.peri_ink if stage.by_user else P.teal_ink, ha="center", weight="medium")

    def _ring(self, c: Canvas, f: Frame) -> None:
        cx, cy = self.CENTRE
        c.circle(cx, cy, self.RADIUS, "none", blend(P.teal, P.canvas, 0.25), lw=2.2)
        travelled = f.stage - 1 + ease((f.since_stage + 1) / 3) if f.stage > 0 else 0.0
        if travelled > 0:
            angles = [-math.pi / 2 + 2 * math.pi * travelled / len(STAGES) * t / 60 for t in range(61)]
            c.ax.plot([cx + self.RADIUS * math.cos(a) for a in angles], [cy + self.RADIUS * math.sin(a) for a in angles],
                      color=P.teal, linewidth=4, solid_capstyle="round", zorder=1)
        self._next_step_arc(c, f)
        for i, stage in enumerate(STAGES):
            x, y = self.node_centre(i)
            active = i == f.stage
            base = P.peri if stage.by_user else P.teal
            wash = P.peri_wash if stage.by_user else P.teal_wash
            fill = blend(base, P.surface, 0.18) if active else wash
            left, top = x - self.NODE_W / 2, y - self.NODE_H / 2
            if active:
                c.box(left - 5, top - 5, self.NODE_W + 10, self.NODE_H + 10, "none", blend(base, P.canvas, 0.35), radius=15, lw=3)
            c.box(left, top, self.NODE_W, self.NODE_H, fill, base if active else blend(base, P.surface, 0.45), radius=11, lw=2 if active else 1.3)
            box = (left, top, self.NODE_W, self.NODE_H)
            c.text(left + 12, top + 25, f"{i + 1}  {stage.title}", 14.5, P.ink, DISPLAY, "demibold", within=box)
            c.text(left + 12, top + 47, stage.detail, 10.5, P.peri_ink if stage.by_user else P.teal_ink, MONO, within=box)
        self._centre(c, f)
        c.box(40, 650, 14, 14, P.teal_wash, P.teal, radius=4, lw=1.2)
        c.text(62, 662, "The agent writes", 12, P.muted)
        c.box(182, 650, 14, 14, P.peri_wash, P.peri, radius=4, lw=1.2)
        c.text(204, 662, "You decide", 12, P.muted)

    def _card_state(self, f: Frame, k: int) -> tuple[float, bool, float]:
        """Return the card's opacity, whether its verdict shows, and its consequence opacity."""
        if k > f.step or (k == f.step and f.stage == APPROVE):
            return 0.0, False, 0.0
        if k < f.step:
            return 1.0, True, 1.0
        appear = ease((f.since_stage + 1) / 3) if f.stage == REGISTER else 1.0
        shows_verdict = f.stage >= ANALYSIS
        consequence = 0.0 if f.stage < ANALYSIS else (ease((f.since_stage + 1) / 3) if f.stage == ANALYSIS else 1.0)
        return appear, shows_verdict, consequence

    def _task_brackets(self, c: Canvas, f: Frame) -> None:
        """Mark the cards of each task that the user has approved, beside the cards."""
        for task in range(HYPOTHESES[f.step].task + 1):
            rows = [k for k, h in enumerate(HYPOTHESES) if h.task == task]
            top = 520 - rows[-1] * (self.CARD_H + 12)
            bottom = 520 - rows[0] * (self.CARD_H + 12) + self.CARD_H
            accepted = self.task_accepted(f, task)
            c.ax.plot([self.CARD_X - 12, self.CARD_X - 12], [top + 6, bottom - 6], linewidth=4, solid_capstyle="round",
                      color=P.peri if accepted else blend(P.peri, P.canvas, 0.4))

    def _steps(self, c: Canvas, f: Frame) -> None:
        self._task_brackets(c, f)
        for k, h in enumerate(HYPOTHESES):
            opacity, verdict_shown, consequence = self._card_state(f, k)
            top = 520 - k * (self.CARD_H + 12)
            if opacity == 0:
                c.box(self.CARD_X, top, self.CARD_W, self.CARD_H, "none", P.line, radius=12, dashed=True)
                continue
            open_card = h.verdict == "open"
            c.box(self.CARD_X, top, self.CARD_W, self.CARD_H, P.surface, P.line, radius=12, dashed=open_card, alpha=opacity)
            box = (self.CARD_X, top, self.CARD_W, self.CARD_H)
            accepted = self.task_accepted(f, h.task)
            header = f"Task {h.task + 1} · Step {k + 1}" + (" · task accepted by you" if accepted else "")
            c.text(self.CARD_X + 16, top + 25, header, 11.5, P.peri_ink if accepted else P.muted, alpha=opacity, within=box)
            c.chip(self.CARD_X + self.CARD_W - 14, top + 10, h.verdict if verdict_shown else "open", alpha=opacity)
            c.text(self.CARD_X + 16, top + 51, h.name, 15, P.ink, DISPLAY, "demibold", alpha=opacity, within=box)
            c.text(self.CARD_X + 58, top + 51, h.claim, 13.5, P.ink, alpha=opacity, within=box)
            if consequence > 0 or (open_card and opacity > 0):
                colour = P.muted if open_card else P.teal_ink
                c.text(self.CARD_X + 16, top + 74, f"→ {h.consequence}", 12.5, colour, weight="medium",
                       alpha=max(consequence, opacity if open_card else 0), within=box)

    def gauge_level(self, f: Frame) -> float:
        """Return how far the gauge is filled, from 0 at the start to 1 at the end goal."""
        done = [h.level for h in HYPOTHESES[: f.step] if h.verdict != "open"]
        level = done[-1] if done else 0.0
        current = HYPOTHESES[f.step]
        if current.verdict != "open" and f.stage >= ANALYSIS:
            level += (current.level - level) * (ease((f.since_stage + 1) / 3) if f.stage == ANALYSIS else 1.0)
        return level

    def _gauge(self, c: Canvas, f: Frame) -> None:
        x, top, bottom = self.GAUGE_X, self.GAUGE_TOP, self.GAUGE_BOTTOM
        c.box(x - 7, top, 14, bottom - top, blend(P.teal, P.canvas, 0.12), None, radius=7)
        level = self.gauge_level(f)
        if level > 0:
            y = bottom - (bottom - top) * level
            c.box(x - 7, y, 14, bottom - y, P.teal, None, radius=7)
            c.circle(x, y, 10, P.surface, P.teal, lw=2.5)
        target = bottom - (bottom - top) * HYPOTHESES[-1].level
        if f.step == len(HYPOTHESES) - 1:
            c.circle(x, target, 8, P.canvas, P.teal, lw=1.6, dashed=True)
        c.ax.plot([x, x], [top - 2, top - 44], color=P.ink, linewidth=1.6)
        c.ax.fill([x, x + 34, x], [top - 44, top - 36, top - 28], color=P.teal)
        c.text(x, bottom + 22, "start", 11, P.muted, ha="center")
        c.text(x + 36, top - 48, "End goal", 12.5, P.teal_ink, DISPLAY, "demibold", ha="right")

    def _footer(self, c: Canvas) -> None:
        c.box(664, 640, 512, 46, P.paper, P.line, radius=10)
        c.text(680, 659, "The gauge is an illustration, not a measurement. A contradicted", 11.5, P.muted, within=(664, 640, 512, 46))
        c.text(680, 676, "result also moves it, because it rules out an approach.", 11.5, P.muted, within=(664, 640, 512, 46))

    def save(self, path: Path) -> dict[str, float]:
        """Render every frame, merge identical neighbours, write the GIF and return its numbers."""
        images, durations = [], []
        for frame in self.timeline():
            image = self.render(frame)
            if images and image.tobytes() == images[-1].tobytes():
                durations[-1] += self.MS_PER_FRAME
            else:
                images.append(image)
                durations.append(self.MS_PER_FRAME)
        durations[-1] += 600
        palette = images[len(images) // 2].quantize(colors=160, method=Image.Quantize.MEDIANCUT)
        frames = [im.quantize(palette=palette, dither=Image.Dither.NONE) for im in images]
        frames[0].save(path, save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True, disposal=1)
        return {"frames": len(frames), "seconds": sum(durations) / 1000, "kilobytes": path.stat().st_size / 1024}


class HypothesisMap:
    """Draw one illustrative project as a path of hypotheses toward the end goal."""

    WIDTH, HEIGHT = 1600, 1000
    TARGET = (1360.0, 420.0)

    def __init__(self) -> None:
        self.overflow_reports: list[str] = []

    def render(self) -> Image.Image:
        """Draw the map and the distance chart, and return the image at twice the size."""
        c = Canvas(self.WIDTH, self.HEIGHT, scale=2)
        self._rings(c)
        self._header(c)
        self._paths(c)
        self._nodes(c)
        self._target(c)
        self._chart(c)
        self.overflow_reports += c.overflows()
        return c.image()

    def _header(self, c: Canvas) -> None:
        c.text(60, 70, "A project is a path of tested hypotheses toward one end goal", 30, P.ink, DISPLAY, "demibold")
        c.text(60, 104, "This is an illustration of one project. Each node is one step record. A contradicted result bends the path,", 15, P.muted)
        c.text(60, 126, "an exploratory finding branches off it, and only you move the target.", 15, P.muted)

    def _rings(self, c: Canvas) -> None:
        tx, ty = self.TARGET
        for k, r in enumerate(range(150, 1400, 125)):
            c.circle(tx, ty, r, "none", blend(P.teal, P.canvas, max(0.20 - 0.015 * k, 0.05)), lw=1.2)

    def _paths(self, c: Canvas) -> None:
        solid = dict(colour=P.teal, lw=4.5, head=14)
        c.arrow((168, 470), (296, 470), **solid)
        c.arrow((360, 450), (532, 326), **solid)
        c.ax.plot([600, 690], [300, 270], color=P.red, linewidth=4.5, solid_capstyle="round")
        c.ax.plot([690, 696], [254, 286], color=P.red, linewidth=5, solid_capstyle="round")
        c.text(710, 266, "ruled out:", 13, P.red, weight="bold")
        c.text(710, 284, "A everywhere", 13, P.red)
        c.arrow((566, 338), (676, 506), colour=P.teal, lw=4.5, head=14, rad=0.35)
        c.text(604, 436, "revised", 14, P.teal_ink, DISPLAY, "demibold")
        c.arrow((734, 516), (944, 444), **solid)
        c.arrow((1016, 430), (1240, 420), colour=P.teal, lw=3, head=12, dashed=True)
        c.arrow((720, 556), (858, 648), colour=P.peri, lw=2.6, head=11, dashed=True)
        c.arrow((922, 670), (1106, 670), colour=P.peri, lw=2.6, head=11, dashed=True)
        c.arrow((1166, 650), (1290, 488), colour=P.peri, lw=2.2, head=11, dashed=True, rad=-0.2)

    def _node(self, c: Canvas, x: float, y: float, name: str, verdict: str, lines: tuple[str, ...],
              label_at: tuple[float, float], colour: str | None = None, dashed: bool = False) -> None:
        colour = colour or VERDICT_COLOURS[verdict]
        c.circle(x, y, 36, blend(colour, P.surface, 0.16), colour, lw=3, dashed=dashed)
        c.text(x, y + 7, name, 19, P.ink, DISPLAY, "demibold", ha="center")
        lx, ly = label_at
        box = (lx, ly, 236, 42 + 20 * len(lines))
        c.box(*box, P.surface, P.line, radius=10, lw=1.2)
        c.chip(lx + 236 - 10, ly + 8, verdict)
        for k, line in enumerate(lines):
            c.text(lx + 14, ly + 50 + 20 * k, line, 13.5, P.ink, within=box)

    def _nodes(self, c: Canvas) -> None:
        c.circle(130, 470, 36, P.paper, P.ink, lw=2.2)
        c.text(130, 466, "plan", 13, P.ink, DISPLAY, "demibold", ha="center")
        c.text(130, 484, "approved", 13, P.ink, DISPLAY, "demibold", ha="center")
        self._node(c, 330, 470, "H1", "confirmed", ("The baseline matches the", "published number."), (200, 540))
        self._node(c, 566, 300, "H2", "contradicted", ("Method A beats the", "baseline everywhere."), (300, 170))
        self._node(c, 700, 530, "H2′", "confirmed", ("A beats the baseline", "on small systems only."), (440, 640))
        self._node(c, 980, 436, "H3", "open", ("Registered in an approved", "task; the work comes next."), (850, 260), dashed=True)
        c.circle(890, 670, 30, P.peri_wash, P.peri, lw=2.4, dashed=True)
        c.text(890, 676, "E1", 17, P.peri_ink, DISPLAY, "demibold", ha="center")
        box = (760, 712, 270, 72)
        c.box(*box, P.surface, P.line, radius=10, lw=1.2)
        c.text(774, 738, "Exploratory: the gain grows", 13.5, P.peri_ink, weight="bold", within=box)
        c.text(774, 758, "as the systems get smaller.", 13.5, P.ink, within=box)
        c.text(774, 776, "Not a test of any expectation.", 12, P.muted, within=box)
        c.circle(1138, 670, 30, P.surface, P.peri, lw=2.4, dashed=True)
        c.text(1138, 676, "H4", 17, P.peri_ink, DISPLAY, "demibold", ha="center")
        c.text(1138, 726, "proposed step", 13, P.peri_ink, ha="center", weight="medium")

    def _target(self, c: Canvas) -> None:
        tx, ty = self.TARGET
        for r, fill in ((112, P.teal_wash), (78, blend(P.teal, P.surface, 0.25)), (46, blend(P.teal, P.surface, 0.55)), (16, P.teal_ink)):
            c.circle(tx, ty, r, fill, P.surface if r < 112 else blend(P.teal, P.surface, 0.5), lw=2)
        c.text(tx, ty - 132, "End goal", 22, P.teal_ink, DISPLAY, "demibold", ha="center")
        c.text(tx, ty + 146, "One sentence that a result", 13.5, P.muted, ha="center")
        c.text(tx, ty + 166, "could show to be false.", 13.5, P.muted, ha="center")
        c.text(tx, ty + 192, "A change to it is logged in", 12.5, P.muted, ha="center")
        c.text(tx, ty + 210, "docs/plan/README.md.", 12, P.muted, MONO, ha="center")

    def _chart(self, c: Canvas) -> None:
        left, top, w, h = 60, 852, 1480, 118
        c.box(left - 20, top - 40, w + 40, h + 60, P.paper, P.line, radius=14)
        c.text(left, top - 12, "Distance to the end goal after each result (illustrative, not data)", 14, P.ink, DISPLAY, "demibold")
        steps = [("start", 1.0, "open"), ("H1", 0.70, "confirmed"), ("H2", 0.55, "contradicted"), ("H2′", 0.28, "confirmed"), ("H3", 0.10, "open")]
        xs = [left + 120 + i * 300 for i in range(len(steps))]
        ys = [top + 12 + (h - 34) * (1 - d) for _, d, _ in steps]
        for i in range(len(steps) - 1):
            planned = i == len(steps) - 2
            c.ax.plot([xs[i], xs[i + 1], xs[i + 1]], [ys[i], ys[i], ys[i + 1]], color=P.teal, linewidth=3,
                      linestyle=(0, (4, 3)) if planned else "-", solid_capstyle="round")
        for (name, _, verdict), x, y in zip(steps, xs, ys):
            colour = P.ink if name == "start" else VERDICT_COLOURS[verdict]
            c.circle(x, y, 8, P.surface, colour, lw=3, dashed=verdict == "open" and name != "start")
            c.text(x, top + h + 2, name, 13, P.muted, DISPLAY, "demibold", ha="center")
        c.text(xs[2] + 20, ys[2] - 16, "contradicted, yet closer: one approach ruled out", 12.5, P.red)

    def save(self, path: Path) -> dict[str, float]:
        """Write the map as a PNG and return its size."""
        image = self.render()
        image.save(path, optimize=True)
        return {"width": image.width, "height": image.height, "kilobytes": path.stat().st_size / 1024}


def negative_control() -> int:
    """Check that a label wider than its box is reported; return 1 when it is not."""
    c = Canvas(200, 100)
    c.box(10, 10, 60, 30, P.surface)
    c.text(14, 30, "This label is much wider than its box", 13, within=(10, 10, 60, 30))
    c.text(14, 70, "ok", 13, within=(10, 50, 60, 30))
    found = c.overflows()
    plt.close(c.fig)
    print(f"negative control: {len(found)} overflow(s) found, expected 1")
    return 0 if len(found) == 1 else 1


def main() -> int:
    """Build both figures into the folder given as the first argument, and report each check."""
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "out"
    out.mkdir(parents=True, exist_ok=True)
    failed = negative_control()
    animation, chart = WorkflowAnimation(), HypothesisMap()
    print(f"workflow.gif: {animation.save(out / 'workflow.gif')}")
    print(f"hypothesis-map.png: {chart.save(out / 'hypothesis-map.png')}")
    overflows = sorted(set(animation.overflow_reports + chart.overflow_reports))
    for line in overflows:
        print(f"overflow: {line}")
    print(f"{len(overflows)} label(s) overflow their box.")
    return 1 if failed or overflows else 0


if __name__ == "__main__":
    raise SystemExit(main())
