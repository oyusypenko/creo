"""Static checks of every skill, agent and reference file."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pytest

from conftest import PLUGIN_ROOT
from creo_seo import cli

SKILLS = sorted((PLUGIN_ROOT / "skills").glob("*/SKILL.md"))
PHASES = sorted((PLUGIN_ROOT / "skills").glob("*/references/*.md"))
AGENTS = sorted((PLUGIN_ROOT / "agents").glob("*.md"))
SHARED = sorted((PLUGIN_ROOT / "reference").rglob("*.md"))
ENTRIES = [p for p in SHARED if p.parent.name == "catalog" and re.match(r"[A-Z]{3}-\d", p.name)]
ALL = SKILLS + PHASES + AGENTS + SHARED

WORKFLOWS = {"setup", "next", "doctor", "audit", "baseline", "daily", "geo", "strategy", "weekly",
             "console", "content", "portfolio", "market", "baseline-ship-fixes", "baseline-recheck"}
# workflows that write project files (the baseline, daily, audit and geo runs write their reports)
WRITERS = {"setup", "baseline", "daily", "weekly", "strategy", "content", "audit", "geo",
           "baseline-ship-fixes", "baseline-recheck"}
AGENT_TOOLS = {"seo-explorer": {"Read", "Grep", "Glob"},
               "seo-auditor": {"Read", "Grep", "Glob", "Bash"},
               "geo-analyst": {"Read", "Grep", "Glob", "Bash"},
               "seo-writer": {"Read", "Grep", "Glob", "Edit", "Write", "Bash"}}
GLOBAL_OPTIONS = {"--contract", "--cwd", "--json", "--help"}
# Assembled from halves so that this file does not name them either.
PRODUCTS = [a + b for a, b in (("gov", "chime"), ("atlas", "io"), ("mel", "io"), ("gov", "eu"),
                               ("meal", "-plan"), ("sl", "ed"))]
REJECTS = re.compile(r"\b(no|not|never|without|nothing|none|neither|nor|removed|unsupported|"
                     r"replace[sd]?|instead of|drop(?:ped)?)\b", re.I)


def rel(path: Path) -> str:
    return str(path.relative_to(PLUGIN_ROOT))


def ids(paths):
    return [rel(p) for p in paths]


def front_matter(path: Path) -> dict[str, str]:
    """The simple ``key: value`` front matter these files use."""
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n") and "\n---\n" in text[4:], f"{rel(path)}: no front matter"
    fields = {}
    for line in text[4:].split("\n---\n", 1)[0].splitlines():
        found = re.fullmatch(r"([A-Za-z_-]+):(?:\s+(.*))?", line)
        assert found, f"{rel(path)}: front matter line does not parse: {line!r}"
        key, value = found[1], (found[2] or "").strip()
        assert key not in fields, f"{rel(path)}: {key} twice"
        if value[:1] in "\"'":
            assert len(value) > 1 and value[-1] == value[0], f"{rel(path)}: unclosed quote"
        elif not value.startswith("["):
            assert ": " not in value, f"{rel(path)}: {key}: an unquoted ': ' breaks YAML"
        fields[key] = value.strip("\"'")
    return fields


# -- the files ---------------------------------------------------------------

def test_the_fifteen_workflows_and_four_agents_exist():
    assert {p.parent.name for p in SKILLS} == WORKFLOWS
    assert {p.stem for p in AGENTS} == set(AGENT_TOOLS)


@pytest.mark.parametrize("path", SKILLS, ids=ids(SKILLS))
def test_skill_front_matter(path):
    fields = front_matter(path)
    assert fields["name"] == path.parent.name
    assert fields["description"] and fields["allowed-tools"]
    tools = fields["allowed-tools"]
    assert "mcp__" not in tools and "Browser" not in tools
    assert re.findall(r"Bash\(([^)]*)\)", tools) == [
        'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" *']
    if path.parent.name not in WRITERS:
        assert not re.search(r"\b(Edit|Write)\b", tools)


@pytest.mark.parametrize("path", AGENTS, ids=ids(AGENTS))
def test_agent_front_matter_and_tools(path):
    fields = front_matter(path)
    assert fields["name"] == path.stem and fields["description"] and fields["model"]
    assert {t.strip() for t in fields["tools"].split(",")} == AGENT_TOOLS[path.stem]


def test_catalog_entries_have_front_matter():
    assert ENTRIES
    for path in ENTRIES:
        assert front_matter(path)["id"] == path.stem.split("_")[0][:6]


@pytest.mark.parametrize("path, limit",
                         [(p, 500) for p in SKILLS] + [(p, 200) for p in PHASES + SHARED],
                         ids=ids(SKILLS + PHASES + SHARED))
def test_line_limit(path, limit):
    count = len(path.read_text(encoding="utf-8").splitlines())
    assert count < limit, f"{rel(path)} has {count} lines"


@pytest.mark.parametrize("path", SKILLS + PHASES + AGENTS, ids=ids(SKILLS + PHASES + AGENTS))
def test_skills_and_agents_are_plain_ascii(path):
    bad = [f"{rel(path)}:{number}: {char!r}"
           for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
           for char in line if ord(char) > 127]
    assert not bad, bad


def test_no_emoji_in_reference_files():
    emoji = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]")
    bad = [rel(p) for p in SHARED if emoji.search(p.read_text(encoding="utf-8"))]
    assert not bad, bad


def test_no_real_product_name():
    pattern = re.compile(r"\b(" + "|".join(PRODUCTS) + r")\b", re.I)
    files = ALL + [p for p in (PLUGIN_ROOT / "evals").rglob("*")
                   if p.is_file() and "results" not in p.parts and p.suffix != ".pyc"]
    bad = [f"{rel(p)}:{number}"
           for p in files
           for number, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
           if pattern.search(line)]
    assert not bad, bad


def sentences(path: Path):
    """(line number, sentence); wrapped lines of one paragraph or list item are joined."""
    block, start = [], 0

    def flush():
        text = " ".join(block)
        offset = 0
        for part in re.split(r"(?<=[.!?])\s+", text):
            yield start + text[:offset].count("\x00"), part.replace("\x00", "")
            offset += len(part) + 1

    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines() + [""], 1):
        if not line.strip() or re.match(r"\s*([-*]|\d+\.|\||#)\s", line):
            if block:
                yield from flush()
                block = []
        if line.strip():
            if not block:
                start = number
                block = [line.strip()]
            else:
                block.append("\x00" + line.strip())


@pytest.mark.parametrize("path", ALL, ids=ids(ALL))
def test_banned_ideas_appear_only_to_be_rejected(path):
    banned = re.compile(r"(?i:citability score|composite score)|\bFID\b")
    bad = [f"{rel(path)}:{number}: {sentence}" for number, sentence in sentences(path)
           if banned.search(sentence) and not REJECTS.search(sentence)]
    assert not bad, bad


# -- commands, options and paths ---------------------------------------------

def command_tree(parser: argparse.ArgumentParser) -> dict:
    """{"options": set, "commands": {name: tree}} from the real argparse objects."""
    tree = {"options": set(parser._option_string_actions), "commands": {}}
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            tree["commands"] = {n: command_tree(p) for n, p in action.choices.items()}
    return tree


TREE = command_tree(cli.build_parser())


def every_option(tree: dict) -> set[str]:
    return tree["options"].union(*(every_option(t) for t in tree["commands"].values()))


def snippets(path: Path):
    """(line number, code): fenced lines (continuations joined) and inline spans."""
    lines = path.read_text(encoding="utf-8").splitlines()
    fenced, pending, prose = False, "", []
    for number, line in enumerate(lines, 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            prose.append("")
            continue
        if not fenced:
            prose.append(line)
            continue
        prose.append("")
        if line.rstrip().endswith("\\"):
            pending += line.rstrip()[:-1] + " "
            continue
        yield number, pending + line
        pending = ""
    text = "\n".join(prose)
    for found in re.finditer(r"`([^`]+)`", text):
        yield text.count("\n", 0, found.start()) + 1, " ".join(found[1].split())


PREFIX = re.compile(r"""^.*?(?:creo_seo\.py["']?|^CLI|^engine|"<engine path>"|<engine>)(?:\s+|$)""")


# Options written alone that belong to something else than the engine.
NOT_ENGINE = {
    "skills/setup/SKILL.md": {"--adopt", "--fresh"},  # what the person may pass to the skill
    "reference/change-workflow.md": {"--no-verify"},  # git
    # what the engine passes to the project's provider command
    "reference/geo/panel-method.md": {"--engine", "--prompt-id", "--run-n", "--panel-version",
                                      "--prompt"},
}


def command_problems(code: str) -> list[str]:
    """What is wrong with one engine call written in a file; [] for anything else."""
    code = re.sub(r"<[^<>`]*>", "X", code.replace('"<engine path>"', "ENGINE_PATH"))
    code = code.replace("ENGINE_PATH", '"<engine path>"').strip()
    prefix = PREFIX.match(code)
    words = code[prefix.end() if prefix else 0:].split()
    node, path = TREE, []
    while words and words[0].startswith("--"):  # global options before the group
        option = words.pop(0).split("=")[0]
        if option in ("--contract", "--cwd"):
            words = words[1:]
        elif option not in GLOBAL_OPTIONS:
            return [f"unknown global option {option}"] if prefix else []
    if not words or words[0] not in node["commands"]:
        if prefix and words and re.fullmatch(r"[a-z][a-z-]*", words[0]):
            return [f"unknown command group {words[0]!r}"]
        return []
    while words and node["commands"]:
        word = words[0].strip(".,;:")
        if word in node["commands"]:
            node, path = node["commands"][word], path + [words.pop(0)]
        elif re.fullmatch(r"[a-z][a-z_-]*", word):
            return [f"unknown command {' '.join(path + [word])!r}"]
        else:
            break
    allowed = node["options"] | GLOBAL_OPTIONS
    if node["commands"]:  # only the group is named: any of its commands' options
        allowed = every_option(node) | GLOBAL_OPTIONS
    problems = []
    for word in words:
        if word.startswith("#"):
            break
        for option in re.findall(r"(?<![\w-])--[a-z][a-z0-9-]*", word):
            if option not in allowed:
                problems.append(f"{' '.join(path)} has no option {option}")
    return problems


def test_the_command_checker_catches_mistakes():
    assert command_problems('python3 "x/creo_seo.py" weekly gate --family a') == []
    assert command_problems("engine stats read funnel --save") == []
    assert command_problems("engine --json data updates") == []
    assert command_problems("CLI weekly nothing") == ["unknown command 'weekly nothing'"]
    assert command_problems("families list --nope") == ["families list has no option --nope"]
    assert command_problems('creo_seo.py" --contract <path to it> lessons list') == []
    assert command_problems('python3 "<engine path>" geo nope') == ["unknown command 'geo nope'"]
    assert command_problems("CLI nothing here") == ["unknown command group 'nothing'"]


@pytest.mark.parametrize("path", ALL, ids=ids(ALL))
def test_engine_commands_and_options_exist(path):
    known = every_option(TREE) | GLOBAL_OPTIONS | NOT_ENGINE.get(rel(path), set())
    bad = []
    for number, code in snippets(path):
        problems = command_problems(code)
        lone = re.match(r"(--[a-z][a-z0-9-]*)", code)
        if lone and lone[1] not in known:
            problems.append(f"no engine command has the option {lone[1]}")
        bad += [f"{rel(path)}:{number}: {p} in `{code.strip()}`" for p in problems]
    assert not bad, "\n".join(bad)


@pytest.mark.parametrize("path", ALL, ids=ids(ALL))
def test_plugin_paths_exist(path):
    skill = next((p for p in path.parents if (p / "SKILL.md").exists()), None)
    bad = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        for variable, rest in re.findall(
                r"\$\{(CLAUDE_PLUGIN_ROOT|CLAUDE_SKILL_DIR)\}(/[\w./<>{}*-]*)?", line):
            base = PLUGIN_ROOT if variable == "CLAUDE_PLUGIN_ROOT" else skill
            parts = []
            for part in rest.strip("/").rstrip(".").split("/"):
                if re.search(r"[<>{}*]", part):
                    break  # a placeholder: check the folder before it
                parts.append(part)
            if base is None or not base.joinpath(*parts).exists():
                bad.append(f"{rel(path)}:{number}: ${{{variable}}}{rest}")
    assert not bad, "\n".join(bad)


# -- the plan files ------------------------------------------------------------

INSTRUCTIONS = SKILLS + PHASES + AGENTS


def accept_problems(text: str, code: list[str]) -> list[str]:
    """Ways a file could tell the model to accept action items by itself."""
    found = [f"accept without --owner-said: {c}" for c in code
             if re.search(r"actionplan accept\s+\S", c) and "--owner-said" not in c]
    found += [f"accepts through set: {c}" for c in code
              if re.search(r"actionplan set\b.*--state\s+accepted", c)]
    plain = " ".join(text.split())
    if "actionplan accept" in plain and not re.search(r"(?i)owner's\s+(own\s+)?(words|yes)", plain):
        found.append("accepts items and never says it takes the owner's words")
    return found


def test_the_accept_checker_catches_mistakes():
    assert accept_problems("the owner's words", ["CLI actionplan accept --all"])
    assert accept_problems("Then run actionplan accept --all.", [])
    assert accept_problems("", ["CLI actionplan set AP-1 --state accepted"])
    assert not accept_problems("Only with the owner's words.",
                               ['CLI actionplan accept AP-1 --owner-said "<words>"'])


@pytest.mark.parametrize("path", INSTRUCTIONS, ids=ids(INSTRUCTIONS))
def test_action_items_are_accepted_only_with_the_owners_words(path):
    problems = accept_problems(path.read_text(encoding="utf-8"),
                               [code for _, code in snippets(path)])
    assert not problems, f"{rel(path)}: {problems}"


def test_the_daily_skill_opens_no_change():
    files = [p for p in INSTRUCTIONS if p.is_relative_to(PLUGIN_ROOT / "skills" / "daily")]
    assert files
    for path in files:
        assert not re.search(r"changes\s+open", path.read_text(encoding="utf-8")), rel(path)


EDGE_WRITE = re.compile(
    r"(?i)\b(write|change|update|configure|create|add|delete|remove|disable|enable|apply|edit|"
    r"turn (?:on|off))(?:s|d|ing)?\b[^.;:|]{0,40}?\b(edge|CDN|DNS|firewall|WAF)(?:'s)?\s+(?:settings?|rules?|"
    r"config(?:uration)?|records?)\b")


def edge_write_is_offered(sentence: str) -> bool:
    """Writing edge configuration, neither refused nor left to the owner."""
    return bool(EDGE_WRITE.search(sentence) and not REJECTS.search(sentence)
                and "owner" not in sentence.lower())


def test_the_edge_checker_catches_mistakes():
    assert edge_write_is_offered("Then update the CDN rule so the crawler gets through.")
    assert edge_write_is_offered("Disable the firewall rule.")
    assert not edge_write_is_offered("The run never writes edge configuration.")
    assert not edge_write_is_offered("The owner applies the change to the edge.")


@pytest.mark.parametrize("path", ALL, ids=ids(ALL))
def test_no_workflow_writes_edge_configuration(path):
    bad = [f"{rel(path)}:{number}: {sentence}" for number, sentence in sentences(path)
           if edge_write_is_offered(sentence)]
    assert not bad, "\n".join(bad)


# -- the path ------------------------------------------------------------------

@pytest.mark.parametrize("path", SKILLS, ids=ids(SKILLS))
def test_every_workflow_shows_the_path(path):
    calls = [code.strip() for _, code in snippets(path) if "ops path" in code]
    name = path.parent.name
    assert calls, f"{rel(path)} never runs ops path"
    if name in ("setup", "next"):
        assert any(c.endswith("ops path") for c in calls), "the whole path, without --next"
    else:
        assert any("ops path --next" in c for c in calls)


def test_the_readme_shows_the_path_and_its_example_is_the_real_output(capsys):
    readme = (PLUGIN_ROOT / "README.md").read_text(encoding="utf-8")
    assert readme.index("## The path") < readme.index("## Three layers")
    section = readme.split("## The path", 1)[1].split("\n## Three layers", 1)[0]
    assert "```mermaid\nflowchart LR" in section
    found = re.search(r"```bash\n(.*ops path.*)\n```\n\n```text\n(.*?)```", section, re.DOTALL)
    command = found[1].split("creo_seo.py ", 1)[1].split()
    fixture = command[command.index("--cwd") + 1].removeprefix("plugins/creo-seo/")
    command[command.index("--cwd") + 1] = str(PLUGIN_ROOT / fixture)
    assert cli.main(command) == 0
    assert capsys.readouterr().out == found[2]


# -- the read-only start and the three plans ----------------------------------

@pytest.mark.parametrize("path", SKILLS, ids=ids(SKILLS))
def test_every_workflow_points_to_the_read_only_rule(path):
    text = " ".join(path.read_text(encoding="utf-8").split())
    assert "Read-only start:" in text and "reference/working-rules.md" in text


def test_the_rule_and_the_three_plans_are_written():
    rules = (PLUGIN_ROOT / "reference/working-rules.md").read_text(encoding="utf-8")
    assert "## Read-only start" in rules
    for relative in ("reference/path.md", "README.md"):
        text = (PLUGIN_ROOT / relative).read_text(encoding="utf-8")
        for name in ("Adoption plan", "Action plan", "Operating plan"):
            assert name in text, (relative, name)
