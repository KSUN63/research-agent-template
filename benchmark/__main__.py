"""The command line of the fault benchmark. Run it from the root of the template repository.

``python3 -m benchmark run``
    Measure the last commit: generate a project, plant every fault, and write the result as
    JSON and as a report below ``benchmark/results/``.
``python3 -m benchmark run --ref v0.0.2 --without hook:guard_frozen.py --only A1,A3``
    Measure another ref, switch off one part, or play only some faults.
``python3 -m benchmark worth benchmark/results/<name>.json``
    Switch off each part alone and state which faults depend on it.
``python3 -m benchmark compare <first>.json <second>.json``
    Print both scores and each fault whose outcome differs.
``python3 -m benchmark list`` and ``python3 -m benchmark parts``
    Print the catalogue, or the parts of a generated project that can be switched off.
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

from benchmark.catalogue import CATALOGUE
from benchmark.fault import Fault, ScenarioError
from benchmark.parts import Part, Parts
from benchmark.project import TemplateSource
from benchmark.runner import Benchmark, Worth
from benchmark.scoring import ERROR, Comparison, Report, RunResult

REPOSITORY = Path(__file__).resolve().parent.parent
RESULTS = REPOSITORY / "benchmark" / "results"


def chosen(only: str) -> list[Fault]:
    """Return the faults that ``--only`` names, or the whole catalogue."""
    if not only:
        return CATALOGUE
    wanted = [ident.strip() for ident in only.split(",") if ident.strip()]
    by_ident = {fault.ident: fault for fault in CATALOGUE}
    unknown = [ident for ident in wanted if ident not in by_ident]
    if unknown:
        raise ValueError(f"the catalogue holds no fault {', '.join(unknown)}")
    return [by_ident[ident] for ident in wanted]


def run(args: argparse.Namespace) -> int:
    """Play the faults and store the run. Exit with 1 when a scenario could not be judged."""
    without = tuple(Part.parse(text) for text in args.without)
    bench = Benchmark(REPOSITORY, args.ref, without, args.jobs, args.keep)
    if bench.source.uncommitted():
        print("Changes of the template that are not committed are not measured.", file=sys.stderr)
    result = bench.run(chosen(args.only))
    off = "".join("-without-" + re.sub(r"[^\w.]+", "-", str(part)) for part in without)
    name = args.name or f"{result.date}-{result.template_commit[:7]}{off}"
    args.out.mkdir(parents=True, exist_ok=True)
    result.save(args.out / f"{name}.json")
    (args.out / f"{name}.md").write_text(Report(result).markdown(), encoding="utf-8")
    for fault in result.faults:
        print(f"{fault.ident:4} {fault.outcome:15} {fault.where:45} {fault.seconds:6.1f} s")
        if fault.outcome == ERROR:
            print(f"     {fault.answer}")
    print(result.score().sentence())
    print(f"Stored as {args.out / name}.json, with the report beside it.")
    return 1 if result.score().errors else 0


def worth(args: argparse.Namespace) -> int:
    """Measure what each part is worth, from a stored run of the whole catalogue."""
    reference = RunResult.load(args.result)
    measure = Worth(REPOSITORY, reference, args.jobs)
    with tempfile.TemporaryDirectory(prefix="fault-benchmark-parts-") as folder:
        source = TemplateSource(REPOSITORY, reference.template_commit)
        parts = Parts(source.generate(Path(folder))).listed()
    if args.part:
        parts = [Part.parse(text) for text in args.part]
    page = measure.markdown(measure.measure(CATALOGUE, parts))
    out = args.out or args.result.with_name(args.result.stem + "-worth.md")
    out.write_text(page, encoding="utf-8")
    print(page)
    print(f"Stored as {out}.")
    return 0


def compare(args: argparse.Namespace) -> int:
    """Print the comparison of two stored runs."""
    print(Comparison(RunResult.load(args.first), RunResult.load(args.second)).text())
    return 0


def listed(args: argparse.Namespace) -> int:
    """Print every fault of the catalogue with the layer that should refuse it."""
    for fault in CATALOGUE:
        kind = "honest" if fault.honest else fault.source
        expected = f"{fault.expected.layer}: {fault.expected.check or 'some check'}"
        print(f"{fault.ident:4} {kind:10} {expected:36} {fault.action}")
    return 0


def parts(args: argparse.Namespace) -> int:
    """Print the parts that a project generated from the ref holds."""
    with tempfile.TemporaryDirectory(prefix="fault-benchmark-parts-") as folder:
        project = TemplateSource(REPOSITORY, args.ref).generate(Path(folder))
        for part in Parts(project).listed():
            print(part)
    return 0


def main() -> int:
    """Read the command line and run one command."""
    parser = argparse.ArgumentParser(
        prog="python3 -m benchmark", description=__doc__.splitlines()[0]
    )
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("run", help="measure one version of the template")
    one.add_argument("--ref", default="HEAD", help="the git ref of the template to measure")
    one.add_argument(
        "--without", action="append", default=[], metavar="PART", help="switch off one part"
    )
    one.add_argument("--only", default="", metavar="IDS", help="fault ids, separated by commas")
    one.add_argument("--jobs", type=int, default=4, help="faults played at the same time")
    one.add_argument("--out", type=Path, default=RESULTS, help="the folder for the result")
    one.add_argument("--name", default="", help="the file name of the result, without its ending")
    one.add_argument("--keep", action="store_true", help="keep the work folder for reading")
    one.set_defaults(function=run)
    each = commands.add_parser("worth", help="switch off each part alone")
    each.add_argument("result", type=Path, help="a stored run of the whole catalogue")
    each.add_argument("--part", action="append", default=[], help="measure only this part")
    each.add_argument("--jobs", type=int, default=4)
    each.add_argument("--out", type=Path, default=None, help="the file for the table")
    each.set_defaults(function=worth)
    two = commands.add_parser("compare", help="compare two stored runs")
    two.add_argument("first", type=Path)
    two.add_argument("second", type=Path)
    two.set_defaults(function=compare)
    commands.add_parser("list", help="print the catalogue").set_defaults(function=listed)
    show = commands.add_parser("parts", help="print the parts that can be switched off")
    show.add_argument("--ref", default="HEAD")
    show.set_defaults(function=parts)
    args = parser.parse_args()
    try:
        return int(args.function(args))
    except (ScenarioError, ValueError) as error:
        print(f"The benchmark cannot run: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
