# Mongrel Scout and Inara

## Current release

Personal Inara synchronization is deferred. Inara's existing Frontier
account import can already maintain a commander's profile independently of
Scout or EDMC. This optional API path would provide quicker updates to the
limited scope below, if needed later. The local preview remains available.
The application identifier **Mongrel Scout** needs approval from Inara
before any live connection can be released. Scout offers
no key entry or outbound Inara requests in this build. No user setting, website
connection, EDDN toggle or environment variable can activate the sender.

1. In Scout, open Connections → Inara → Open local preview.
2. Select Flight log, Progress or both. Choose Start local preview.
   If Elite is closed, confirm that you want to preview the next Live commander.
3. With Flight log selected, jump or dock normally. Check the new entries in
   the preview window. Only fresh journal appends count. A location or rank
   already in the journal when Scout opened will not appear.
4. For Progress, enable the preview before the game emits a new rank, progress,
   reputation or engineer event. Startup events may already have passed.
5. Stop preview to clear its entries. Closing the window leaves it running
   for that session. A commander change, loss of journal continuity, game
   shutdown or a journal folder change clears the preview.

The native window shows up to 16 projected events in memory. The Command Deck
gets status and counts only. No preview event can later be uploaded. EDDN and
the Mongrels website use their own settings. Inara does not supply station
market data for Trader’s Outpost. The Dashboard's public system and docked
station shortcuts open reference pages only when clicked. They require no
Inara account, API key or synchronization approval.

## Proposed live scope

After approval and a separately verified release, a member can link their
own personal Inara key from a native Scout dialog. The profile lookup uses
getCommanderProfile without a search name. The returned account ID and
commander must match before Scout saves the encrypted key for the Windows
user and links it to the journal commander name and Frontier ID. Keys never
go to the squadron website, EDDN or the Command Deck renderer. A different
PC requires its own link. Disable duplicate Inara publishers for the same
commander before connecting.

| Category | Journal source | Inara events |
|---|---|---|
| Flight log | Location, FSDJump, Docked, docked CarrierJump | setCommanderTravelLocation, addCommanderTravelFSDJump, addCommanderTravelDock, addCommanderTravelCarrierJump |
| Progress | Rank, Progress, Promotion, EngineerProgress, Reputation | setCommanderRankPilot, setCommanderRankEngineer, setCommanderReputationMajorFaction |

Flight log submissions may reveal visited systems, galactic coordinates,
jump distances, stations and carrier names, market IDs and taxi use.
Progress includes pilot and naval ranks, engineer status and major-faction
reputation. No raw journals, surface coordinates, messages, cargo, credits,
materials, ship deletions, loadouts, markets or squadron records are sent.

The candidate sender is limited to Live Open, Solo and Group sessions with
a positively identified commander. It skips replay, unsupported game modes
and events outside the two-minute capture window. It batches at most 32
events per request with a minimum one-minute interval between update batches.
It holds at most 128 unsent events in memory and expires entries after ten
minutes. Changing the commander or folder, losing continuity, exiting, or
disconnecting discards pending work. A request already sent may finish.
Responses are checked per event. A rejected or ambiguous submission pauses
the sender for the current run and is never automatically replayed.

## Validation and release

Run `python scripts/test_standalone_scout_inara.py` from the repository root.
The Windows suite also checks native dialog creation and Windows DPAPI
storage. All transport tests are offline. An application approval, a controlled
test with the developer's consenting Inara account and review of server receipts
are still needed for live qualification.

- [Inara developer guide](https://inara.cz/elite/inara-api-devguide/)
- [Inara API events and response codes](https://inara.cz/elite/inara-api-docs/)
- [Official Mongrel Tools downloads](https://mongrels-squadron.pages.dev/mongrel-tools/)
