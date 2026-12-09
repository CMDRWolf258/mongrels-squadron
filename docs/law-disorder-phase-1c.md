# Law & Disorder — Phase 1C contribution audit

Reviewed 2026-12-09 against main 4f4e18ede0a304493bafb5ba658ebde9c0224e03. This is a policy preservation audit, not live confirmation of Frontier's new BGS behavior.

## Findings

- `lib/frontier.js` and `lib/scout-activity.js` normalize redeemed vouchers separately from awards and combat bonds, retain the issuing faction amounts, use redemption system context, and exclude carrier redemptions under existing squad policy.
- `lib/order-activity.js` matches the positive faction share by activity type, issuer, redemption system and order work cycle; it does not require evidence of the system where a bounty was earned. Multiple candidate orders remain ambiguous. This is the existing accounting rule, not proof of BGS attribution.
- `lib/reward-rules.js` and `lib/reward-dry-run.js` keep configured reward rules, eligibility and entitlement calculations. Default bounty reward remains 1M per 1M redeemed, capped at the greater of 30M or target. No stored rules, ledger or payment history changed.
- `lib/frontier.js` and `lib/scout-activity.js` exclude black-market/stolen goods from eligible trade activity; Criminal commodity markets accepting stolen goods does not authorize a squad reward change.
- `js/wolf-bgs-order-preview.js` retains configured workload targets, counterweight calibration and system strategy; existing order wording already identifies system via the order itself.

## Unresolved live mechanics

Frontier's [Law & Disorder release notes](https://steamcommunity.com/app/359320/announcements/) ([dated patch mirror](https://steamdb.info/patchnotes/27235210/)) describe redemption availability, revised bounty awards, Criminal factions and black-market effects. They do not establish precise system attribution for remote redemption, new bounty workload efficiency, or quantitative BGS slider effects. Carrier redemption existed before this update. Initial community discussion is not controlled BGS evidence.

Retain existing policy while gathering post-update journal samples and controlled tick observations. Compare issuing faction, earning jurisdiction, redemption system/station type, competing traffic, tick and influence/security state movement; distinguish observed voucher accounting from actual BGS outcomes. Do not infer new voucher or station service tokens from names. User opted to defer adding bounty order wording about earning locations. No new collection, automated orders, reward eligibility, payout rates, refresh cadence, influence guardrails or Boom/Civil Liberty/Platinum strategy changes are authorized by this audit.

## Verification

Synthetic legacy-schema regression cases in `scripts/smoke-scout-trade.mjs` cover Scout and CAPI matching, issuer split, system and cycle checks, carrier exclusion, bonds separation and default bounty reward math. Existing trade provenance and reward suites remain in CI. Live post-update behavior remains unverified. Once required checks pass and this PR is merged, continue Phase 1D in a separate PR.
