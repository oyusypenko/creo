# Lessons: from a product back to the catalog

A lesson is a failure class that is not in the catalog, a recipe that stopped
working, or a judged result that confirms or contradicts an entry. It starts in
the project's `upstream_outbox` and reaches the catalog only through a person.

All commands name the project with `--contract`, before the group:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" --contract <path to seo.toml> lessons list
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" --contract <path to seo.toml> lessons check
```

`portfolio list` shows each contract path. Exit 3: the contract maps no
`paths.upstream_outbox`; say so, the project keeps no lessons until it does.

## Check

`lessons check [FILE]` validates the format and scrubs for product details
(site name, hosts, family ids and path words, mapped paths, addresses,
identifying figures, credential shapes). Exit 0: all pass. Exit 1: show each
finding with its line. Fix by rewriting the sentence in generic words: relative
figures (percentages, ratios) and dates, no names, no paths. Never obfuscate a
word to get past the check. The script cannot detect person names or a
recognisable business description: read the text for those yourself and tell
the owner to.

## Draft

Only when the person asks:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py" --contract <path> lessons new \
  --catalog-id <ID|new> --class <class> --evidence <controlled|before-after|check> \
  --symptom "<text>" --tried "<text>" --result "<text>" --proposed "<text>"
```

`--class` is required for a new entry (indexation, crawl, content, trust,
measurement, geo, locales, launch, privacy, attribution, process). Add
`--change-id <id>` for each judged change it rests on, `--module`, `--stage`,
`--kind` (new_entry, entry_change, recipe_fix, rule_check_date) as they apply.
Then run `lessons check`. An inconclusive verdict is not a lesson about what
works.

## Promotion

1. `lessons check` must pass for the file.
2. Look for an existing entry: `catalog list`, `catalog show <ID>`.
3. A new entry needs a second product showing the problem or the owner's
   decision. A candidate in
   `${CLAUDE_PLUGIN_ROOT}/reference/catalog/CANDIDATES.md` enters on a first
   sighting or by decision.
4. Prepare the proposed text and show it in the conversation. For an existing
   entry: only the changed lines, plus the new `seen_on` and `last_verified`.
   For a new one, the entry format:

```
---
id: XXX-NN
title: <generic sentence>
class: <class>
modules: []
stages: [<stages where it applies>]
needs: []
check_kind: <copy the kind used by a similar entry>
seen_on: 1
status: active
last_verified: <date>
---

## Symptom
## Check
## Causes
## Confirm
## Handling
## Do not
## Verdict
## Evidence
```

   All eight sections are filled. "Do not" grows only from judged results or
   engine documentation. Run the generic text past the same questions as the
   scrub: no product, host, path, family or identifying figure.
5. Stop there. A person edits the catalog in the engine's own repository, then
   runs there `catalog validate` and `catalog index --write`. Do not edit the
   installed plugin, do not commit, do not open a pull request.
6. After the person says it was accepted, they (or you, on request) set
   `promoted_as: <ID>` in the lesson's front matter, so the board stops counting
   it as waiting.
