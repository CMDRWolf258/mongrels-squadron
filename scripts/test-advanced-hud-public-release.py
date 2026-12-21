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
                        SOURCE_PREFIX+"mongrel-hud-third-party-source-native-v1",
                        SOURCE_PREFIX+"mongrel-hud-third-party-notices-qt-6.8.3"]}
assert check_review(review,sha)==review
for key in ("sourceCorrespondenceVerified","noticesVerified","replacementInstructionsVerified",
            "publisherReviewPassed","distributionApproved"):
    reject(lambda:check_review({**review,key:False},sha))
reject(lambda:check_review(review,"b"*64))
reject(lambda:check_review({**review,"sourceOffers":review["sourceOffers"][:2]},sha))
reject(lambda:check_review({**review,"sourceOffers":review["sourceOffers"][:3]+["https://example.com/notices"]},sha))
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
import json,zipfile,random,shutil
from hashlib import sha256
from advanced_install import _pack_archive,install_archive,launch_arguments,updater_arguments,HUD,UPDATER,PROOF_FLAGS
from sidecar_install import EXE,MANIFEST,CHANNEL
from studio_layout import defaults,save
with TemporaryDirectory() as d:
    root=Path(d);files=root/"files";files.mkdir()
    hud=files/HUD;hud.write_bytes(b"inert HUD")
    updater=files/UPDATER;updater.write_bytes(b"inert updater")
    runtime=files/"_internal";runtime.mkdir();(runtime/"library.dll").write_bytes(b"inert dependency")
    (runtime/"shared.dll").write_bytes(random.Random(12).randbytes(512*1024))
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
    # Exercise the exact publisher-side helper with a previous official offer,
    # but no network, GitHub mutation, real executables or approval file.
    import advanced_hud_public_release as public
    from advanced_delta import stage_delta
    from types import SimpleNamespace
    from sidecar_install import sha as file_sha,pointer
    next_rev="f"*40
    with zipfile.ZipFile(renderer,"w") as z:
        z.writestr(EXE,data+b" new")
        z.writestr(MANIFEST,json.dumps({"schema":1,"channel":CHANNEL,"commit":next_rev,
            "files":{EXE:{"size":len(data+b" new"),"sha256":sha256(data+b" new").hexdigest()}}}))
    hud.write_bytes(b"updated inert HUD")
    output=root/"output";output.mkdir()
    new_offer=_pack_archive(output/public.PACKAGE,**{**inputs,"commit":next_rev,"sequence":11})
    tag=public.TAG_PREFIX+rev[:12]
    previous={"draft":False,"prerelease":True,"tag_name":tag,
        "body":f"Advanced HUD build sequence: 10\nAdvanced HUD commit: {rev}\nAdvanced HUD distribution: approved",
        "assets":[{"name":public.PACKAGE,"size":offer["size"],"digest":"sha256:"+offer["sha256"],
            "browser_download_url":f"https://github.com/{public.REPO}/releases/download/{tag}/{public.PACKAGE}"}]}
    def fake_gh(*args):
        if args[0]=="api":return SimpleNamespace(stdout=json.dumps([[previous]]))
        assert args[:3]==("release","download",tag)
        shutil.copyfile(archive,Path(args[-1])/public.PACKAGE)
        return SimpleNamespace(stdout="")
    with patch.object(public,"gh",side_effect=fake_gh):
        patch_name,asset=public.prepare_incremental_asset(output,new_offer)
    patch_file=output/patch_name
    assert file_sha(patch_file)==asset["digest"][7:] and patch_file.stat().st_size==asset["size"]
    assert asset["size"]<new_offer["size"]*.2
    clean_root=root/"clean";install_archive(archive,clean_root,offer)
    actual_offer={**new_offer,"delta":{"name":patch_name,"url":"","size":asset["size"],"sha256":asset["digest"][7:],
        "baseSequence":10,"baseCommit":rev}}
    stage_delta(patch_file,clean_root,actual_offer)
    assert pointer(clean_root)["active"]==rev
    assert install_archive(patch_file,clean_root,actual_offer).name==next_rev
    print("Publisher previous-release selection and verified public-format incremental roundtrip passed")
print("Inert reviewed-format install, updater dispatch and runtime verification passed")

