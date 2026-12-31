"""Offline synthetic fixtures. No real security approval or executable is produced."""
from copy import deepcopy
from datetime import datetime,timezone
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import zipfile

import advanced_hud_security_gate as gate
import advanced_hud_public_release as release

def rejects(fn):
    try:
        fn()
    except (ValueError, RuntimeError, OSError, zipfile.BadZipFile):
        return
    raise AssertionError("incomplete or changed security evidence was accepted")

def make_stage(folder):
    (folder/gate.SETUP).write_bytes(b"inert setup marker")
    (folder/gate.RECEIPT).write_bytes(b"inert receipt marker")
    (folder/gate.NOTICES).write_bytes(b"inert source notices marker")
    renderer = io.BytesIO()
    with zipfile.ZipFile(renderer,"w") as z:
        z.writestr(gate.OVERLAY,b"inert overlay marker")
        z.writestr("overlay-build.json",b"inert manifest")
    with zipfile.ZipFile(folder/gate.PACKAGE,"w") as z:
        z.writestr(gate.SETUP,b"inert setup marker")
        z.writestr(gate.HUD,b"inert HUD marker")
        z.writestr(gate.RENDERER,renderer.getvalue())
        z.writestr("advanced-build.json",b"inert manifest")

now=datetime(2026,12,31,20,0,tzinfo=timezone.utc)
commit="a"*40
sequence=331
scan={"result":"completed-no-detections","explicitTargetCompleted":True,"detectionCount":0,
      "skippedCount":0,"errorCount":0,"logSHA256":"b"*64}
