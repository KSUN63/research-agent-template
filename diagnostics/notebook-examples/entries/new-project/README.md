# Research notebook

**End goal:** On the scikit-learn breast-cancer dataset, logistic regression on standardized features reaches a mean 5-fold cross-validated ROC AUC at least 0.01 higher than the same model on raw features.

| Entry | Step | State | Verdict |
| --- | --- | --- | --- |
| [01-ci-local](01-ci-local.md) | A local CI script runs the CI-safe subset of .github/workflows/ci.yml and is shown to fail on a deliberately broken commit. | closed | contradicted |
| [02-one-unit](02-one-unit.md) | One unit runs from input to ledger row: the data loader and the fold evaluator compute the ROC AUC of one arm on one fold of the frozen split and append one ledger row. | closed | confirmed |
| [03-compare](03-compare.md) | The comparison endpoint turns ledger rows into per-arm mean fold AUC, the difference, the corrected 95% interval and the verdict against the frozen margin, and abstains on an incomplete or unpaired ledger. | closed | contradicted |
| [04-full-run](04-full-run.md) | The full run evaluates both arms on every fold of every configuration, and the comparison writes the verdict. | closed | confirmed |
