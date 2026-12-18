"""Offline release-gate regression; never author or publish real approval."""
import os
from unittest.mock import patch
from advanced_hud_public_release import check_review,auth_environment,verified_subset,SOURCE_PREFIX

def reject(fn):
    try:fn()
    except (ValueError,RuntimeError,OSError):return
    raise AssertionError("Unapproved release accepted")

sha="a"*64
review={"schema":1,"reviewedRevision":"a"*40,"scopeSHA256":sha,"reviewer":"fixture",
        "reviewRecord":"fixture-only","sourceCorrespondenceVerified":True,"noticesVerified":True,
        "replacementInstructionsVerified":True,"publisherReviewPassed":True,
        "distributionApproved":True,"windowsTrust":"unsigned-and-reviewed",
        "sourceOffers":[SOURCE_PREFIX+"mongrel-hud-third-party-source-qt-6.8.3",
                        SOURCE_PREFIX+"mongrel-hud-third-party-source-python-deps-v1",
                        "https://example.com/fixture-native-source"]}
assert check_review(review,sha)==review
for key in ("sourceCorrespondenceVerified","noticesVerified","replacementInstructionsVerified",
            "publisherReviewPassed","distributionApproved"):
    reject(lambda:check_review({**review,key:False},sha))
reject(lambda:check_review(review,"b"*64))
reject(lambda:check_review({**review,"sourceOffers":review["sourceOffers"][:2]},sha))
reject(lambda:check_review({**review,"windowsTrust":"unknown"},sha))
with patch.dict(os.environ,{"GITHUB_REF":"refs/pull/1/merge","GITHUB_EVENT_NAME":"pull_request"},clear=True):
    reject(auth_environment)
want={"MongrelHUDAdvancedSetup.exe":{"size":5,"digest":"sha256:"+sha}}
asset={"name":"MongrelHUDAdvancedSetup.exe","state":"uploaded",**want["MongrelHUDAdvancedSetup.exe"]}
assert verified_subset([asset],want)==set(want)
reject(lambda:verified_subset([asset,asset],want))
reject(lambda:verified_subset([{**asset,"digest":None}],want))
reject(lambda:verified_subset([{**asset,"name":"MongrelHUD-Windows.zip"}],want))
print("Public distribution review, exact scope, main-only publication and immutable asset checks passed")

# Public format is exercised with inert bytes only; never create a repository
# approval record in tests, and never call the publishing path.
from pathlib import Path
from tempfile import TemporaryDirectory
import json,zipfile
from hashlib import sha256
from advanced_install import _pack_archive,install_archive,launch_arguments,updater_arguments,HUD,UPDATER,PROOF_FLAGS
from sidecar_install import EXE,MANIFEST,CHANNEL
from studio_layout import defaults,save
with TemporaryDirectory() as d:
    root=Path(d);files=root/"files";files.mkdir()
    hud=files/HUD;hud.write_bytes(b"inert HUD")
    updater=files/UPDATER;updater.write_bytes(b"inert updater")
    runtime=files/"_internal";runtime.mkdir();(runtime/"library.dll").write_bytes(b"inert dependency")
    renderer=files/"renderer.zip";data=b"inert renderer";rev="e"*40
    with zipfile.ZipFile(renderer,"w") as z:
        z.writestr(EXE,data);z.writestr(MANIFEST,json.dumps(
          {"schema":1,"channel":CHANNEL,"commit":rev,"files":{EXE:{"size":len(data),"sha256":sha256(data).hexdigest()}}}))
    layout=files/"layout.json";save(layout,defaults())
    proof=files/"proof.json";proof.write_text(json.dumps({**{k:True for k in PROOF_FLAGS},"userManagedRuntime":False}))
    notices=files/"notices";notices.mkdir();(notices/"LICENSE.txt").write_text("inert license")
    inputs={"hud":hud,"renderer":renderer,"updater":updater,"layout":layout,"proof":proof,
            "notices":notices,"commit":rev,"sequence":10,"qualification_only":False}
    archive=root/"public-fixture.zip"
    reject(lambda:_pack_archive(archive,**inputs))
    (notices/"distribution-review.json").write_text(json.dumps(review))
    (notices/"source-offer.txt").write_text("fixture only")
    offer=_pack_archive(archive,**inputs)
    installed=install_archive(archive,root/"installed",offer)
    assert launch_arguments(root/"installed")[0]==str(installed/HUD)
    assert updater_arguments(root/"installed")[0]==str(installed/UPDATER)
    (installed/"_internal"/"library.dll").write_bytes(b"modified")
    reject(lambda:launch_arguments(root/"installed"))
print("Inert reviewed-format install, updater dispatch and runtime verification passed")
