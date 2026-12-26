# Scout/HUD/website integration — read-only handoffs

- When the existing feed and mission-requirement workers are due in the
  same bridge publish, they share a single credential load and website
  identity request. Each actual read endpoint still authenticates its
  request. No cross-cycle identity cache, extended validity, changed
  polling interval, endpoint, credential persistence or write authority.
  Active missions remain required to query the private mission endpoint.
- Both read-worker scopes incorporate a bounded fingerprint of the
  protected credential file, never plaintext or an exported fingerprint.
  The next bridge publication clears old snapshots and rejects stale
  in-flight completions after credential replacement/removal. The journal
  mission restore handoff also checks the current credential revision
  before supplying a new restore. Already reconciled journal mission
  records remain governed by Frontier membership, not a website cache.
  Remote token revocation is still discovered by the existing paced
  requests; this is not an instant remote revocation detector.
- Scout's native and Command Deck dashboards receive the same detached
  navigation evidence: source observation timestamp and allowlisted
  active route, without exposing the rest of the site feed. Freshness,
  route ID, active waypoint and next-system matching remain mandatory.
- Scout labels a pending initial read Refreshing rather than Unavailable;
  distinguishes Not configured, Review and unavailable network; a failed
  read never replaces the last verified-read timestamp with a failure
  timestamp. No success label is inferred from a pending or failed read.
- Synthetic concurrent read fixture: 4 requests (two identity requests
  plus two independent data endpoints) become 3 when both workers are
  scheduled together. This is not a 25% reduction in all traffic;
  independent refresh cycles still reauthenticate and preserve backoff.
  Tests cover mismatched commander, revocation, independent endpoint
  failure, new identity on a later cycle, protected-file change/removal,
  old in-flight completions, route evidence, and stale/mismatched routing.
  Native gameplay and actual remote website response latency not tested.

No change to Raven writer restoration, Surveyor session authorization,
automatic route activation, ship-sharing consent, reporting ownership,
or existing write authentication and TLS policies.
