# tests/data_local/

Large inputs for tests that carry `@pytest.mark.local_data`. The content is not in git;
`data/manifest.jsonl` lists each file.

CI deselects these tests with `-m "not local_data"`. On a machine that runs them, a missing
file makes the test fail with the name of the file. The test does not skip, because a
skipped test is read as a passed test.
