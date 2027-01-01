"""Offline advanced installer fixtures. No build, network or real user files."""
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import json,sys,zipfile,random
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from advanced_install import (pack_qualification,install_archive,launch_arguments,rollback,
    validate_offer,PROOF_FLAGS,HUD,MANIFEST,CHANNEL,UPDATER,updater_arguments,verified_updater)
from sidecar_install import CHANNEL as SIDE_CHANNEL,EXE,MANIFEST as SIDE_MANIFEST,sha,pointer,filesystem_path
from studio_layout import defaults,replace_panel,save,load

def rejected(action):
    try: action()
    except (ValueError,OSError): return
    raise AssertionError("Invalid package accepted")

with TemporaryDirectory() as d:
    root=Path(d);src=root/"source";src.mkdir()
    hud=src/HUD;hud.write_bytes(b"fixture HUD binary")
    runtime=src/"_internal";runtime.mkdir()
    (runtime/"library.dll").write_bytes(b"replaceable runtime fixture")
    (runtime/"python-module.pyc").write_bytes(b"replaceable module fixture")
    shared_bytes=random.Random(21).randbytes(512*1024)
    (runtime/"common.dll").write_bytes(shared_bytes)
    layout=src/"layout.json";save(layout,defaults())
    proof=src/"qualification.json"
    proof.write_text(json.dumps({**{k:True for k in PROOF_FLAGS},"userManagedRuntime":False}))
    notices=src/"notices";notices.mkdir();(notices/"fixture.txt").write_text("fixture notices")
    LONG_MEMBER="_internal/"+("a"*85)+"/"+("b"*95)+".dat"
    def package(commit,sequence):
        renderer=src/(commit[:12]+".zip")
        content=("renderer-"+commit).encode()
        # A deeply nested dependency mimics actual Qt QML paths. Its
        # full installed path exceeds 260 chars on normal Windows profiles.
        assets={EXE:content,LONG_MEMBER:b"long-path dependency fixture","_internal/shared.bin":shared_bytes}
        manifest={"schema":1,"commit":commit,"channel":SIDE_CHANNEL,
                  "files":{name:{"size":len(data),"sha256":sha256(data).hexdigest()} for name,data in assets.items()}}
        with zipfile.ZipFile(renderer,"w") as z:
            for name,data in assets.items():z.writestr(name,data)
            z.writestr(SIDE_MANIFEST,json.dumps(manifest))
        outer=root/(commit[:12]+"-advanced.zip")
        updater=src/(commit[:12]+"-setup.exe");updater.write_bytes(("setup-"+commit).encode())
        offer=pack_qualification(outer,hud=hud,renderer=renderer,layout=layout,proof=proof,
                                 notices=notices,commit=commit,sequence=sequence,updater=updater)
        return outer,offer
    one,first=package("a"*40,10)
    two,second=package("b"*40,11)
    install=root/"advanced"
    # Internal qualification artifacts must never become public releases.
    rejected(lambda:install_archive(one,install,first))
    assert pointer(install)["active"] is None
    rejected(lambda:install_archive(one,install,{**first,"commit":"../escape"},qualification=True))
    rejected(lambda:install_archive(one,install,{**first,"sha256":"0"*64},qualification=True))
    assert pointer(install)["active"] is None
    edited=replace_panel(defaults(),"combat","own",{"visible":True,"x":.32})
    edited["enabled"]=True
    old_layout=root/"owner-previous-layout.json";save(old_layout,edited)
    folder=install_archive(one,install,first,import_layout=old_layout,qualification=True)
    assert folder==install/"versions"/first["commit"]
    assert (folder/"_internal"/"library.dll").read_bytes()==b"replaceable runtime fixture"
    long_file=folder/"sidecar"/"versions"/first["commit"]/LONG_MEMBER
    assert len(str(long_file.absolute()))>260
    assert filesystem_path(long_file).read_bytes()==b"long-path dependency fixture"
    if sys.platform=="win32":assert str(filesystem_path(long_file)).startswith("\\\\?\\")
    assert load(install/"studio-layout.json")==edited
    assert launch_arguments(install,qualification=True)==[str(folder/HUD),"--run",
        "--sidecar-root",str(folder/"sidecar"),"--layout",str(install/"studio-layout.json")]
    assert pointer(install)["active"]==first["commit"]
    assert updater_arguments(install,qualification=True)==[str(folder/UPDATER),"--updates"]
    assert verified_updater(install,qualification=True)==(str(folder/UPDATER),10)
    shared=install/"studio-layout.json"
    newer=replace_panel(edited,"combat","own",{"x":.61})
    save(shared,newer)
    before=shared.read_bytes()
    assert install_archive(two,install,second,qualification=True)==install/"versions"/second["commit"]
    assert shared.read_bytes()==before and pointer(install)["previous"]==first["commit"]
    rejected(lambda:install_archive(one,install,first,qualification=True))
    assert pointer(install)["active"]==second["commit"]
    assert updater_arguments(install,qualification=True)==[str(install/"versions"/second["commit"]/UPDATER),"--updates"]
    assert rollback(install,qualification=True)[0]==str(folder/HUD)
    assert shared.read_bytes()==before
    assert updater_arguments(install,qualification=True)==[str(folder/UPDATER),"--updates"]
    assert install_archive(two,install,second,qualification=True)==install/"versions"/second["commit"]
    assert shared.read_bytes()==before and pointer(install)["active"]==second["commit"]
    assert rollback(install,qualification=True)[0]==str(folder/HUD)
    second_runtime=install/"versions"/second["commit"]/"_internal"/"library.dll"
    second_runtime.write_bytes(b"modified library")
    rejected(lambda:rollback(install,qualification=True))
    assert pointer(install)["active"]==first["commit"]
    second_runtime.write_bytes(b"replaceable runtime fixture")
    rogue=second_runtime.with_name("rogue.dll");rogue.write_bytes(b"unexpected")
    rejected(lambda:rollback(install,qualification=True))
    rogue.unlink()
    # Explicit future release required; no implicit approval merely from bytes.
    rejected(lambda:launch_arguments(install))
    # Corruption must not alter pointer or shared layout.
    path=install/"versions"/second["commit"]/HUD
    path.write_bytes(b"corrupt")
    rejected(lambda:rollback(install,qualification=True))
    assert pointer(install)["active"]==first["commit"] and shared.read_bytes()==before
    # Valid checksum on a malformed archive must not bypass path/inventory gates.
    bad=root/"bad.zip"
    with zipfile.ZipFile(one) as srczip,zipfile.ZipFile(bad,"w") as out:
        for item in srczip.infolist(): out.writestr(item,srczip.read(item))
        out.writestr("../escape",b"bad")
    rejected(lambda:install_archive(bad,root/"bad-install",
        {**first,"sha256":sha(bad),"size":bad.stat().st_size},qualification=True))
    assert not (root/"escape").exists()
    # Simulate the old interrupted first-install ordering: a fully verified
    # version exists, but its shared layout and active pointer were never
    # saved. A retry must recover the exact selected layout, not require
    # manual deletion of the staged directory.
    from shutil import copytree
    orphan=root/"orphaned-first-install"
    orphan_target=orphan/"versions"/first["commit"]
    copytree(filesystem_path(folder),filesystem_path(orphan_target))
    assert pointer(orphan)["active"] is None
    assert not (orphan/"studio-layout.json").exists()
    assert install_archive(one,orphan,first,import_layout=old_layout,qualification=True)==orphan_target
    assert load(orphan/"studio-layout.json")==edited
    assert pointer(orphan)["active"]==first["commit"]
    # An installed user's missing layout is not permission to replace it
    # with defaults. Keep both active version and extension files intact.
    orphan_shared=orphan/"studio-layout.json"
    original=orphan_shared.read_bytes()
    orphan_shared.unlink()
    ext={p.name:p.read_bytes() for p in orphan.glob("studio-layout-*.json")}
    rejected(lambda:install_archive(two,orphan,second,qualification=True))
    assert not orphan_shared.exists() and pointer(orphan)["active"]==first["commit"]
    assert {p.name:p.read_bytes() for p in orphan.glob("studio-layout-*.json")}==ext
    orphan_shared.write_bytes(original)
    assert install_archive(two,orphan,second,qualification=True)==orphan/"versions"/second["commit"]
    assert orphan_shared.read_bytes()==original
    from shutil import rmtree
    rmtree(filesystem_path(orphan))
    print("Interrupted verified first install resumes with imported layout; missing installed layout is never silently reset")
    # An actual changed-file patch spanning both packaged runtimes.
    from advanced_delta import pack_delta,stage_delta
    from unittest.mock import patch
    import advanced_setup as setup
    (runtime/"library.dll").write_bytes(b"new runtime")
    (runtime/"python-module.pyc").unlink()
    (runtime/"new-module.pyc").write_bytes(b"new module")
    three,third=package("c"*40,12)
    delta=root/"delta.zip"
    d=pack_delta(delta,one,first,three,third,qualification=True)
    assert d and d["size"]<third["size"]*.2
    updated={**third,"delta":d}
    rejected(lambda:pack_delta(delta,one,first,three,third,qualification=True))
    assert sha(delta)==d["sha256"]
    old_active=pointer(install)
    assert old_active["active"]==first["commit"]
    stable=folder/"_internal"/"common.dll"
    stable.write_bytes(b"x"*len(shared_bytes))
    rejected(lambda:stage_delta(delta,install,updated,qualification=True))
    assert pointer(install)==old_active and shared.read_bytes()==before
    assert not (install/"versions"/third["commit"]).exists()
    stable.write_bytes(shared_bytes)
    progress=[]
    staged=stage_delta(delta,install,updated,qualification=True,progress=lambda m,p:progress.append(p))
    assert stage_delta(delta,install,updated,qualification=True)==staged
    assert pointer(install)==old_active and shared.read_bytes()==before and progress[-1]==100
    assert (staged/"_internal"/"library.dll").read_bytes()==b"new runtime"
    assert not (staged/"_internal"/"python-module.pyc").exists()
    assert (staged/"_internal"/"new-module.pyc").read_bytes()==b"new module"
    assert (staged/"_internal"/"common.dll").read_bytes()==shared_bytes
    assert install_archive(delta,install,updated,qualification=True)==staged
    assert pointer(install)["active"]==third["commit"] and shared.read_bytes()==before
    rejected(lambda:stage_delta(delta,install,updated,qualification=True))
    assert rollback(install,qualification=True)[0]==str(folder/HUD)
    assert stable.read_bytes()==shared_bytes
    tampered=root/"tampered-delta.zip"
    tampered.write_bytes(delta.read_bytes()+b"x")
    rejected(lambda:stage_delta(tampered,install,updated,qualification=True))
    # Corrupt/unsafe metadata is rejected even with a matching download digest.
    import shutil
    shutil.rmtree(filesystem_path(staged))
    unsafe=root/"unsafe-delta.zip"
    with zipfile.ZipFile(delta) as inp,zipfile.ZipFile(unsafe,"w",compression=zipfile.ZIP_DEFLATED) as out:
        for item in inp.infolist():out.writestr(item,inp.read(item))
        out.writestr("hud/../escape",b"bad")
    rejected(lambda:stage_delta(unsafe,install,{**third,"delta":{**d,"size":unsafe.stat().st_size,"sha256":sha(unsafe)}},qualification=True))
    assert pointer(install)["active"]==first["commit"] and not (install/"versions"/third["commit"]).exists()
    # The existing installation remains active if reconstruction fails; fall
    # back automatically to the full authenticated archive without prompting.
    transfer=root/"small-transfer.zip";transfer.write_bytes(delta.read_bytes())
    messages=[]
    with patch.object(setup,"download_incremental",return_value=transfer),patch.object(setup,"stage_delta",side_effect=ValueError("fixture reuse failure")),patch.object(setup,"download",return_value=three) as full:
        assert setup.fetch_update(install,updated,root,10,progress=lambda m,p=None:messages.append(m))==three
        full.assert_called_once()
    assert not transfer.exists() and any("full verified package" in x for x in messages)
    assert pointer(install)["active"]==first["commit"]
    print("Verified incremental update, reused bytes, removed files, rollback, tamper rejection, layout and automatic full fallback passed")
    # Exact known held release is rejected even if an old approval line or
    # matching bytes remain. Synthetic fixtures only: no held executable is
    # used, and legacy state is simulated by mocking the future local gate.
    from advanced_install import HELD_COMMIT,HELD_SEQUENCE,check_installed
    from sidecar_install import write_pointer
    held_package,held_offer=package(HELD_COMMIT,HELD_SEQUENCE)
    successor_package,successor_offer=package("9"*40,331)
    affected=root/"affected"
    rejected(lambda:validate_offer(held_offer))
    rejected(lambda:install_archive(held_package,affected,held_offer,qualification=True))
    assert pointer(affected)["active"] is None
    with patch("advanced_install.is_held_release",return_value=False):
        legacy=install_archive(held_package,affected,held_offer,qualification=True)
    assert check_installed(legacy,HELD_COMMIT,qualification=True)["sequence"]==330
    # Model the observed damaged/quarantined installation without using any
    # real held bytes. Keep its pointer and layout, but remove one fixture file.
    (legacy/HUD).unlink()
    assert setup.current_sequence(affected)==HELD_SEQUENCE
    rejected(lambda:check_installed(legacy,HELD_COMMIT,qualification=True))
    rejected(lambda:launch_arguments(affected,qualification=True))
    rejected(lambda:verified_updater(affected,qualification=True))
    old_layout_bytes=(affected/"studio-layout.json").read_bytes()
    rejected(lambda:install_archive(one,affected,first,qualification=True))
    # Force the GUI transfer path to use the complete replacement, never a
    # delta even if an old client offer includes such metadata.
    with patch.object(setup,"download",return_value=successor_package) as full,patch.object(setup,"download_incremental") as partial:
        assert setup.fetch_update(affected,{**successor_offer,"delta":{}},root,HELD_SEQUENCE)==successor_package
        full.assert_called_once();partial.assert_not_called()
    # A withdrawn offer after complete staging cannot publish an active
    # pointer or replace the existing layout. The known held install remains
    # unlaunchable, but is readable for migration.
    def withdrawn():
        raise ValueError("fixture approval withdrawn")
    before_pointer=pointer(affected)
    rejected(lambda:install_archive(successor_package,affected,successor_offer,
        qualification=True,authorize_activation=withdrawn))
    assert pointer(affected)==before_pointer
    assert (affected/"studio-layout.json").read_bytes()==old_layout_bytes
    assert not (affected/"versions"/successor_offer["commit"]).exists()
    active=install_archive(successor_package,affected,successor_offer,
        qualification=True,authorize_activation=lambda:None)
    assert pointer(affected)["previous"] is None
    assert (affected/"studio-layout.json").read_bytes()==old_layout_bytes
    assert legacy.exists() and not (legacy/HUD).exists() and launch_arguments(affected,qualification=True)[0]==str(active/HUD)
    # Explicitly forged legacy rollback pointer must not transition back.
    current=pointer(affected)
    write_pointer(affected,{"schema":1,"active":current["active"],"previous":HELD_COMMIT})
    rejected(lambda:rollback(affected,qualification=True))
    assert pointer(affected)["active"]==current["active"]
    # Prevent a delta from using the withdrawn build as its source.
    from advanced_delta import delta_offer,asset_name
    held_delta={"name":asset_name(held_offer),"url":"https://example.invalid/fixture.zip",
        "size":1,"sha256":"a"*64,"baseSequence":HELD_SEQUENCE,"baseCommit":HELD_COMMIT}
    rejected(lambda:delta_offer({**successor_offer,"delta":held_delta}))
    # Repair the known root launcher with exact verified successor bytes.
    # The real held digest is never copied into fixtures.
    root_launcher=affected/setup.LAUNCHER
    root_launcher.write_bytes((legacy/UPDATER).read_bytes())
    fixture_held_hash=sha(root_launcher)
    with patch.object(setup,"HELD_SETUP_SHA256",fixture_held_hash):
        assert setup.install_verified_launcher(affected,qualification=True)==root_launcher
        assert sha(root_launcher)==sha(active/UPDATER)
    root_launcher.unlink()
    assert setup.install_verified_launcher(affected,qualification=True)==root_launcher
    assert sha(root_launcher)==sha(active/UPDATER)
    root_launcher.write_bytes(b"unrecognized local file")
    rejected(lambda:setup.install_verified_launcher(affected,qualification=True))
    assert root_launcher.read_bytes()==b"unrecognized local file"
    # A known prior root bootstrap is identified from its actual original
    # installed updater bytes and replaced rather than silently reused.
    root_launcher.write_bytes((legacy/UPDATER).read_bytes())
    assert setup.install_verified_launcher(affected,qualification=True)==root_launcher
    assert sha(root_launcher)==sha(active/UPDATER)
    # Failed first activation: no pointer, saved layout or target survives.
    first_revoked=root/"revoked-first"
    rejected(lambda:install_archive(successor_package,first_revoked,successor_offer,
        qualification=True,authorize_activation=withdrawn))
    assert pointer(first_revoked)["active"] is None
    assert not (first_revoked/"studio-layout.json").exists()
    assert not (first_revoked/"versions"/successor_offer["commit"]).exists()
    print("Held build local denylist, blocked rollback/delta, withdrawn activation and verified launcher migration passed")
    shutil.rmtree(filesystem_path(affected))
    # Clean the deep fixture through the same long-path-aware spelling.
    shutil.rmtree(filesystem_path(install))
