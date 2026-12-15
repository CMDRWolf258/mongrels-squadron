# Mongrel Scout standalone 0.1.0-rc.1

This unsigned Windows release candidate is reporting-capable, not yet a general production release. Installing it does not activate reporting. Read LAPTOP-TEST.md before switching from EDMC. The existing development updater does not offer this channel; obtain the candidate archive and SHA-256 file from the trusted repository's commit-specific candidate prerelease. No Python installation required.

Extract the full ZIP and run MongrelScoutSetup.exe after exiting any previous standalone Scout. The installer qualifies the executable before replacement and preserves the previous executable. Existing standalone preferences and ledgers are retained. Do not start another reporting owner until outstanding reports are reconciled and all writers are stopped and drained.

Known limits: live production parity has not been established, some specialized intelligence and controls remain partial, missing journal periods are not automatically backfilled, and both website and Raven reporting need explicit activation. Candidate updates are manual until a separate channel updater is qualified. The original EDMC exploration ledger remains unchanged; its copy is not automatically synchronized back to EDMC.
