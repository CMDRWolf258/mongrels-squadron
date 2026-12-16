"""Build-time channel policy. Source and ordinary development builds are read-only.

Only the separate release-candidate packaging workflow stamps this module.
Neither environment variables, saved settings nor CLI flags can enable writes.
Even a candidate requires the existing explicit local handoff and fresh journal.
"""
REPORTING_CAPABLE=False
CHANNEL="standalone-scout-development"
VERSION="0.1.0-dev.1"

# Independent presentation capability. Candidate builds must explicitly stamp
# this flag after qualifying the packaged renderer; it never enables writes.
COMMAND_DECK_CAPABLE=False

def command_deck_available():
    return not REPORTING_CAPABLE or COMMAND_DECK_CAPABLE is True
