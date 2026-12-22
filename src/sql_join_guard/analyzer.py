"""Static checks for common, result-changing SQL JOIN mistakes.

Pure standard library. The analyzer never connects to a database and never
executes the query: it strips strings/comments (preserving line numbers) and
applies targeted pattern checks. It is a guard rail, not a full SQL parser,
so every finding explains *why* it fired and how to fix it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, asdict


@dataclass
class Finding:
    rule: str
    severity: str  # "error" | "warning"
    line: int
    title: str
    why: str
    fix: str

    def to_dict(self) -> dict:
        return asdict(self)


_RESERVED = {
    "on", "using", "where", "group", "order", "limit", "join", "left",
    "right", "inner", "outer", "full", "cross", "natural", "union",
    "having", "window", "fetch", "offset", "for", "as",
}


def _strip_noise(sql: str) -> str:
    """Blank out string literals and comments, keeping offsets/lines intact."""
    out = list(sql)
    i, n = 0, len(sql)
    while i < n:
        ch = sql[i]
        if ch in "'\"`":
            quote = ch
            out[i] = " "
            i += 1
            while i < n:
                if sql[i] == quote:
                    if quote == "'" and i + 1 < n and sql[i + 1] == "'":
                        out[i] = out[i + 1] = " "
                        i += 2
                        continue
                    out[i] = " "
                    i += 1
                    break
                if sql[i] != "\n":
                    out[i] = " "
                i += 1
        elif sql.startswith("--", i):
            while i < n and sql[i] != "\n":
                out[i] = " "
                i += 1
        elif sql.startswith("/*", i):
            end = sql.find("*/", i + 2)
            end = n if end == -1 else end + 2
            while i < end:
                if sql[i] != "\n":
                    out[i] = " "
                i += 1
        else:
            i += 1
    return "".join(out)


def _line(sql: str, pos: int) -> int:
    return sql.count("\n", 0, pos) + 1


_JOIN_RE = re.compile(
    r"\b(?P<kind>LEFT|RIGHT|FULL|INNER|CROSS|NATURAL)?\s*(?:OUTER\s+)?JOIN\b"
    r"\s+(?P<table>[A-Za-z_][\w.]*)"
    r"(?:\s+(?:AS\s+)?(?!(?:ON|USING|WHERE|GROUP|ORDER|LIMIT|JOIN|LEFT|"
    r"RIGHT|INNER|OUTER|FULL|CROSS|NATURAL|UNION|HAVING)\b)"
    r"(?P<alias>[A-Za-z_]\w*))?",
    re.IGNORECASE,
)


def _clause(sql: str, keyword: str) -> tuple[str, int]:
    """Return (text, start_offset) of a top-level-ish clause, or ('', -1)."""
    m = re.search(r"\b" + keyword + r"\b", sql, re.IGNORECASE)
    if not m:
        return "", -1
    rest = sql[m.end():]
    end = re.search(
        r"\b(GROUP\s+BY|ORDER\s+BY|HAVING|LIMIT|UNION|WINDOW|FETCH|OFFSET)\b|;",
        rest, re.IGNORECASE,
    )
    return (rest[: end.start()] if end else rest), m.end()


def analyze(sql: str) -> list[Finding]:
    clean = _strip_noise(sql)
    findings: list[Finding] = []
    joins = list(_JOIN_RE.finditer(clean))
    where, where_at = _clause(clean, "WHERE")

    for m in joins:
        kind = (m.group("kind") or "INNER").upper()
        table = m.group("table")
        alias = m.group("alias")
        if alias and alias.lower() in _RESERVED:
            alias = None
        ref = alias or table.split(".")[-1]
        line = _line(clean, m.start())
        after = clean[m.end():]
        on_m = re.match(r"\s*(ON|USING)\b", after, re.IGNORECASE)

        if kind == "NATURAL":
            findings.append(Finding(
                "SJ003", "warning", line,
                "NATURAL JOIN matches on every same-named column",
                "Adding a column to either table later silently changes "
                "which rows match, with no error.",
                "Replace it with an explicit JOIN ... ON a.id = b.id.",
            ))
        elif kind == "CROSS":
            findings.append(Finding(
                "SJ004", "warning", line,
                "CROSS JOIN produces every combination of rows",
                "100 rows x 100 rows = 10,000 rows. Intended for calendars/"
                "grids, a bug almost everywhere else.",
                "If you meant matching rows, use JOIN ... ON with the key. "
                "If the cross product is intended, keep it and add a comment.",
            ))
        elif not on_m:
            findings.append(Finding(
                "SJ002", "error", line,
                f"{kind} JOIN on '{table}' has no ON/USING condition",
                "Without a condition this is a cartesian product: every row "
                "of the left side paired with every row of the right side.",
                f"Add the matching key, e.g. JOIN {table} ON {ref}.id = "
                "<left>.id, or write CROSS JOIN if that is truly intended.",
            ))

        # ON-clause checks
        if on_m and on_m.group(1).upper() == "ON":
            on_text, _ = _on_clause(after[on_m.end():])
            if re.search(r"\b1\s*=\s*1\b|\bTRUE\b", on_text, re.IGNORECASE):
                findings.append(Finding(
                    "SJ010", "error", line,
                    "JOIN ... ON 1=1 matches everything",
                    "A constant-true condition is a cartesian product in "
                    "disguise and usually a leftover debugging shortcut.",
                    "Replace it with the real key equality.",
                ))
            if re.search(r"\bOR\b", on_text, re.IGNORECASE):
                findings.append(Finding(
                    "SJ008", "warning", line,
                    "OR inside a JOIN condition",
                    "OR in ON often duplicates rows (a row can match via "
                    "both branches) and blocks index use on many databases.",
                    "Split into two JOINs/UNION, or move the alternative "
                    "condition to WHERE if it is really a filter.",
                ))
            if re.search(r"<>|!=", on_text):
                findings.append(Finding(
                    "SJ009", "warning", line,
                    "Non-equality (<> / !=) JOIN condition",
                    "Every left row matches almost every right row, so the "
                    "result explodes in size.",
                    "If you want rows with NO match, use LEFT JOIN ... WHERE "
                    "right.id IS NULL or NOT EXISTS instead.",
                ))
            same = re.search(
                r"\b(\w+)\.(\w+)\s*=\s*\1\.\2\b", on_text, re.IGNORECASE)
            if same:
                findings.append(Finding(
                    "SJ011", "error", line,
                    f"JOIN condition compares {same.group(1)}.{same.group(2)} "
                    "to itself",
                    "A column always equals itself (except NULL), so this "
                    "condition filters nothing and pairs up unrelated rows.",
                    "One side should be the other table's key, e.g. "
                    "a.id = b.a_id.",
                ))

        # LEFT/RIGHT JOIN nullified by WHERE (the classic silent bug)
        if kind in ("LEFT", "RIGHT") and where:
            ref_re = re.compile(r"\b" + re.escape(ref) + r"\.(\w+)", re.IGNORECASE)
            hits = list(ref_re.finditer(where))
            guarded = re.search(
                r"\bOR\b[^;]*\b" + re.escape(ref) + r"\.\w+\s+IS\s+NULL\b",
                where, re.IGNORECASE)
            only_is_null = hits and all(
                re.match(r"\s+IS\s+NULL\b", where[h.end():], re.IGNORECASE)
                for h in hits)
            if hits and not guarded and not only_is_null:
                findings.append(Finding(
                    "SJ001", "error", _line(clean, where_at + hits[0].start()),
                    f"WHERE filter on '{ref}' cancels your {kind} JOIN",
                    f"{kind} JOIN keeps unmatched rows with NULLs in {ref}, "
                    f"but WHERE {ref}.{hits[0].group(1)} ... rejects those "
                    "NULL rows, silently turning it into an INNER JOIN.",
                    f"Move the {ref} condition into the ON clause, or add "
                    f"OR {ref}.<key> IS NULL if unmatched rows must survive.",
                ))

    # Comma (implicit) join
    from_m = re.search(r"\bFROM\b", clean, re.IGNORECASE)
    if from_m:
        from_text = clean[from_m.end():]
        stop = re.search(r"\b(WHERE|GROUP\s+BY|ORDER\s+BY|LIMIT|JOIN|LEFT|"
                         r"RIGHT|INNER|CROSS|FULL)\b|;", from_text, re.IGNORECASE)
        segment = from_text[: stop.start()] if stop else from_text
        # ignore commas inside parentheses (subqueries/functions)
        depth, comma = 0, False
        for ch in segment:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif ch == "," and depth == 0:
                comma = True
        if comma:
            findings.append(Finding(
                "SJ005", "warning", _line(clean, from_m.start()),
                "Comma join in FROM (implicit join)",
                "FROM a, b pairs every row with every row unless WHERE "
                "happens to filter it, and the join logic hides in WHERE.",
                "Rewrite as FROM a JOIN b ON a.id = b.a_id so the "
                "relationship is explicit.",
            ))

    if joins and re.search(r"\bSELECT\s+(DISTINCT\s+)?(\w+\.)?\*", clean, re.IGNORECASE):
        m = re.search(r"\bSELECT\b", clean, re.IGNORECASE)
        findings.append(Finding(
            "SJ006", "warning", _line(clean, m.start()),
            "SELECT * with a JOIN",
            "Both tables' columns come back, same-named columns collide, "
            "and adding a column later changes your result shape.",
            "List the columns you need, qualified with table aliases.",
        ))

    if joins and re.search(r"\bSELECT\s+DISTINCT\b", clean, re.IGNORECASE):
        m = re.search(r"\bSELECT\b", clean, re.IGNORECASE)
        findings.append(Finding(
            "SJ007", "warning", _line(clean, m.start()),
            "DISTINCT together with a JOIN",
            "DISTINCT here often just hides duplicate rows created by a "
            "one-to-many join instead of fixing the duplication.",
            "Check whether the join multiplies rows; aggregate or use "
            "EXISTS if you only need matching parents.",
        ))

    findings.sort(key=lambda f: (f.line, f.rule))
    return findings


def _on_clause(rest: str) -> tuple[str, int]:
    end = re.search(
        r"\b(LEFT|RIGHT|FULL|INNER|CROSS|NATURAL)?\s*(OUTER\s+)?JOIN\b|"
        r"\b(WHERE|GROUP\s+BY|ORDER\s+BY|HAVING|LIMIT|UNION)\b|;",
        rest, re.IGNORECASE)
    return (rest[: end.start()] if end else rest), 0
