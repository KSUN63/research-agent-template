# data/

Data files live here and stay out of git. `.gitignore` ignores everything in this folder
except this file and `manifest.jsonl`.

| Path | In git | Content |
| --- | --- | --- |
| `data/manifest.jsonl` | yes | One line per data file: path, size, SHA-256, source, date |
| `data/**` | no | The data files |
| `tests/data_local/**` | no | Large inputs for tests marked `local_data` |
| `tests/fixtures/**` | yes | Small fixtures, a few kB each, that CI needs |
| `runs/**` | no | Run outputs and the ledger |

## Adding a file

```bash
python3 tools/data_manifest.py add data/raw/<file> --source "<origin and date>"
git add -- data/manifest.jsonl
```

## Checking the files on this machine

```bash
python3 tools/data_manifest.py verify
```

The check fails when a listed file is absent or has changed, and when a file is on disk and
not listed. CI holds no data, so CI runs `verify --allow-missing`.

## Storage elsewhere

A subfolder can be a symbolic link to scratch or shared storage, for example
`data/raw -> /scratch/<user>/<project>/raw`. The manifest paths stay the same.

## Retrieval

A file that is absent on a new machine is copied from the `source` that its manifest line
states. The copy is correct when `verify` reports it as present and matching.