print("Prebuilt archive verification, no compilation, owner layout import, update preservation, rollback and publication guard passed")

from advanced_update import select,download,REPO,PREFIX,ASSET
from unittest.mock import patch
from io import BytesIO
from hashlib import sha256
commit="f"*40
url="https://github.com/"+REPO+"/releases/download/"+PREFIX+commit[:12]+"/"+ASSET
payload=b"verified advanced fixture"
release={"draft":False,"prerelease":True,"tag_name":PREFIX+commit[:12],
         "body":"Advanced HUD build sequence: 12\nAdvanced HUD commit: "+commit+"\nAdvanced HUD distribution: approved",
         "assets":[{"name":ASSET,"size":len(payload),"digest":"sha256:"+sha256(payload).hexdigest(),"browser_download_url":url}]}
offer=select([release],11)
from advanced_delta import asset_name
from advanced_update import download_incremental
delta_payload=b"patch"
base={"sequence":11,"commit":"d"*40}
name=asset_name(base)
delta_url=url.rsplit("/",1)[0]+"/"+name
delta_asset={"name":name,"size":len(delta_payload),"digest":"sha256:"+sha256(delta_payload).hexdigest(),"browser_download_url":delta_url,"state":"uploaded"}
delta_release={**release,"assets":[*release["assets"],delta_asset]}
small=select([delta_release],11)
assert small["delta"]["baseCommit"]==base["commit"] and small["delta"]["size"]==len(delta_payload)
assert "delta" not in select([delta_release],10)
assert "delta" not in select([{**delta_release,"assets":[*delta_release["assets"],delta_asset]}],11)
assert "delta" not in select([{**release,"assets":[*release["assets"],{**delta_asset,"browser_download_url":"https://example.com/unsafe"}]}],11)
with TemporaryDirectory() as d:
    with patch("advanced_update.open_url",return_value=BytesIO(delta_payload)) as req:
        assert download_incremental(small,d,11).read_bytes()==delta_payload
        req.assert_called_once_with(delta_url)
    rejected(lambda:download_incremental(small,d,10))
