# On-foot Mission Intelligence — 2026-12-27

The On-foot profile reuses the existing Mission Control overlay placement for
personal Odyssey mission intelligence. The other profiles retain their
existing Mission Control behavior. The On-foot HUD Controller adds a matching
card with the exact overlay options shortcut; neither adds an extra slot or
changes saved layouts. Both use the same private Scout snapshot, with no new
provider request or automatic website writes.

- Observe active missions from the personal journal ledger. Identify on-foot
  missions with an explicit settlement destination or an explicit OnFoot /
  Odyssey machine mission token, not localized title guesses.
- Show reported destinations, target/type, required target count, explicit
  depot deliveries, deadline and last confirmed on-foot outcome. Prioritize
  missions whose destination system matches the current system. That match
  does not imply arrival at the settlement.
- Show at most six identified mission rows, reporting any omission and the
  separate other/unclassified count. A partial board is explicitly marked.
  Unclassified missions are not claimed to be absent or non-Odyssey.
- Count only current carried inventory with the exact journal MissionID and
  a qualified suit/backpack observation. Keep raw IDs and locker content out
  of the HUD projection. Carried items are not completed objectives. Required
  target counts are not inferred kill counts. A passed deadline is not a
  confirmed failure.
- Mission destinations and deadlines remain useful while in the ship; current
  carried-stock evidence clears on leaving on-foot context. New journal
  session, missing capability, mismatched scope, or disconnect fails closed.

Local regression coverage includes mission ledger identity, redirect, outcome,
partial board, exact large mission ID and current-session replay, bridge
projection, renderer transport, profile isolation, controller state and DOM
escaping. Windows qualification includes native window receipt, compact
preview, paired controller and responsive phone/tablet fixtures. Actual
gameplay acceptance remains outstanding; fixture coverage is not live gameplay.
