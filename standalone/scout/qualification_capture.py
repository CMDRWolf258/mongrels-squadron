"""Source-tree PC qualification client: new append capture only, no network."""
import argparse
import json
import time
from pathlib import Path
from journal_reader import JournalReader,default_directory
from lifecycle import settings_root
from report_cutover import CutoverCapture
from shadow_surveyor import ShadowSurveyor

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--journal-dir",type=Path,default=default_directory())
    args=parser.parse_args()
    surveyor=ShadowSurveyor()
    capture=CutoverCapture(settings_root())
    try:
        reader=JournalReader(args.journal_dir,shadow_surveyor=surveyor)
        for _ in range(64):
            snap=reader.poll()
            if not snap["unread"]:
                break
        print("Qualification only; no reporting authority or website uploads.")
        print("Observed commander:",(snap.get("observation") or {}).get("commander","unknown"))
        if input("Start capturing ONLY new appended reports? Type CAPTURE: ")!="CAPTURE":
            return 0
        # Re-read after confirmation: activity during the prompt stays historical.
        snap=reader.poll()
        capture.arm(reader,snap)
        previous=None
        while capture.active:
            reader.poll()
            current=capture.summary()
            if current!=previous:
                print(json.dumps(current),flush=True)
                previous=current
            time.sleep(1)
        print(json.dumps(capture.summary()))
        return 0
    except KeyboardInterrupt:
        return 0
    except (ValueError,OSError):
        print("Qualification unavailable; no reporting activated.")
        return 1
    finally:
        capture.close()
        surveyor.close()

if __name__=="__main__":
    raise SystemExit(main())