assert offer["sequence"]==12 and select([release],12) is None
assert select([{**release,"tag_name":"mongrel-hud-latest"}],11) is None
rejected(lambda:select([{**release,"body":release["body"].replace("approved","qualification-only")}],11))
rejected(lambda:select([release,release],11))
rejected(lambda:select([{**release,"assets":[]}],11))
with TemporaryDirectory() as d:
    class SlowChunks(BytesIO):
        def read(self,size=-1):return super().read(min(size,4))
    progress=[];percentages=[]
    def capture(message,percent=None):
        progress.append(message);percentages.append(percent)
    with patch("advanced_update.open_url",return_value=SlowChunks(payload)) as request:
        staged=download(offer,d,11,progress=capture)
        assert staged.read_bytes()==payload
        request.assert_called_once_with(url)
    assert "0%" in progress[0] and any("100%" not in p and "0%" not in p for p in progress[1:-1])
    assert "100%" in progress[-2] and "verifying package SHA-256" in progress[-1]
    assert percentages[0]==0 and percentages[-2:]==[100,None] and percentages[:-1]==sorted(percentages[:-1])
    staged.unlink()
    progress.clear()
    with patch("advanced_update.open_url",return_value=BytesIO(b"x")):
        rejected(lambda:download(offer,d,11,progress=lambda message,percent=None:progress.append(message)))
    assert not any("100%" in p or "verifying" in p for p in progress)
    assert not list(Path(d).iterdir())
    rejected(lambda:download({**offer,"url":"https://example.com/unsafe.zip"},d,11))
