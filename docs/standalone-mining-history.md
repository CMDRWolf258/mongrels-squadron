# Scout Mining Intelligence — persistent local sessions

Open **Mining** in Scout's existing Command Deck. The four live productivity
cards remain; the additional live details show ship versus surface refined
output and the existing conditional ship-fill forecast. The history below
shows eight checkpoints per page with a method filter, relative session-rate
bars, and a selected session's commodity breakdown and estimate evidence.
Older and newer navigation reads only the requested bounded page. The local
SQLite archive retains all successfully committed sessions; no automatic
pruning or website upload occurs.

## What is recorded

- Only the existing live, qualified journal append path starts/advances a
  session. Initial replay seeds context but cannot create new mining history.
  Each session is a replacement checkpoint identified by its first live
  source occurrence; equal-timestamp journal occurrences at different
  offsets remain independent. Checkpoints commit on the journal worker
  after accepted observations, including multiple sessions in one poll.
- Ship/surface refinery amounts remain distinct from surface pickups,
  transfers, bought cargo, raw materials and rewards. A specific Rhino
  refinery label requires a controlled Rhino launch event and matching
  surface refinery evidence; unknown SRVs are not relabeled. Mixed refinery
  sessions remain mixed, not assigned to one method.
- The observed system is recorded. Selecting a deposit is not proof that
  output came from it: no body/deposit ranking or shared mining archive
  write is inferred from a selection.
- Completed elapsed span runs from first accepted output/pickup through the
  observed terminating event. An open checkpoint uses its last observed
  output/pickup, not the present wall clock. Session rate is unavailable
  for spans shorter than 60 seconds. Observed production intervals sum
  same-method refinery events at most 120 seconds apart, excluding
  intervals crossing observed transfers, vehicle changes or market activity.
  This is a conservative event-spacing metric, not exact active mining time.
- Gross refinery-output estimates require the existing qualified market
  quote and sufficient demand for the whole output at its recorded
  endpoint, within six hours. Quotes can be absent; historical estimates
  are not repriced from a new market and are not confirmed sales/profit.
  Live time-to-fill is only the existing conditional ship-hold forecast;
  it is not calculated from Rhino quantities.
- A clean observed ending is saved as completed. An interrupted or
  abandoned active checkpoint is labeled interrupted; an app restart
  does not invent an ending or silently resume earlier output. New live
  production starts another session. Sessions before this upgrade are not
  backfilled from the historic journal.

## Location and commodity comparisons

The Mining page also compares the latest 100 recorded session checkpoints
(or all available if fewer). Only ended sessions with genuine refinery
output participate. The history itself is still retained independently and
paginated; no older history is deleted. The comparison sample is independent
of the current history page.

- Compare all refinery sessions, ship-only, surface-only (including Rhino),
  confirmed Rhino-only, or mixed ship/surface sessions. Confirmed Rhino-only
  excludes other/unknown SRV production and mixed ship/surface runs.
- The top four observed systems and commodities are ranked by actual recorded
  refined tonnage. Switching the system ordering to repeated rate shows up
  to four systems with at least two completed sessions lasting 60 seconds or
  longer. Each system row identifies the number of contributing rate samples.
- A rate uses total eligible refined tonnage divided by total eligible elapsed
  session time, not a mean of individual rates. Shorter sessions still count
  toward output but do not contribute to either side of the rate calculation.
  Commodity rows intentionally do not assign all session time to each mineral.
- Active, interrupted, collection-only, purchased and transferred cargo do not
  participate in comparisons. Rates are observed session productivity, not
  a guaranteed yield, deposit-specific ranking, or forecast of future earnings.
- Existing Build 230 checkpoint records immediately qualify without schema
  changes. The latest 100 sample is read on the journal worker, with a separate
  30-second cache invalidated by new/finalized checkpoints. The results are
  scoped to the same commander and journal folder, and are never shared or
  written into squadron reporting or the HUD bridge.

## Storage and boundaries

Archive file: `mining-history-v1.sqlite3` under Scout's existing local
preferences root. A normalized commander and hash of the exact journal
folder scope the archive. An incomplete, stale, future or mismatched
journal observation does not expose its history in the Deck. No raw
journal contents, file paths, commander IDs or archive metadata enter
the display contract. The bridge/reporting publication explicitly omits
the local history; neither the website reward ledger nor the mining
deposit database changes.

SQLite I/O is on the journal worker, with bounded lock waiting, dirty
checkpoint replacement and a short read cache. Storage errors show a
warning without blocking gameplay or affecting HUD productivity. Pending
checkpoints retry on later polls; persistent storage errors or an
ungraceful process exit can prevent uncommitted checkpoints from surviving.
The failure retry queue is bounded to 256 distinct sessions. No arbitrary
write from the WebView is permitted; only fixed older/newer/latest actions.

Qualification: synthetic live append, Rhino and ship refinery, equal-time
occurrences, transfer exclusion, multiple sessions in a poll, interrupted
restart, quote scope, storage failure/retry, paging, stale scope and
bounded display tests; native WebView2 Mining page and packaged renderer.
Actual game/laptop observation remains required for owner-specific use.

## Cockpit layout

The live session, refined output, rate and gross output estimate remain
visible above two local views: **Session history** and **Location &
commodity comparison**. The active vehicle refinery breakdown, recovered
journal caveat and qualified fill estimate use the existing live projection.
The bounded history list keeps the selected session detail alongside the
list on wider windows and immediately below it on smaller windows.
Changing the local view preserves the selected session and comparison
filters without a native request; the original fixed pagination actions
continue to require an observed history page. Owner changes reset the
local view and selection; unavailable history and live observations clear
their corresponding display rows. No archive, deposit-sharing, or reporting
logic changes.
