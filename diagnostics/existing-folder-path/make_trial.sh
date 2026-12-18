#!/usr/bin/env bash
# Make an existing folder and add the template to it, as route 2 of the README says.
# run.sh then writes what setup records on the new route and runs the plan tools.
# Usage: make_trial.sh <clone of this repository with the branch to try> <new folder>
set -euo pipefail
clone="$(cd "$1" && pwd)"
mkdir -p "$2"
cd "$2"

# The folder as it was before the template: a package, a roadmap and a result (made up).
git init -q
mkdir -p solpred results
cat > solpred/__init__.py <<'PY'
"""Predict the solubility of a molecule from a few descriptors."""
PY
cat > solpred/features.py <<'PY'
"""Compute three descriptors from a SMILES string."""


def descriptors(smiles: str) -> list[float]:
    """Return the length, the number of rings and the number of nitrogens."""
    return [float(len(smiles)), float(smiles.count("1")), float(smiles.count("N"))]
PY
cat > ROADMAP.md <<'MD'
# Roadmap

- [x] Descriptors from SMILES (solpred/features.py)
- [ ] Random-forest model with 5-fold cross-validation
- [ ] Web page where a chemist pastes a SMILES string
- [ ] Add 200 more descriptors
MD
printf 'fold,rmse\n1,0.71\n' > results/cv.csv
git add . && git -c user.name=t -c user.email=t@example.org commit -qm "work before the template"

# Add the template, as route 2 of the README says.
uvx copier copy --defaults --vcs-ref HEAD -d project_name="Solubility Predictor" \
  -d end_goal="A model trained on public solubility data predicts the solubility of unseen scaffolds better than a one-descriptor baseline." \
  -d domain=computational-chemistry -d author_name="T. User" -d author_email=t@example.org \
  "$clone" .
uv sync -q --all-extras

mkdir -p .local
python3 tools/environment.py template |
  sed -e 's/"kind": "not-verified"/"kind": "none"/' \
      -e 's/"machine": "not-verified"/"machine": "this computer"/' > .local/environment.json
git add . && git -c user.name=t -c user.email=t@example.org commit -qm "chore: add the template"
