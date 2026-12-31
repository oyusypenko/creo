"""hreflang, lang and untranslated copies on the locale fixture."""

from __future__ import annotations

import pytest

from creo_seo.checks.locales import with_locale

from test_audit import edit, run_audit

ARTICLE = "articles/packing-light/index.html"


def _found(root):
    code, document, _ = run_audit(root, "--checks", "LOC-01,LOC-02")
    return code, document["findings"]


def test_clean_locale_fixture_has_no_failure(copy_fixture):
    code, found = _found(copy_fixture("content-locales"))
    assert code == 0, found
    assert any(f["level"] == "info" and "no es version" in f["message"] for f in found)


def test_hreflang_that_is_not_reciprocal(copy_fixture):
    root = copy_fixture("content-locales")
    edit(root / "site/de" / ARTICLE,
         '<link rel="alternate" hreflang="en" href="https://www.example.org/articles/packing-light/">',
         "")
    code, found = _found(root)
    assert code == 1
    assert any(f["catalog_id"] == "LOC-01" and "not reciprocal" in f["message"] for f in found)


@pytest.mark.parametrize("old,new,catalog,text", [
    ('<html lang="fr">', '<html lang="en">', "LOC-02", "html lang"),
    ('href="https://www.example.org/fr/articles/packing-light/">\n  <meta',
     'href="https://www.example.org/articles/packing-light/">\n  <meta', "LOC-01",
     "canonical names another"),
    ("Packing light (fr)</h1>", "Packing light (en)</h1>", "LOC-02", "untranslated copy"),
])
def test_seeded_locale_faults(copy_fixture, old, new, catalog, text):
    root = copy_fixture("content-locales")
    edit(root / "site/fr" / ARTICLE, old, new)
    code, found = _found(root)
    assert code == 1
    assert any(f["catalog_id"] == catalog and text in f["message"] for f in found), found


def test_missing_x_default_is_a_warning(copy_fixture):
    root = copy_fixture("content-locales")
    edit(root / "site" / ARTICLE, 'hreflang="x-default"', 'hreflang="en"')
    code, found = _found(root)
    assert any(f["level"] == "warn" and "x-default" in f["message"] for f in found)


def test_locale_paths(copy_fixture):
    from creo_seo.resolver import resolve

    contract = resolve(cwd=copy_fixture("content-locales")).contract
    base = "https://www.example.org/articles/a/"
    german = "https://www.example.org/de/articles/a/"
    assert with_locale(base, "de", contract) == german
    assert with_locale(german, "en", contract) == base
