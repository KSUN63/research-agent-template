# tests/fixtures/adversarial/

Small, hand-written inputs for the adversarial battery (rule 4.3) that cannot be generated
at test time. Each file is a few kB at most.

`tests/battery.py` generates the file cases (missing file, empty file, wrong kind of path,
invalid bytes, unparseable text, text that parses to nothing) in a temporary directory, so
they need no fixture here. Add a file here when a real input broke an endpoint and the
input cannot be described by a generator. Record the origin of each file in this table.

| File | Origin | Endpoint that it broke |
| --- | --- | --- |
