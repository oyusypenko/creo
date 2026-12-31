---
id: PRC-06
title: Recipes or scripts copied between products drift apart
class: process
modules: []
stages: [prelaunch, launch, growth, recovery]
needs: []
check_kind: script
seen_on: 2
status: active
last_verified: 2026-12-30
---

## Symptom

The same fix is needed in several repositories. One copy has a rule or bug fix the others
lack, or a copied script still names another product.

## Check

1. Find project scripts and skill files that duplicate engine functions.
2. Compare them with the engine's copy by content.
3. Run the extraction test: engine files hold no product-specific value, and each product
   value comes from its contract or adapters.
4. Flag a recipe that exists in more than one place.

## Causes

1. A product started by copying another product's folder.
2. The engine lacked a feature, so a local variant grew.
3. Fixes were made in place and never sent back.

## Confirm

- Pure copy: differences are only names and paths, which belong in the contract.
- Real variant: the logic differs because the product differs; it belongs behind a port.
- Lost fix: one copy has a correction that applies everywhere.

## Handling

1. Keep one copy in the engine and delete duplicates once the engine covers them. (tracking change)
2. Move product values into the contract or an adapter. (tracking change)
3. Send fixes back as lessons in the outbox. (tracking change)
4. Owner approves removal in each product's own pull request. (owner action)

## Do not

The seed list records none. In line with the engine's rules:
- Do not copy product details into the engine while merging copies.
- Do not delete a local script before the engine's replacement has run for that product.

## Verdict

Number of duplicated recipes and scripts per product falls to zero, and the extraction test
passes. Check evidence level; no hold period.
Confounders: deliberate local variants behind ports.

## Evidence

- Seen on 2 of the reviewed sites.
- No public source recorded.