# Source-review scope must ignore only packaging order/timestamps, not the
# contents of a Python library archive or a single distribution RECORD field.
from advanced_hud_public_release import semantic_base_library, semantic_record
with TemporaryDirectory() as d:
    root=Path(d)
    a,b=root/"a.zip",root/"b.zip"
    with zipfile.ZipFile(a,"w") as z:
        z.writestr(zipfile.ZipInfo("a.pyc",(2000,1,1,0,0,0)),b"code A")
        z.writestr(zipfile.ZipInfo("b.pyc",(2000,1,1,0,0,0)),b"code B")
    with zipfile.ZipFile(b,"w") as z:
        z.writestr(zipfile.ZipInfo("b.pyc",(2026,1,1,0,0,0)),b"code B")
        z.writestr(zipfile.ZipInfo("a.pyc",(2026,1,1,0,0,0)),b"code A")
    assert semantic_base_library(a)==semantic_base_library(b)
    with zipfile.ZipFile(b,"w") as z:
        z.writestr("a.pyc",b"changed")
        z.writestr("b.pyc",b"code B")
    assert semantic_base_library(a)!=semantic_base_library(b)
    with zipfile.ZipFile(b,"w") as z:z.writestr("../bad",b"code")
    reject(lambda:semantic_base_library(b))
    a,b=root/"RECORD-a",root/"RECORD-b"
    a.write_bytes(b"a,sha256=aaa,5\r\nb,sha256=bbb,6\r\n")
    b.write_bytes(b"b,sha256=bbb,6\na,sha256=aaa,5\n")
    assert semantic_record(a)==semantic_record(b)
    b.write_bytes(b"a,sha256=bbb,5\nb,sha256=bbb,6\n")
    assert semantic_record(a)!=semantic_record(b)
    b.write_bytes(b"a,sha256=aaa,5\na,sha256=bbb,6\n")
    reject(lambda:semantic_record(b))
print("Generated ZIP/RECORD metadata order normalization and content-change rejection passed")

# Pinned source-notice files must be delivered intact; verify fixture
# success and rejection of a changed archive.
import advanced_hud_public_release as public
with TemporaryDirectory() as d:
    folder=Path(d); name="fixture-notice.zip"; content=b"inert fixture notice"
    (folder/name).write_bytes(content)
    with patch.object(public,"QT_NOTICE_ASSETS",{name:(len(content),sha256(content).hexdigest())}):
        public.verify_qt_notices(folder)
        (folder/name).write_bytes(b"x"*len(content))
        reject(lambda:public.verify_qt_notices(folder))
print("Retained third-party notice digest checks passed")

# A later repeat-build proved the remaining four differing RECORD hashes
# belong to generated metadata; preserve raw evidence, but do not require
# equality of hash/size values for files not shipped in the frozen runtime.
with TemporaryDirectory() as d:
    root=Path(d); (root/"library.dll").write_bytes(b"library")
    path=root/"RECORD"
    path.write_text("library.dll,sha256=aa,7\n../../../Scripts/omitted.exe,sha256=bb,3\n")
    before=semantic_record(path,root)
    path.write_text("../../../Scripts/omitted.exe,sha256=cc,4\nlibrary.dll,sha256=aa,7\n")
    assert semantic_record(path,root)==before
    path.write_text("library.dll,sha256=dd,7\n../../../Scripts/omitted.exe,sha256=cc,4\n")
    assert semantic_record(path,root)!=before
    path.write_text("library.dll,sha256=aa,7\n../../../Scripts/other.exe,sha256=bb,3\n")
    assert semantic_record(path,root)!=before
print("Shipped RECORD fields and absent file path identity are qualified independently of stale generated hashes")

# Exact review-only main commit, not an unreviewed source push.
from advanced_hud_public_release import approval_push_scope,REPO
parent="a"*40
revision="b"*40
record="docs/advanced-hud-release-review-fixture.md"
approval={**review,"reviewedRevision":parent,"reviewRecord":record}
paths=["docs/advanced-hud-release-approval.json",record]
event={"repository":{"full_name":REPO},"ref":"refs/heads/main","before":parent,
       "after":revision,"created":False,"deleted":False,"forced":False}
approval_push_scope(event,revision,parent,approval,paths)
for changed in (paths[:1],paths+["experiments/overlay-renderer/hud_candidate.py"],paths+["standalone/scout/hud_desktop.py"]):
    reject(lambda:approval_push_scope(event,revision,parent,approval,changed))
for wrong in ({"forced":True},{"created":True},{"deleted":True},{"before":"c"*40},{"after":"c"*40},
              {"ref":"refs/heads/other"},{"repository":{"full_name":"other/repo"}}):
    reject(lambda:approval_push_scope({**event,**wrong},revision,parent,approval,paths))
reject(lambda:approval_push_scope(event,revision,parent,{**approval,"reviewedRevision":"c"*40},paths))
reject(lambda:approval_push_scope(event,revision,parent,{**approval,"reviewRecord":"docs/../private.md"},paths))
print("Automatic approval-only publication rejects unrelated code, stale review revision and forced/non-main pushes")
