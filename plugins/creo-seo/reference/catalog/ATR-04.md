---
id: ATR-04
title: Revenue cannot be split by channel
class: attribution
modules: []
stages: [launch, growth, recovery]
needs: [outcomes]
check_kind: port
seen_on: 3
status: active
last_verified: 2026-12-30
---

## Symptom

The team can name sessions and maybe sign-ups per channel, but not what organic, AI or paid
traffic earns.

## Check

1. Through `health.coverage`, read paid accounts linked to a sign-up, with counts.
2. Check that linked accounts carry a first touch.
3. Where level L3 is offered, read the `revenue` report by channel and compare its total
   with the billing total for the same period.
4. Exclude test-mode billing and test accounts.
5. Cells under the minimum group size are `suppressed`, not zero.

## Causes

1. No first touch is stored (see ATR-01).
2. Payments are not linked to the account, or linked to an e-mail or a payer outside it.
3. Billing data lives in a provider the product never reads back.
4. Manual invoices and sales-led deals are not recorded on an account.

## Confirm

- Missing touch: linked accounts exist but have no channel.
- Missing link: billing records have no account id.
- Sales-led: the unlinked revenue is mostly manual deals.

## Handling

1. Store the account id on every checkout, subscription and invoice. (tracking change)
2. Backfill the link for past payments where it is certain; leave the rest unlinked. (tracking change)
3. Join payments to first touch in an aggregate view. (tracking change)
4. Show the unlinked share next to the split. (template)
5. Owner records source for manual deals. (owner action)

## Do not

The seed list records none. In line with the engine's rules:
- Do not spread unlinked revenue over channels in proportion: it invents data.
- Do not expose account-level payment rows through the statistics interface.

## Verdict

Share of paid accounts linked to a sign-up with a first touch. No control pages.
Hold: at least one billing cycle before reading revenue by channel.
Confounders: refunds, currency, small numbers per channel.

## Evidence

- Seen on 3 of the reviewed sites.
- No public source recorded.