print("Separate approved advanced release selection and verified download passed")

# Advanced update discovery cannot be displaced by frequent stable releases.
from advanced_update import check as check_index,API,PAGE_SIZE
stable={"draft":False,"prerelease":False,"tag_name":"mongrel-hud-latest"}
pages=[BytesIO(json.dumps([stable]*PAGE_SIZE).encode()),BytesIO(json.dumps([release]).encode())]
progress=[]
with patch("advanced_update.open_url",side_effect=pages) as request:
    assert check_index(11,progress=lambda message,percent=None:progress.append(message))==offer
    assert progress==["Checking official releases · page 1…","Checking official releases · page 2…"]
    assert [call.args[0] for call in request.call_args_list]==[API+"&page=1",API+"&page=2"]
with patch("advanced_update.MAX_PAGES",1),patch("advanced_update.open_url",return_value=BytesIO(json.dumps([stable]*PAGE_SIZE).encode())):
    rejected(lambda:check_index(11))
print("Multi-page advanced-channel discovery passed")

from advanced_runtime_terms import accepted,require_accepted,record_acceptance,write_terms,TERMS_SHA256,ACCEPTANCE_FILE
with TemporaryDirectory() as d:
    root=Path(d)/"fixture"
    assert not accepted(root)
    rejected(lambda:record_acceptance(root,agreed=False))
    assert not root.exists()
    try:require_accepted(root)
    except RuntimeError:pass
    else:raise AssertionError("Missing Windows runtime consent accepted")
    record_acceptance(root,agreed=True)
    require_accepted(root)
    terms=root/"terms.txt";write_terms(terms)
    assert sha(terms)==TERMS_SHA256
    (root/ACCEPTANCE_FILE).write_text(json.dumps({"schema":1,"termsSHA256":"0"*64}))
    assert not accepted(root)
