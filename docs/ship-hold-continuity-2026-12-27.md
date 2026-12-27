# Mothership / cargo display continuity

Scout keeps a bounded, atomic local display snapshot of the last observed main
ship and physical cargo totals. It is scoped to the commander and journal
directory; direct Rhino login additionally requires the same system and a
compatible Rhino session. It is not a new source of verified ship or cargo data.

A direct Rhino login after a game or Scout restart can display the last observed
mothership identity, capacities, fuel, shields, pips, hold and limpets. The HUD
labels the retained information; observed absolute ship inventory supersedes
the saved baseline. Valid Rhino-to-ship and ship-to-Rhino transfers are applied
as signed totals; a durable session baseline avoids duplication on journal
replay. Incomplete or contradictory observations cannot fabricate quantities.
A verified different ship, ship changes, and death invalidate the prior cache.

The cache needs a qualified main ship loadout and (for a detailed manifest) cargo
observation after installation. The fallback is intended for the local HUD after
a qualified Elite session resumes, not disconnected telemetry. It is not shared
between PCs, does not restore mission reservation or stolen classifications,
and is never used as route, report, mining session, or market authority. The
Command Deck continues displaying qualified active-vehicle telemetry.

Local tests exercise real inventory and bridge projections, direct Rhino and
cockpit restarts, repeated replay, new sessions, transfers in both directions,
absolute and empty observations, scope mismatch, new ships, invalidation and
both HUD renderers. The Windows installer and native rendering checks are
separate release gates. Live Elite validation remains pending.
