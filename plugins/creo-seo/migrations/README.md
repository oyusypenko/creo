# Migrations

A migration moves a project from an older shape to the current one. It is a
module `NNNN_name.py` in this folder with:

| Name | Meaning |
|---|---|
| `ID`, `TITLE` | Number and one-line description |
| `applies(root)` | Evidence paths; an empty list means it does not apply |
| `propose(root, **options)` | The proposal with a `diff` preview; writes nothing |
| `apply(proposal)` | Creates the new files and returns their paths |

Rules: preview first; only with `--apply`; create new files only; never move,
edit or delete a project file; never overwrite.

Commands: `creo_seo.py migrate status [DIR]` and
`creo_seo.py migrate propose [DIR] [--apply]`.

| Migration | What it does |
|---|---|
| `0001_legacy_layout.py` | Older toolkit layout to a contract that maps the files where they are |