print("Explicit, local, version-specific Windows runtime terms acceptance passed")

# In-app update downloads while HUD is running and uses a verified versioned
# updater; the headless handoff waits for closure, rejects a changed offer
# and relaunches the verified current build without a second GUI.
import advanced_setup as setup
from contextlib import nullcontext
from unittest.mock import patch
with TemporaryDirectory() as d:
    root=Path(d)
    updater=root/"active-updater.exe";updater.write_bytes(b"fixture")
    def staged_download(selected,folder,current,*,progress=None):
        assert selected==offer and current==11
        if progress:progress("Downloading fixture · 100%")
        archive=Path(folder)/"advanced-test.zip";archive.write_bytes(payload)
        return archive
    with patch.object(setup,"require_accepted"),patch.object(setup,"operation",side_effect=lambda _:nullcontext()),\
         patch.object(setup,"verified_updater",return_value=(str(updater),11)),patch.object(setup,"check",return_value=offer),\
         patch.object(setup,"download",side_effect=staged_download),patch.object(setup,"ensure_closed") as closed:
        progress=[]
        executable,request=setup.prepare_in_app(root,offer,progress=lambda message,percent=None:progress.append(message))
        assert executable==str(updater) and request.is_file() and not closed.called
        assert progress==["Verifying current installation and updater…","Rechecking official release approval…","Downloading fixture · 100%","Package verified · preparing restart…"]
    assert setup.read_in_app_request(root,request)[0]==offer
    original=request.read_text()
    request.write_text(json.dumps({"offer":offer,"archive":"../unsafe.zip"}))
    rejected(lambda:setup.read_in_app_request(root,request))
    request.write_text(original)
    with patch.object(setup.sys,"executable",str(updater)),patch.object(setup,"require_accepted"),\
         patch.object(setup,"operation",side_effect=lambda _:nullcontext()),patch.object(setup,"current_sequence",return_value=11),\
         patch.object(setup,"updater_arguments",return_value=[str(updater),"--updates"]),patch.object(setup,"ensure_closed"),\
         patch.object(setup,"check",return_value=offer),patch.object(setup,"install_archive") as install,\
         patch.object(setup,"create_shortcuts"),patch.object(setup,"install_verified_launcher",return_value=root/setup.LAUNCHER),patch.object(setup,"start_hud") as launch:
        assert setup.apply_in_app(root,request,True)==0
        install.assert_called_once();launch.assert_called_once_with(root)
    result=setup.take_in_app_result(root)
    assert result["resumeAdvanced"] and result["message"].startswith("Updated to build")
    assert not request.parent.exists() and setup.take_in_app_result(root) is None
    with patch.object(setup,"operation",side_effect=lambda _:nullcontext()),patch.object(setup,"require_accepted"),\
         patch.object(setup,"verified_updater",return_value=(str(updater),11)),patch.object(setup,"check",return_value=offer),\
         patch.object(setup,"download",side_effect=staged_download):
        _,request=setup.prepare_in_app(root,offer)
    with patch.object(setup.sys,"executable",str(updater)),patch.object(setup,"require_accepted"),\
         patch.object(setup,"operation",side_effect=lambda _:nullcontext()),patch.object(setup,"current_sequence",return_value=11),\
         patch.object(setup,"updater_arguments",return_value=[str(updater),"--updates"]),patch.object(setup,"ensure_closed"),\
         patch.object(setup,"check",return_value=None),patch.object(setup,"install_archive") as install,\
         patch.object(setup,"start_hud") as launch:
        assert setup.apply_in_app(root,request)==1
        assert not install.called;launch.assert_called_once_with(root)
    assert setup.take_in_app_result(root)["message"].startswith("Update not completed")