checks={k:True for k in gate.CHECKS}
subject="CN=Synthetic fixture, O=Offline Test"
SIGNED="signed-and-reviewed"
UNSIGNED="unsigned-and-reviewed"
with TemporaryDirectory() as p:
    folder=Path(p)
    make_stage(folder)
    seal=gate.measure_stage(folder)
    assert seal["payloadFileCount"]==6
    assert seal["executables"]["setup"]==seal["executables"]["installedUpdater"]
    env={"kind":"disposable-windows-vm","engine":"Microsoft Defender Antivirus",
         "signatureVersion":"1.2.3.4","signatureUpdatedUTC":"2026-12-31T11:00:00Z",
         "scanStartedUTC":"2026-12-31T12:00:00Z","scanCompletedUTC":"2026-12-31T12:30:00Z",
         "startChecks":deepcopy(checks),"endChecks":deepcopy(checks)}
    record={"schema":2,"windowsTrust":SIGNED,"commit":commit,"sequence":sequence,"assets":deepcopy(seal["assets"]),
            "environment":env,"assetScans":{n:deepcopy(scan) for n in gate.ASSET_NAMES},
            "payload":{"fileCount":seal["payloadFileCount"],"inventorySHA256":seal["payloadInventorySHA256"],"scan":deepcopy(scan)},
            "publishers":{k:{"asset":v,"status":"Valid","subject":subject,"certificateThumbprint":"A"*40}
                          for k,v in seal["executables"].items()},
            "protectedDownload":{"asset":gate.SETUP,"digest":seal["assets"][gate.SETUP]["digest"],
                                 "result":"completed","markOfTheWeb":True,"realTimeProtection":True,
                                 "noDetection":True,"logSHA256":"c"*64}}
    reviewed={"schema":2,"windowsTrust":SIGNED,"commit":commit,"sequence":sequence,"assets":deepcopy(seal["assets"]),
              "approved":True,"reviewer":"synthetic offline review fixture",
              "reviewedUTC":"2026-12-31T13:00:00Z","incidentDispositionReviewed":True,
              "publisherSubject":subject,"evidenceSHA256":gate.digest(gate.canonical(record))}
    signed_record=deepcopy(record)
    signed_review=deepcopy(reviewed)
    for mode in (SIGNED,UNSIGNED):
        record=deepcopy(signed_record)
        reviewed=deepcopy(signed_review)
        record["windowsTrust"]=reviewed["windowsTrust"]=mode
        if mode==UNSIGNED:
            reviewed["publisherSubject"]=None
            for signer in record["publishers"].values():
                signer.update(status="NotSigned",subject=None,certificateThumbprint=None)
        reviewed["evidenceSHA256"]=gate.digest(gate.canonical(record))
        assert gate.verify_qualification(seal,commit,sequence,reviewed,gate.canonical(record),windows_trust=mode,now=now)==reviewed["evidenceSHA256"]
        rejects(lambda:gate.verify_qualification(seal,gate.HELD_COMMIT,sequence,reviewed,gate.canonical(record),windows_trust=mode,now=now))
        rejects(lambda:gate.verify_qualification(seal,commit,330,reviewed,gate.canonical(record),windows_trust=mode,now=now))
        for key in ("approved","incidentDispositionReviewed"):
            rejects(lambda:gate.verify_qualification(seal,commit,sequence,{**reviewed,key:False},gate.canonical(record),windows_trust=mode,now=now))
        rejects(lambda:gate.verify_qualification(seal,commit,sequence,{**reviewed,"evidenceSHA256":"f"*64},gate.canonical(record),windows_trust=mode,now=now))
        for phase in ("startChecks","endChecks"):
            for key in checks:
                bad=deepcopy(record);bad["environment"][phase][key]=False
                rejects(lambda:gate.verify_qualification(seal,commit,sequence,{**reviewed,"evidenceSHA256":gate.digest(gate.canonical(bad))},gate.canonical(bad),windows_trust=mode,now=now))
        def evidence_rejected(mut):
            bad=deepcopy(record);mut(bad)
            raw=gate.canonical(bad)
            rejects(lambda:gate.verify_qualification(seal,commit,sequence,{**reviewed,"evidenceSHA256":gate.digest(raw)},raw,windows_trust=mode,now=now))
        for key,value in (("result","skipped"),("explicitTargetCompleted",False),("detectionCount",1),("skippedCount",1),("errorCount",1),("logSHA256","")):
            evidence_rejected(lambda b:b["assetScans"][gate.SETUP].__setitem__(key,value))
        evidence_rejected(lambda b:b["assetScans"].pop(gate.NOTICES))
        evidence_rejected(lambda b:b["payload"].__setitem__("fileCount",0))
        evidence_rejected(lambda b:b["payload"].__setitem__("inventorySHA256","e"*64))
        evidence_rejected(lambda b:b["payload"]["scan"].__setitem__("skippedCount",1))
        evidence_rejected(lambda b:b["protectedDownload"].__setitem__("markOfTheWeb",False))
        evidence_rejected(lambda b:b["protectedDownload"].__setitem__("noDetection",False))
        evidence_rejected(lambda b:b["protectedDownload"].__setitem__("digest","sha256:"+"f"*64))
        for label in seal["executables"]:
            for status in ("UnknownError","NotTrusted","HashMismatch","NotSupportedFileFormat","",None):
                evidence_rejected(lambda b:b["publishers"][label].__setitem__("status",status))
            evidence_rejected(lambda b:b["publishers"][label].__setitem__("status","NotSigned" if mode==SIGNED else "Valid"))
            evidence_rejected(lambda b:b["publishers"][label].__setitem__("subject","CN=Other"))
            evidence_rejected(lambda b:b["publishers"][label].__setitem__("certificateThumbprint",None if mode==SIGNED else "A"*40))
            evidence_rejected(lambda b:b["publishers"].pop(label))
        other=UNSIGNED if mode==SIGNED else SIGNED
        evidence_rejected(lambda b:b.__setitem__("windowsTrust",other))
        rejects(lambda:gate.verify_qualification(seal,commit,sequence,{**reviewed,"windowsTrust":other},gate.canonical(record),windows_trust=mode,now=now))
        rejects(lambda:gate.verify_qualification(seal,commit,sequence,reviewed,gate.canonical(record),windows_trust=other,now=now))
        rejects(lambda:gate.verify_qualification(seal,commit,sequence,reviewed,gate.canonical(record),windows_trust="unspecified",now=now))
        rejects(lambda:gate.verify_qualification(seal,commit,sequence,{**reviewed,"schema":1},gate.canonical(record),windows_trust=mode,now=now))
        rejects(lambda:gate.verify_qualification(seal,commit,sequence,{**reviewed,"publisherSubject":None if mode==SIGNED else subject},gate.canonical(record),windows_trust=mode,now=now))
        evidence_rejected(lambda b:b["publishers"]["installedUpdater"].__setitem__("asset",{"size":1,"digest":"sha256:"+"0"*64}))
        evidence_rejected(lambda b:b["environment"].__setitem__("signatureUpdatedUTC","2026-12-27T00:00:00Z"))
        rejects(lambda:gate.verify_qualification(seal,commit,sequence,reviewed,gate.canonical(record),windows_trust=mode,now=datetime(2027,1,10,tzinfo=timezone.utc)))
    # No real review exists at the default paths; the fixture stages nothing public.
    with patch.object(gate,"APPROVAL",folder/"missing-approval.json"),patch.object(gate,"EVIDENCE",folder/"missing-evidence.json"):
        rejects(lambda:gate.require_final_asset_security(folder,seal["assets"],commit,sequence,windows_trust=UNSIGNED))
    (folder/"MongrelHUDAdvanced-Delta-inert.zip").write_bytes(b"inert late unreviewed delta")
    rejects(lambda:gate.measure_stage(folder))
    (folder/"MongrelHUDAdvanced-Delta-inert.zip").unlink()
    (folder/gate.NOTICES).write_bytes(b"changed after scan")
    changed=gate.measure_stage(folder)
    rejects(lambda:gate.verify_qualification(changed,commit,sequence,reviewed,gate.canonical(record),windows_trust=UNSIGNED,now=now))
    # Test actual publisher call path: even if the old authorization function
    # were satisfied, missing exact-byte lab approval still blocks both modes
    # before a GitHub release call or late delta creation.
    import os,json
    from hashlib import sha256
    setup,package,notices=(folder/release.SETUP,folder/release.PACKAGE,folder/release.NOTICES)
    unsigned={"windowsTrust":"unsigned-and-reviewed"}
    signed={"windowsTrust":"signed-and-reviewed"}
    def old_receipt(rev):
        fields={name:gate.file_measure(folder/name) for name in (release.SETUP,release.PACKAGE,release.NOTICES)}
        r={"schema":1,"commit":commit,"sequence":sequence,"scopeSHA256":"a"*64,
           "reviewSHA256":release.digest(rev),
           "offer":{"commit":commit,"sequence":sequence,"size":package.stat().st_size,"sha256":gate.file_measure(package)["digest"][7:]},
           "assets":fields}
        (folder/release.RECEIPT).write_text(json.dumps(r))
    for old_review in (unsigned,signed):
        old_receipt(old_review)
        with patch.dict(os.environ,{"GITHUB_RUN_NUMBER":str(sequence)}), \
             patch.object(release,"authorized_review",return_value=(commit,old_review)), \
             patch.object(gate,"APPROVAL",folder/"absent-review.json"), \
             patch.object(release,"gh",side_effect=AssertionError("must not access release API")), \
             patch.object(release,"prepare_incremental_asset",side_effect=AssertionError("must not create late delta")):
            try:
                release.publish(folder)
            except ValueError as exc:
                assert "missing or unsafe reviewed evidence record" in str(exc), str(exc)
            else:
                raise AssertionError("publication proceeded without independent qualification")
        with patch.dict(os.environ,{"GITHUB_RUN_NUMBER":str(sequence)}), \
             patch.object(release,"authorized_review",return_value=(commit,old_review)), \
             patch.object(gate,"require_final_asset_security",side_effect=ValueError("fixture stops at exact-byte gate")) as guarded, \
             patch.object(release,"gh",side_effect=AssertionError("must not access release API")):
            rejects(lambda:release.publish(folder))
            guarded.assert_called_once_with(folder,gate.measure_stage(folder)["assets"],commit,sequence,
                                            windows_trust=old_review["windowsTrust"])
    # The preflight accepts genuine observed NotSigned only; inspection errors
    # and inconsistent certificate data are never treated as unsigned.
    files=[Path("fixture-setup.exe"),Path("fixture-hud.exe")]
    unsigned_trust={p.name:{"status":"NotSigned","signer":None,"thumbprint":None} for p in files}
    with patch.object(release,"windows_trust_evidence",return_value=unsigned_trust):
        assert release.verify_windows_trust(unsigned,*files)==unsigned_trust
        rejects(lambda:release.verify_windows_trust(signed,*files))
        rejects(lambda:release.verify_windows_trust({"windowsTrust":"unknown"},*files))
    for mutation in ({"status":"UnknownError"},{"status":"HashMismatch"},{"status":"Valid"},
                     {"signer":"CN=Other"},{"thumbprint":"A"*40}):
        bad=deepcopy(unsigned_trust)
        bad[files[0].name].update(mutation)
        with patch.object(release,"windows_trust_evidence",return_value=bad):
            rejects(lambda:release.verify_windows_trust(unsigned,*files))
    with patch.object(release,"windows_trust_evidence",return_value={}):
        rejects(lambda:release.verify_windows_trust(unsigned,*files))
print("Signed and explicitly unsigned exact-byte gate fixtures passed: stale/skipped/error paths, signer and ordinary download proof, changed bytes, expanded payload, absent approval, late delta and publication interlocks.")
