# Advanced AX target intelligence

The existing Target Intelligence overlay adapts to recognized Thargoid
ship-type labels. This preserves the existing instrument key, saved
position, scale, opacity, presentation gate, and profile/window budget.
The AX starter layouts already include Target Intelligence; no saved
profile is rewritten. The AX Studio preview shows a synthetic Basilisk.

The renderer uses the existing verified-target contract. Standalone
Scout observations must retain their live ShipTargeted source, lock,
current system name/address, supported capability and 120-second
observation lease; loss of the observation clears the panel. No changes
to Scout, mining, target scanning, or the reporting pipeline. Only the
reported ship-type label (not pilot name, selected subsystem, Bounty
or legal status) is eligible for exact-label classification. Known
English variant labels are canonicalized; generic explicit Thargoid
contacts are displayed without guessing a variant. Other labels and
unrecognized localized/internal IDs retain the normal target view.
No real AX journal fixture has established every ship-type identifier.

For a recognized AX contact, the target identity, observed journal scan
stage (not a claim of Xeno Scanner completion), and selected subsystem
are shown instead of human legal/bounty fields. Known combat Interceptor
variants show total hearts, approximate max speed and standard swarm
size as **variant reference**, not live hull, heart progress or swarm
counts. The Orthrus reference identifies zero total hearts and omits
unavailable speed/swarm values. The reviewed in-repository Mongrels AX
Field Manual (data/elite-knowledge-ax.json, reviewed 2026-09-14,
ax-interceptor-variants and ax-thargon-swarms) is the reference source.
Current health, exertion, shield or caustic phase, heart destruction,
and timers are deliberately not inferred. Reference numbers are derived
again at the frame transport boundary, not accepted from upstream.

Native Windows tests assert the DOM acknowledgement and transition from
ordinary target to Basilisk, Orthrus, unidentified Interceptor, loss
and ordinary target. Compact tests check 300/360/500 px, long selected
subsystem, missing scan stage and transition back to ordinary combat.
Local projection, transport, integrated offline, studio, appearance
and instrument-layout tests and extracted JavaScript syntax checks
are included. In-game AX play has not been validated and requires
an observed AX journal capture to extend identifier/localization coverage.