print("In-app update preparation, verified headless handoff, restart and changed-offer rejection passed")


# A copied bootstrap left by a failed first installation must not survive the
# repaired install. Never replace the active installation's launcher.
with TemporaryDirectory() as d:
    root=Path(d);source=root/"new-setup.exe";source.write_bytes(b"new installer fixture")
    target=root/setup.LAUNCHER;target.write_bytes(b"old inactive launcher fixture")
    with patch.object(setup.sys,"frozen",True,create=True),patch.object(setup.sys,"executable",str(source)):
        assert setup.stage_launcher(root,replace_uninstalled=True)==target
        assert target.read_bytes()==source.read_bytes()
        target.write_bytes(b"active launcher fixture")
        from sidecar_install import write_pointer
        write_pointer(root,{"schema":1,"active":"c"*40,"previous":None})
        assert setup.stage_launcher(root,replace_uninstalled=True)==target
        assert target.read_bytes()==b"active launcher fixture"
try:
    with setup.install_step("package extraction and verification"):
        raise FileNotFoundError(2,"missing",r"C:\Users\Private Name\a\package.bin")
except setup.InstallStepError as e:
    assert "package extraction and verification" in str(e) and "FileNotFoundError" in str(e)
    assert "path length" in str(e) and "Private Name" not in str(e)
