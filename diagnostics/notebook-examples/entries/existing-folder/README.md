# Research notebook

**End goal:** A nonlinear least-squares fit of k(T) to data/rates.csv gives an activation energy within 1 kJ/mol of the linear fit of ln k against 1/T in fit_arrhenius.py.

| Entry | Step | State | Verdict |
| --- | --- | --- | --- |
| [01-local-ci](01-local-ci.md) | The CI commands run locally and fail on a broken commit | closed | confirmed |
| [02-nonlinear-fit](02-nonlinear-fit.md) | Reader and nonlinear fit run from a CSV fixture to one ledger row, comparison stubbed | closed | confirmed |
| [03-linear-endpoint](03-linear-endpoint.md) | The linear fit is an endpoint with the same input and output shape | closed | confirmed |
| [04-compare](04-compare.md) | Both fits run on data/rates.csv and the difference is recorded against the tolerance | closed | contradicted |
