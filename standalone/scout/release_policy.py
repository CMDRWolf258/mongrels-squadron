"""Build-time channel policy. Source and ordinary development builds are read-only.

Only the separate release-candidate packaging workflow stamps this module.
Neither environment variables, saved settings nor CLI flags can enable writes.
Even a candidate requires the existing explicit local handoff and fresh journal.
"""
REPORTING_CAPABLE=False
CHANNEL="standalone-scout-development"
VERSION="0.1.0-dev.1"
