# The queue

`engine` = `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/creo_seo.py"`.

1. In stage `recovery` first store the ranking updates:
   `engine data pull algorithm_updates`. The stop condition needs them; when it
   is met, propose no change and return the decision to the owner.
2. Write the candidates to a JSON file outside the repository, a list of objects
   with `family`, `kind`, `evidence` (which list or finding), `direction`,
   `effort_days`; optionally `catalog_id`, `needs` (a capability), `opportunity`,
   `confidence`, `icp_fit`, `addresses` (an open alarm), `statement`, `page`.
   Take `opportunity` from `lists/opportunity.json` where it has a value; never
   invent one.
3. `engine analyze queue --file <file>`. It decides eligibility (held family,
   ruled-out or disabled catalog id, undeclared capability, open alarm, stop
   condition, a fix in progress, shipped or settling on the family) and order.
   Do not reorder or revive an item by argument.
   Leave out of the file any family that still has unfinished action-plan
   items (`engine actionplan list`): the script holds it only once a fix is in
   work.
4. Items without the numbers follow the ranked ones in the order given; say they
   are unranked.
5. Each queued item gets the sentence it will be judged by: what changes, which
   number, which direction. The weekly run (`/creo-seo:weekly`) takes them one
   at a time.
