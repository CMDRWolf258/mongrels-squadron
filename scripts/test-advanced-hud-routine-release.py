"""Offline routine release regression. Inert fixtures, no release/network writes."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
from unittest.mock import patch

import advanced_hud_routine_release as routine
import advanced_hud_release_hold as hold

fixture = runpy.run_path(str(Path(__file__).with_name("test-advanced-hud-release-hold.py")))
held = fixture["paused"]
reject = fixture["reject"]
revision = "a"*40
env = {
    "GITHUB_ACTIONS":"true", "GITHUB_REPOSITORY":hold.REPO,
    "GITHUB_REPOSITORY_ID":routine.REPO_ID, "GITHUB_WORKFLOW_REF":routine.WORKFLOW,
    "GITHUB_REF":"refs/heads/main", "GITHUB_EVENT_NAME":"push",
    "GITHUB_SHA":revision, "GITHUB_RUN_NUMBER":"331", "GITHUB_RUN_ID":"123",
}
assert routine.authorize_environment(revision, env)==332
for key, value in (
    ("GITHUB_ACTIONS","false"), ("GITHUB_REPOSITORY","fork/other"),
    ("GITHUB_REPOSITORY_ID","1"), ("GITHUB_WORKFLOW_REF","other"),
    ("GITHUB_REF","refs/heads/branch"), ("GITHUB_EVENT_NAME","pull_request"),
    ("GITHUB_SHA","b"*40), ("GITHUB_RUN_NUMBER","330"), ("GITHUB_RUN_NUMBER","abc"),
):
    reject(lambda: routine.authorize_environment(revision,{**env,key:value}))
reject(lambda: routine.authorize_environment(hold.COMMIT,{**env,"GITHUB_SHA":hold.COMMIT}))

def release(commit, seq, draft=False):
    return {"tag_name":routine.PREFIX+commit[:12],"draft":draft,"prerelease":True,
            "body":f"Advanced HUD build sequence: {seq}\nAdvanced HUD commit: {commit}\nAdvanced HUD distribution: approved"}
replacement = release(routine.FLOOR_COMMIT,331)
draft = release(revision,332,True)
routine.check_history([[replacement],[held]],revision,332)
routine.check_history([[replacement,held,draft]],revision,332)
for rows in ([replacement], [fixture["fixture"],replacement], [held], [held,replacement,release("d"*40,332)],
             [held,replacement,release("d"*40,333)], [held,release("c"*40,331)],
             [held,{**replacement,"draft":True}], [held,replacement,draft,draft],
             [held,replacement,release(revision,333)], [held,replacement,{**draft,"body":"invalid"}]):
    reject(lambda:routine.check_history([rows],revision,332))

# gh API JSON is UTF-8 even under a non-UTF-8 Windows locale. Never normalize
# or relax the exact hold text; decode it correctly at the subprocess boundary.
from advanced_hud_public_release import gh
encoded = json.dumps([[replacement, held]], ensure_ascii=False).encode("utf-8")
misdecoded = json.loads(encoded.decode("cp1252"))
reject(lambda: routine.check_history(misdecoded,revision,332))
def fixture_gh(command, *, encoding, capture_output, check):
    assert command[:2]==["gh","api"] and encoding=="utf-8" and capture_output and check
    return subprocess.CompletedProcess(command,0,encoded.decode(encoding),"")
with patch.object(subprocess,"run",side_effect=fixture_gh):
    routine.check_remote_history(revision,332,gh)

from types import SimpleNamespace
def fake_refs(value):
    return lambda *a:SimpleNamespace(stdout=json.dumps(value))
tagrow={"ref":"refs/tags/"+routine.PREFIX+revision[:12],"object":{"type":"commit","sha":revision}}
routine.check_tag(revision,fake_refs([]))
routine.check_tag(revision,fake_refs([tagrow]),must_exist=True)
reject(lambda:routine.check_tag(revision,fake_refs([]),must_exist=True))
reject(lambda:routine.check_tag(revision,fake_refs([{**tagrow,"object":{"type":"commit","sha":"b"*40}}])))

sha = "a"*64
record = {"schema":1,"commit":revision,"runId":"123","setupSHA256":sha,
          "bootloaderTextMatchesInstalledWheel":True,"firstPartyCodeMatches":list(routine.MODULES),
          "protectedDefenderScan":"not-performed"}
routine.validate_provenance(record,revision,sha,env)
for key,value in (("commit","b"*40),("runId","124"),("setupSHA256","b"*64),
                  ("bootloaderTextMatchesInstalledWheel",False),("firstPartyCodeMatches",[]),
                  ("protectedDefenderScan","clean")):
    reject(lambda:routine.validate_provenance({**record,key:value},revision,sha,env))
heldsha=hold.EXPECTED["MongrelHUDAdvancedSetup.exe"][1][7:]
reject(lambda:routine.validate_provenance({**record,"setupSHA256":heldsha},revision,heldsha,env))
reject(lambda:routine.reject_held_assets({"fixture":{"digest":"sha256:"+heldsha}}))
routine.reject_held_assets({"fixture":{"digest":"sha256:"+sha}})

# The independent remote-byte check must reject a mismatch (without gh/network).
content=b"inert"
want={"fixture.zip":{"size":len(content),"digest":"sha256:"+hashlib.sha256(content).hexdigest()}}
rows=[{"name":"fixture.zip","id":123}]
def fake_run(command,*,stdout,**kwargs):
    assert command[:3]==["gh","api",f"repos/{hold.REPO}/releases/assets/123"]
    stdout.write(content)
    return subprocess.CompletedProcess(command,0)
def file_sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
with patch.object(routine.subprocess,"run",side_effect=fake_run):
    routine.verify_uploaded_bytes(rows,want,sha=file_sha)
    reject(lambda:routine.verify_uploaded_bytes(rows,{"fixture.zip":{**want["fixture.zip"],"digest":"sha256:"+sha}},sha=file_sha))
    reject(lambda:routine.verify_uploaded_bytes([{"name":"fixture.zip","id":0}],want,sha=file_sha))

print("Routine workflow identity, post-331 monotonic sequences, permanent hold, current-run provenance, and independent draft asset integrity verified.")
