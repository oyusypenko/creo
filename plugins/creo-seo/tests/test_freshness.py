"""Stale years in content files."""

from __future__ import annotations

from datetime import date

import pytest

from creo_seo import freshness

TODAY = date(2026, 6, 1)


def run(tmp_path, name, text):
    (tmp_path / name).write_text(text, encoding="utf-8")
    found, _ = freshness.check(tmp_path, [name], today=TODAY)
    return [(f.line, f.year) for f in found]


def test_markdown_skips_code_history_and_copyright_per_line(tmp_path):
    text = ("---\ntitle: Best tools 2024\ndateModified: 2026-05-20\n---\n# Guide for 2026\n\n"
            "```\n# old 2020\n```\n## History since 2019\n## Copyright 2020\n## Plans for 2025\n"
            "Body text from 2001 is not a heading.\n")
    assert run(tmp_path, "a.md", text) == [(2, 2024), (12, 2025)]


def test_current_year_is_stale_only_in_an_old_file(tmp_path):
    assert run(tmp_path, "a.mdx", "---\ndateModified: 2026-01-01\n---\n# Guide 2026\n") == [(4, 2026)]
    assert run(tmp_path, "b.mdx", "# Guide 2026\n") == []


def test_html_json_and_tsx(tmp_path):
    html = ('<title>Offers 2024</title>\n<meta name="description" content="Updated for 2023">\n'
            "<pre><h2>2019</h2></pre>\n<h2>\n Deals 2025\n</h2>\n")
    assert run(tmp_path, "a.html", html) == [(1, 2024), (2, 2023), (4, 2025)]
    data = '{\n  "title": "Top 2024",\n  "datePublished": "2020-01-01",\n  "body": "in 2010"\n}\n'
    assert run(tmp_path, "a.json", data) == [(2, 2024)]
    code = ('// title: "2001"\nexport const metadata = {\n  title: "Ranking 2025",\n};\n'
            "const url = 'https://www.example.com/x';\nreturn <h1>Winners 2024</h1>;\n")
    assert run(tmp_path, "a.tsx", code) == [(3, 2025), (6, 2024)]


def test_patterns_stay_inside_the_root(tmp_path):
    with pytest.raises(ValueError):
        freshness.check(tmp_path, ["../*.md"], today=TODAY)
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "a.md").write_text("# 2001")
    assert freshness.check(tmp_path, ["**/*.md"], today=TODAY) == ([], [])
