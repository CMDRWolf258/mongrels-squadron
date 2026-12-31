"""Verify archived build 330's Microsoft runtime provenance without executing
any installer or component. Record-only validation never runs a binary.

To reproduce on a disposable non-Windows environment, provide a trusted
osslsigncode 2.9 executable and the exact independently downloaded Microsoft
DER root and CRLs named by the evidence record. None of these are a malware
scanner or a substitute for the exact-byte future release gate.
"""
import argparse
from importlib import import_module
import json
from pathlib import Path
import re
import struct
import subprocess
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[1]
RECORD=ROOT/"docs/advanced-hud-build-330-runtime-signature-evidence.json"
INVENTORY=ROOT/"docs/advanced-hud-build-330-native-inventory.json"
audit=import_module("audit-advanced-hud-setup-provenance")
HEX=re.compile(r"^[a-f0-9]{64}$")

def validate_record():
    r=json.loads(RECORD.read_text(encoding="utf-8"))
    raw=INVENTORY.read_bytes()
    if (r["schema"]!=1 or r["installerSHA256"]!=audit.SHA or r["installerBytes"]!=audit.SIZE
            or audit.sha(raw)!="b7d889bcd26784d5971b48cd76c37923b9756481df5e0b54b67bd17f545be4b3"
            or r["nativeInventorySHA256"]!=audit.sha(raw)):
        raise ValueError("Archived incident identities changed")
    expected={row["path"]:row for row in json.loads(raw) if
              row["path"].startswith("api-ms-win-") or row["path"]=="ucrtbase.dll"}
    rows=r["files"]
    if len(rows)!=43 or len(expected)!=43 or {row["name"] for row in rows}!=set(expected):
        raise ValueError("Incomplete runtime signature coverage")
    for row in rows:
        if (row["sha256"]!=expected[row["name"]]["sha256"] or row["verified"] is not True
                or row["timestampCrlVerified"] is not True or row["signatureCrlVerified"] is not True
                or row["exitCode"]!=0 or not HEX.fullmatch(row["authenticodeDigest"].lower())
                or not HEX.fullmatch(row["logSha256"]) or not row["timestamp"].startswith("Sep  5 ")
                or row["fileVersion"]!="10.0.26100.1742"):
            raise ValueError("Runtime evidence differs from original inventory")
    print("Archived 43-member signature record matches exact held-build native inventory; schema check only.")
    return r

def convert(openssl,kind,source,target,expected):
    # Verify the historical reference byte identity before parsing. Only
    # vendor reference files are sent to the local OpenSSL subprocess.
    if audit.sha(source.read_bytes())!=expected:
        raise ValueError("Archived Microsoft reference digest differs")
    subprocess.run([openssl,kind,"-inform","DER","-in",str(source),"-out",str(target)],
                   check=True,timeout=15)

def verify(args,r):
    binary=args.setup.read_bytes()
    if len(binary)!=audit.SIZE or audit.sha(binary)!=audit.SHA:
        raise ValueError("Exact held installer required")
    entries=audit.archive_entries(binary)
    with TemporaryDirectory(prefix="hud-runtime-signatures-") as folder:
        d=Path(folder)
        root=d/"root.pem"
        convert(args.openssl,"x509",args.root,root,r["referenceRoot"]["sha256"])
        pem={}
        for kind,source in (("timestamp",args.timestamp_crl),("code",args.code_crl),("root",args.root_crl)):
            pem[kind]=d/(kind+"-crl.pem")
            convert(args.openssl,"crl",source,pem[kind],r["revocationLists"][kind]["sha256"])
        code=d/"code-bundle.pem";code.write_bytes(pem["code"].read_bytes()+pem["root"].read_bytes())
        tsa=d/"timestamp-bundle.pem";tsa.write_bytes(pem["timestamp"].read_bytes()+pem["root"].read_bytes())
        # Explicit digest-pinned CRLs are supplied and both revocation checks
        # are mandatory. Disable automatic network retrieval, not CRL validation.
        command=[args.verifier,"verify","-CAfile",str(root),"-TSA-CAfile",str(root),
                 "-CRLfile",str(code),"-TSA-CRLfile",str(tsa),"-ignore-cdp","-in"]
        for row in r["files"]:
            name=row["name"]
            if Path(name).name!=name or not re.fullmatch(r"(?:api-ms-win-[a-z0-9-]+|ucrtbase)\.dll",name):
                raise ValueError("Unexpected runtime path")
            binary_member=audit.read_entry(binary,entries,name)
            if audit.sha(binary_member)!=row["sha256"]:
                raise ValueError("Original member digest differs")
            # Report conventional version metadata, not an authority on trust.
            off=binary_member.find(b"\xbd\x04\xef\xfe")
            if off<0:raise ValueError("Version metadata unavailable")
            fields=struct.unpack_from("<13I",binary_member,off)
            version=".".join(map(str,(fields[2]>>16,fields[2]&65535,fields[3]>>16,fields[3]&65535)))
            if version!=row["fileVersion"]:raise ValueError("Reference version differs")
            member=d/name
            member.write_bytes(binary_member)
            result=subprocess.run(command+[str(member)],text=True,stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT,timeout=20)
            log=result.stdout
            actual=re.search(r"Current message digest\s*:\s*([A-Fa-f0-9]+)",log)
            calculated=re.search(r"Calculated message digest\s*:\s*([A-Fa-f0-9]+)",log)
            stamp=re.search(r"Timestamp time:\s*(.*)",log)
            flags=("Timestamp Server Signature CRL verification: ok","Timestamp Server Signature verification: ok",
                   "Signature CRL verification: ok","Signature verification: ok","CN=Microsoft Corporation")
            if (result.returncode or not actual or not calculated or not stamp
                    or actual.group(1)!=calculated.group(1) or actual.group(1)!=row["authenticodeDigest"]
                    or stamp.group(1)!=row["timestamp"] or not all(flag in log for flag in flags)):
                raise ValueError("Runtime signature failed: "+name+"\n"+log[-2000:])
            print(name+": signed PE digest, timestamp, Microsoft chain and CRLs verified")
            member.unlink()
    print("43/43 recorded Microsoft runtime signatures independently verified. Not malware clearance.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--validate-record",action="store_true")
    p.add_argument("--setup",type=Path)
    p.add_argument("--verifier")
    p.add_argument("--openssl",default="openssl")
    p.add_argument("--root",type=Path)
    p.add_argument("--root-crl",type=Path)
    p.add_argument("--code-crl",type=Path)
    p.add_argument("--timestamp-crl",type=Path)
    args=p.parse_args()
    r=validate_record()
    if args.validate_record:return
    if not all((args.setup,args.verifier,args.root,args.root_crl,args.code_crl,args.timestamp_crl)):
        p.error("Use --validate-record or provide the exact setup, trusted verifier and archived vendor references.")
    verify(args,r)

if __name__=="__main__":main()
