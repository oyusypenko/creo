"""Page facts from one HTML document."""

from __future__ import annotations

from creo_seo import htmlmeta

PAGE = """<!doctype html><html lang="en"><head><title> A  title </title>
<meta name="description" content="About it"><meta name="robots" content="index, follow">
<meta name="googlebot" content="noindex">
<link rel="canonical" href="/a/"><link rel="alternate" hreflang="de" href="/de/a/">
<script type="application/ld+json">[{"@type":"Article","author":{"@type":"Person"}}]</script>
<script type="application/ld+json">{broken</script>
</head><body><nav><a href="/x#top">menu words</a></nav><h1>Head <em>line</em></h1>
<svg><title>icon</title></svg><p>Some main text here.</p><a href="mailto:a@example.com">m</a>
</body></html>"""


def test_extract():
    facts = htmlmeta.extract(PAGE, "https://www.example.com/a/")
    assert (facts.title, facts.meta_description, facts.lang) == ("A title", "About it", "en")
    assert facts.robots_meta == "index, follow" and facts.agent_meta == {"googlebot": "noindex"}
    assert facts.canonical == "https://www.example.com/a/"
    assert facts.hreflang == [("de", "https://www.example.com/de/a/")]
    assert facts.h1 == ["Head line"]
    assert facts.links == ["https://www.example.com/x"]
    assert facts.jsonld_types == {"Article", "Person"}
    assert len(facts.jsonld) == 1 and len(facts.jsonld_errors) == 1
    assert facts.has_main_text and facts.word_count > 4
    assert facts.outside_head == []


def test_empty_shell_and_metadata_in_body():
    facts = htmlmeta.extract("<html><body><div id=root></div><script>var a = 'many words';"
                             "</script><title>Late</title></body></html>", "https://example.com/")
    assert not facts.has_main_text and facts.word_count == 0
    assert facts.outside_head == ["title"]
