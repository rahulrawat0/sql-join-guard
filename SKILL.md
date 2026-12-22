# sql-join-guard skill

Use this skill whenever you write, review, or debug a SQL query that contains
a JOIN — especially when rows are unexpectedly missing or duplicated.

## How to use

```bash
pip install git+https://github.com/rahulrawat0/sql-join-guard.git
sql-join-guard --json "<the query>"
# or: sql-join-guard --file query.sql --json
```

Output is a JSON list of findings, each with `rule`, `severity`
(`error`/`warning`), `line`, `title`, `why`, and `fix`. An empty list means
no known JOIN mistake was found. Exit code 1 means at least one error.

## Rules for the agent

1. Run the guard on every JOIN query before presenting or executing it.
2. Fix every `error` finding (SJ001, SJ002, SJ010, SJ011) — these change
   results silently. The most common is SJ001: a WHERE filter on the right
   table cancelling a LEFT JOIN; move that condition into ON.
3. For `warning` findings, either fix them or state why the pattern is
   intentional (e.g. a deliberate CROSS JOIN calendar).
4. Never claim the query is correct just because the guard is silent — it
   checks eleven JOIN mistakes, not your schema or business logic.
