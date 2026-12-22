# sql-join-guard

**Your LEFT JOIN is lying to you. This tool catches it.**

The most common SQL bug is silent: you write a `LEFT JOIN` to keep every
user, then a `WHERE` filter on the right table quietly deletes the unmatched
rows — and your report is wrong with no error anywhere. `sql-join-guard`
checks a query in milliseconds, offline, with no database connection, and
explains every finding in plain English with the fix.

```text
$ sql-join-guard --file examples/bad.sql

line 5 [SJ001 error] WHERE filter on 'o' cancels your LEFT JOIN
  Why: LEFT JOIN keeps unmatched rows with NULLs in o, but WHERE o.status ...
       rejects those NULL rows, silently turning it into an INNER JOIN.
  Fix: Move the o condition into the ON clause, or add OR o.<key> IS NULL
       if unmatched rows must survive.

1 finding(s), 1 error(s).
```

## Install (one command)

```bash
pip install git+https://github.com/rahulrawat0/sql-join-guard.git
```

Requires Python 3.9+. Zero dependencies — standard library only.
Short alias included: `sjg` works exactly like `sql-join-guard`.

## Use it three ways

```bash
# 1. Paste a query
sql-join-guard "SELECT u.name FROM users u LEFT JOIN orders o ON o.user_id = u.id WHERE o.status = 'paid'"

# 2. Check a file (great before committing a report query)
sql-join-guard --file report.sql

# 3. Pipe it, and get JSON for scripts, CI, or AI agents
cat report.sql | sql-join-guard --json
```

Exit codes: `0` clean (or warnings only), `1` errors found — or any finding
with `--strict`, `2` usage/file error. That makes it a one-line CI gate:

```bash
sql-join-guard --strict --file queries/report.sql
```

## What it catches

| Rule | Severity | Mistake |
|------|----------|---------|
| SJ001 | error | `WHERE` filter on the right table cancels a `LEFT`/`RIGHT JOIN` |
| SJ002 | error | `JOIN` with no `ON`/`USING` — accidental cartesian product |
| SJ003 | warning | `NATURAL JOIN` — breaks silently when a column is added |
| SJ004 | warning | `CROSS JOIN` — every row paired with every row |
| SJ005 | warning | Comma join (`FROM a, b`) hiding join logic in `WHERE` |
| SJ006 | warning | `SELECT *` with a JOIN — colliding columns, fragile shape |
| SJ007 | warning | `DISTINCT` + JOIN — often hiding join duplication |
| SJ008 | warning | `OR` inside `ON` — duplicated rows, blocked indexes |
| SJ009 | warning | `<>` / `!=` join condition — result explosion |
| SJ010 | error | `JOIN ... ON 1=1` — cartesian product in disguise |
| SJ011 | error | `ON a.id = a.id` — column compared to itself |

It knows the legitimate patterns too: anti-joins
(`LEFT JOIN ... WHERE o.id IS NULL`), `OR o.id IS NULL` guards, and filters
correctly placed in `ON` all pass clean. String literals and comments are
ignored, so `'LEFT JOIN'` inside a note column never triggers a finding.

## Use it from Python

```python
from sql_join_guard import analyze

for finding in analyze(open("report.sql").read()):
    print(finding.rule, finding.line, finding.title)
```

## Use it from an AI agent

This repo ships a [`SKILL.md`](SKILL.md). Drop the repo into your agent's
skills folder and it can lint every SQL query it writes before running it.

## Honest limits

This is a guard rail, not a full SQL parser. It does not connect to a
database, does not know your schema, and cannot tell whether a `CROSS JOIN`
calendar grid is intentional — it flags it and lets you decide. Complex
nested subqueries may need a human look. What it guarantees: the eleven
mistakes above, which account for most "why are rows missing / duplicated?"
bugs, are caught before the query ever runs.

## Run the tests

```bash
python -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).
