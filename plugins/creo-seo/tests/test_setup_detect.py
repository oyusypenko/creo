"""setup detect: what it reads from a project tree, and what it never opens."""

from __future__ import annotations

import builtins
import io
import json
import re
import shutil
from pathlib import Path

import pytest

from conftest import run_cli
from creo_seo import setup_adopt, setup_detect

PROJECTS = Path(__file__).parent / "data" / "projects"


@pytest.fixture
def filerouted(tmp_path):
    return Path(shutil.copytree(PROJECTS / "filerouted", tmp_path / "filerouted"))


def put(root: Path, relative: str, text: str = "") -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_dynamic_routes_become_family_proposals(filerouted):
    found = setup_detect.detect(filerouted)
    routes = {r["path"]: r for r in found["routes"]}
    assert routes["/[locale]/blog/[slug]"]["dynamic"]
    assert not routes["/signup"]["dynamic"]
    assert "/[locale]/pricing" in routes and not any("private" in p for p in routes)
    families = {f["id"]: f for f in found["families"]}
    assert set(families) == {"blog", "products", "docs"}
    assert all(f["status"] == "to confirm" for f in families.values())
    blog = re.compile(families["blog"]["pattern"])
    assert blog.search("/blog/a-post") and blog.search("/de/blog/a-post/")
    assert not blog.search("/blog") and not blog.search("/fr/blog/a-post")
    assert families["blog"]["kind"] == "content" and families["products"]["kind"] == "record"
    assert re.search(families["docs"]["pattern"], "/docs/a/b/c")


def test_signals_carry_evidence(filerouted):
    found = setup_detect.detect(filerouted)
    assert found["stack"]["framework"] == "next"
    assert found["stack"]["apps"][0]["routers"] == ["app"]
    assert found["hosts"][0]["value"] in ("www.example.com", "example.com")
    assert [item["value"] for item in found["locales"]] == ["de", "en"]
    assert "app/sitemap.ts" in found["sitemap_sources"]
    assert "app/robots.ts" in found["robots_sources"]
    assert "lib/structured-data.ts" in found["structured_data"]
    assert {"/signup", "/[locale]/pricing"} <= {c["value"] for c in found["conversion_points"]}
    categories = {a["category"] for a in found["analytics"]}
    assert {"product analytics", "tag manager"} <= categories
    assert found["scheduled_workflows"][0]["cron"] == ["0 5 * * 1"]
    assert {m["module"] for m in found["module_suggestions"]} == {"locales", "edge", "assistant-surface"}
    for key in ("hosts", "locales", "conversion_points", "analytics", "hosting", "assistant_surface"):
        assert all(item["evidence"] for item in found[key]), key


@pytest.mark.parametrize("files,framework,route", [
    ({"package.json": '{"dependencies":{"astro":"5"}}', "src/pages/posts/[slug].astro": ""},
     "astro", "/posts/[slug]"),
    ({"package.json": '{"dependencies":{"nuxt":"3"}}', "pages/items/[id].vue": ""}, "nuxt", "/items/[id]"),
    ({"package.json": '{"devDependencies":{"@sveltejs/kit":"2"}}',
      "src/routes/items/[id]/+page.svelte": ""}, "sveltekit", "/items/[id]"),
    ({"package.json": '{"dependencies":{"@remix-run/react":"2"}}', "app/routes/items.$id.tsx": ""},
     "remix", "/items/[id]"),
    ({"package.json": '{"dependencies":{"next":"14"}}', "pages/items/[id].tsx": "", "pages/_app.tsx": "",
      "pages/api/x.ts": ""}, "next", "/items/[id]"),
    ({"index.html": "", "about/index.html": ""}, "static", "/about"),
])
def test_file_routers(tmp_path, files, framework, route):
    for name, text in files.items():
        put(tmp_path, name, text)
    found = setup_detect.detect(tmp_path)
    assert found["stack"]["framework"] == framework
    assert route in [r["path"] for r in found["routes"]]
    assert not any("api" in r["path"] or "_app" in r["path"] for r in found["routes"])


def test_static_language_folders_are_locales(tmp_path):
    for name in ("index.html", "de/index.html", "fr/index.html", "about/index.html"):
        put(tmp_path, name)
    assert [item["value"] for item in setup_detect.detect(tmp_path)["locales"]] == ["de", "fr"]


def test_unknown_project_is_a_valid_answer(tmp_path):
    found = setup_detect.detect(tmp_path)
    assert found["stack"]["framework"] == "unknown" and found["families"] == []


def test_dependency_and_build_folders_are_skipped_and_walk_is_capped(tmp_path, monkeypatch):
    put(tmp_path, "node_modules/pkg/package.json", '{"dependencies":{"next":"1"}}')
    put(tmp_path, "dist/index.html")
    put(tmp_path, "env-x/pyvenv.cfg")
    put(tmp_path, "a.txt")
    put(tmp_path, "b.txt")
    assert setup_detect.walk(tmp_path).files == ["a.txt", "b.txt"]
    monkeypatch.setattr(setup_detect, "MAX_FILES", 1)
    assert setup_detect.walk(tmp_path).truncated


def test_no_env_or_key_file_is_ever_opened(filerouted, monkeypatch):
    sentinel = "SENTINEL_HOST=https://sentinel.example.net\n"
    for name in (".env", ".env.local", ".env.example", "messages/.env", "service-account.json"):
        put(filerouted, name, sentinel)
    (filerouted / "next-sitemap.config.js").symlink_to(filerouted / ".env")
    real_open = io.open
    opened = []

    def guarded(file, *args, **kwargs):
        if not isinstance(file, int):
            name = Path(file).name
            assert not name.startswith(".env") and name != "service-account.json", file
            opened.append(name)
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", guarded)
    monkeypatch.setattr(io, "open", guarded)
    found = setup_detect.detect(filerouted)
    proposal = setup_adopt.propose(filerouted)
    assert opened
    assert "sentinel" not in json.dumps(found) + json.dumps(proposal)


def test_detect_command_prints_json_and_writes_nothing(filerouted):
    before = sorted(str(p) for p in filerouted.rglob("*"))
    code, out, err = run_cli(["setup", "detect", str(filerouted)])
    assert code == 0, err
    assert json.loads(out)["stack"]["framework"] == "next"
    assert sorted(str(p) for p in filerouted.rglob("*")) == before