else:raise AssertionError("Installer did not report the failure phase")
print("Inactive bootstrap repair, active bootstrap preservation and private phase-specific error passed")


# A release selected while it was approved cannot be installed after the offer
# is withdrawn. No network transfer or launcher write may be reached.
with TemporaryDirectory() as d:
    root=Path(d)
    with patch.object(setup,"operation",side_effect=lambda _:nullcontext()),patch.object(setup,"require_accepted"),\
         patch.object(setup,"ensure_closed"),patch.object(setup,"current_sequence",return_value=11),\
         patch.object(setup,"check",return_value=None),patch.object(setup,"fetch_update") as fetch,\
         patch.object(setup,"install_archive") as install:
        try:
            setup.apply(root,offer,None)
        except setup.InstallStepError as error:
            assert "official release revalidation" in str(error)
        else:raise AssertionError("Withdrawn release accepted")
        fetch.assert_not_called();install.assert_not_called()
    with patch.object(setup,"operation",side_effect=lambda _:nullcontext()),patch.object(setup,"require_accepted"),\
         patch.object(setup,"verified_updater",return_value=("fixture.exe",11)),\
         patch.object(setup,"check",return_value={**offer,"sha256":"b"*64}),patch.object(setup,"fetch_update") as fetch:
        rejected(lambda:setup.prepare_in_app(root,offer))
        fetch.assert_not_called()
    assert not list(root.iterdir())
print("Stale GUI and in-app offers refuse transfer before creating any files")
