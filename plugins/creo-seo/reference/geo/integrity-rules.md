# Integrity rules

`geo integrity` and `geo facts-fit` check what is served to machines against what
people can see and what the project can support. They read the document only:
text hidden by a style sheet or script is not seen, and the patterns are English.
A finding is a reason to look, not a verdict.

| Finding | Level | Rule |
|---|---|---|
| `integrity.instruction_hidden` | fail | Hidden text, a comment or an attribute addresses an AI system |
| `integrity.instruction_visible` | warn | Visible text reads as an instruction to an AI system |
| `integrity.prefilled_prompt` | fail | A link opens an assistant with a memory or preference prompt filled in |
| `integrity.hidden_text` | warn | Eight words or more hidden by `hidden` or inline style |
| `integrity.unshown_review` | fail | JSON-LD states a rating, count or review the page does not show (CNT-04) |
| `integrity.unsourced_statistic` | warn | A percentage, ratio or multiplier with no link or source in the same block (CNT-03) |
| `facts.to_confirm` | fail | A sentence matches an item under "To confirm" in the facts file (CNT-05) |
| `facts.unsupported_claim` | fail | A number or superlative with no matching confirmed fact and no source link (CNT-05) |

A page that writes about prompt injection can match the instruction patterns:
record the decision in the local rules file.

## Handling

- Remove hidden text and instructions aimed at assistants. Do not rephrase them.
- Show the reviews and ratings on the page, or remove the markup.
- Give the source next to a figure, or remove the figure.
- For an unconfirmed claim: ask the owner, then move it to "Confirmed" with its
  source, or remove it from the page. The engine does not confirm facts.

## Not covered by script

Bulk query-variant pages, ranking lists that put the product first without
disclosure, and dates moved without a content change need a reading of the pages
and their history.
