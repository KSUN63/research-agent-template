# Prior work

What is already published or implemented for the methods and the comparisons of this
project. `/survey-prior-work` writes this file during planning, from the reports of the
`literature-scout` agents (`.claude/rules/sequencing.md` 5.9). The plan rows and the step
records cite an entry by its id.

An entry is never removed. An entry that turned out to be wrong gets the status `withdrawn`
and one line of reason.

## Entries

| Id | Claim | Source (DOI or URL) | Opened | Confirmed by | Reported numbers, with conditions | Implementation and licence | Decision | Used by plan row |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |

`Opened` is one of: full text, abstract only, summary of the page, repository, not opened.
`Confirmed by` is one of: lead (the planning session opened the source), scout only,
`not-verified` (nobody opened it).
`Decision` is one of: reuse, reproduce, background, withdrawn.

## Other sources found

Sources that the scouts reported and that no plan row uses. One line each.

| Source (DOI or URL) | What it is about |
| --- | --- |

## Searched

Every query, including the queries that found nothing.

| Date | Question | Query | Where | Results read | Found |
| --- | --- | --- | --- | --- | --- |

## Not searched

Questions that were not searched, with the reason. A plan row that depends on one of them
is `not-verified`.

| Question | Reason | Needed for plan row |
| --- | --- | --- |
