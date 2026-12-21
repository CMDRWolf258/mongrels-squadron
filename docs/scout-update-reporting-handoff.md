# Scout: verified update while Elite is closed

A normal Elite shutdown can leave a live website reporting owner with
`active=false` and `reason=session_ended`. This is not itself a reporting
failure. A reporting owner with uncertain receipts must also be able to
install a verified fix without deleting or reconciling the outbox.

The update requests a dedicated stop on the existing journal executor.
New route/mining/telemetry authority stops immediately; an existing poll or
send settles normally. The worker inspects its final state and closes the
original outbox before returning any qualified resume digest. Only a healthy,
settled, same-commander/folder writer with the same saved credential can
be remembered. A clean ended session is eligible, but an uncertain delivery,
incomplete journal, mismatched identity, or missing saved key is not.
No report is marked received, abandoned, deleted or replayed by the update.
The existing outbox checks will still require review of uncertain receipts.

Raven's separate process-local queue still drains before its writer closes.
Its existing scoped review marker is retained for blocked delivery.
A protected restart receipt for the exact installed target build is saved
only after the website writer has stopped. The existing normal-restart
lifetime (30 days) allows a clean update while Elite is closed to wait until
a later gameplay session; restoration still requires fresh qualified journal
evidence, matching scope, matching saved credentials and outbox qualification.
Old-build permission cannot overwrite the new receipt during handoff.
Failure to close reporting or save the protected receipt leaves the verified
package staged and does not launch Setup.
