"""Offline advanced installer fixtures. No build, network or real user files."""
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import json,sys,zipfile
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
        assets={EXE:content,LONG_MEMBER:b"long-path dependency fixture"}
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
    import shutil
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
         patch.object(setup,"verified_updater",return_value=(str(updater),11)),\
         patch.object(setup,"download",side_effect=staged_download),patch.object(setup,"ensure_closed") as closed:
        progress=[]
        executable,request=setup.prepare_in_app(root,offer,progress=lambda message,percent=None:progress.append(message))
        assert executable==str(updater) and request.is_file() and not closed.called
        assert progress==["Verifying current installation and updater…","Downloading fixture · 100%","Package verified · preparing restart…"]
    assert setup.read_in_app_request(root,request)[0]==offer
    original=request.read_text()
    request.write_text(json.dumps({"offer":offer,"archive":"../unsafe.zip"}))
    rejected(lambda:setup.read_in_app_request(root,request))
    request.write_text(original)
    with patch.object(setup.sys,"executable",str(updater)),patch.object(setup,"require_accepted"),\
         patch.object(setup,"operation",side_effect=lambda _:nullcontext()),patch.object(setup,"current_sequence",return_value=11),\
         patch.object(setup,"updater_arguments",return_value=[str(updater),"--updates"]),patch.object(setup,"ensure_closed"),\
         patch.object(setup,"check",return_value=offer),patch.object(setup,"install_archive") as install,\
         patch.object(setup,"create_shortcuts"),patch.object(setup,"start_hud") as launch:
        assert setup.apply_in_app(root,request,True)==0
        install.assert_called_once();launch.assert_called_once_with(root)
    result=setup.take_in_app_result(root)
    assert result["resumeAdvanced"] and result["message"].startswith("Updated to build")
    assert not request.parent.exists() and setup.take_in_app_result(root) is None
    with patch.object(setup,"operation",side_effect=lambda _:nullcontext()),patch.object(setup,"require_accepted"),\
         patch.object(setup,"verified_updater",return_value=(str(updater),11)),\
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
