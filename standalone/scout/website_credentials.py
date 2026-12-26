"""Current-Windows-user DPAPI protection for a separate development token.

Never reads EDMC settings or stores plaintext. No fallback on other platforms.
"""
import ctypes
import hashlib
from ctypes import wintypes
import os
from pathlib import Path
import tempfile

from website_identity import valid_token

FILE_NAME="website-token.dpapi"
MAX_BYTES=16384
ENTROPY=b"MongrelScoutStandaloneDev/website-token/v1"


class Blob(ctypes.Structure):
    _fields_=[("cbData",wintypes.DWORD),("pbData",ctypes.POINTER(ctypes.c_ubyte))]


def _blob(raw):
    buffer=(ctypes.c_ubyte*len(raw)).from_buffer_copy(raw)
    return Blob(len(raw),ctypes.cast(buffer,ctypes.POINTER(ctypes.c_ubyte))),buffer


def dpapi(raw,protect,*,entropy_bytes=ENTROPY):
    if os.name!="nt":
        raise OSError("Windows credential protection unavailable")
    crypt=ctypes.WinDLL("crypt32",use_last_error=True)
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    ptr=ctypes.POINTER(Blob)
    crypt.CryptProtectData.argtypes=[ptr,wintypes.LPCWSTR,ptr,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ptr]
    crypt.CryptUnprotectData.argtypes=[ptr,ctypes.c_void_p,ptr,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ptr]
    crypt.CryptProtectData.restype=crypt.CryptUnprotectData.restype=wintypes.BOOL
    kernel.LocalFree.argtypes=[ctypes.c_void_p]
    kernel.LocalFree.restype=ctypes.c_void_p
    source,source_buffer=_blob(raw)
    entropy,entropy_buffer=_blob(entropy_bytes)
    out=Blob()
    try:
        function=crypt.CryptProtectData if protect else crypt.CryptUnprotectData
        # CRYPTPROTECT_UI_FORBIDDEN; current user, never machine-wide.
        description="Mongrel Scout development website token" if protect else None
        if not function(ctypes.byref(source),description,ctypes.byref(entropy),None,None,1,ctypes.byref(out)):
            raise OSError("Windows credential protection failed")
        if not 0<out.cbData<=MAX_BYTES:
            raise OSError("Protected credential size invalid")
        return ctypes.string_at(out.pbData,out.cbData)
    finally:
        ctypes.memset(source_buffer,0,len(source_buffer))
        if out.pbData:
            ctypes.memset(out.pbData,0,out.cbData)
            kernel.LocalFree(ctypes.cast(out.pbData,ctypes.c_void_p))


class CredentialStore:
    def __init__(self,root,codec=dpapi):
        self.path=Path(root)/FILE_NAME
        self.codec=codec

    @staticmethod
    def valid(token):
        return valid_token(token)

    def revision(self):
        """Local read-cache scope only; never decrypt, publish or persist it."""
        try:
            with self.path.open("rb") as stream:
                raw=stream.read(MAX_BYTES+1)
            if not 0<len(raw)<=MAX_BYTES:
                return ("invalid",None)
            return ("protected",hashlib.sha256(raw).digest())
        except FileNotFoundError:
            return ("missing",None)
        except OSError:
            return ("unavailable",None)

    def load(self):
        try:
            with self.path.open("rb") as stream:
                raw=stream.read(MAX_BYTES+1)
            if not 0<len(raw)<=MAX_BYTES:
                return None,"invalid"
            token=self.codec(raw,False).decode("ascii")
            return (token,"loaded") if self.valid(token) else (None,"invalid")
        except FileNotFoundError:
            return None,"missing"
        except (OSError,ValueError,UnicodeError):
            return None,"unavailable"

    def save(self,token):
        if not self.valid(token):
            raise ValueError("Invalid token format")
        _,status=self.load()
        if status not in ("missing","loaded"):
            raise OSError("Existing protected credential unreadable; remove explicitly first")
        raw=self.codec(token.encode("ascii"),True)
        if not 0<len(raw)<=MAX_BYTES or token.encode("ascii") in raw:
            raise OSError("Credential protection failed")
        self.path.parent.mkdir(parents=True,exist_ok=True)
        temp=None
        try:
            with tempfile.NamedTemporaryFile(dir=self.path.parent,prefix="credential-",suffix=".tmp",delete=False) as stream:
                temp=Path(stream.name)
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp,self.path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)

    def remove(self):
        self.path.unlink(missing_ok=True)


RAVEN_ENTROPY=b"MongrelScoutStandaloneDev/raven-key/v1"

def raven_dpapi(raw,protect):
    return dpapi(raw,protect,entropy_bytes=RAVEN_ENTROPY)

class RavenCredentialStore(CredentialStore):
    """Distinct current-user encrypted Raven key; never import EDMC settings."""
    def __init__(self,root,codec=raven_dpapi):
        self.path=Path(root)/"raven-key.dpapi"
        self.codec=codec

    @staticmethod
    def valid(token):
        return isinstance(token,str) and 1<=len(token)<=512 and all(33<=ord(c)<=126 for c in token)
