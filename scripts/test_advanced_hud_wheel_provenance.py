import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zipfile
from verify_advanced_hud_wheel_provenance import member_results

class TestWheelProof(unittest.TestCase):
    def test_exact_and_changed(self):
        with TemporaryDirectory() as d:
            f=Path(d)/"fixture.whl"
            with zipfile.ZipFile(f,"w") as z:z.writestr("lib/Qt6Core.dll",b"sample")
            row={"member":"lib/qt6core.dll","packagedPath":"_internal/Qt6Core.dll","sha256":hashlib.sha256(b"sample").hexdigest()}
            self.assertTrue(member_results(f,[row])[0]["matched"])
            row["sha256"]="a"*64
            self.assertFalse(member_results(f,[row])[0]["matched"])
            row["member"]="missing.dll"
            self.assertFalse(member_results(f,[row])[0]["matched"])
    def test_renamed_blas(self):
        with TemporaryDirectory() as d:
            f=Path(d)/"fixture.whl"
            with zipfile.ZipFile(f,"w") as z:z.writestr("lib/libscipy_openblas64_.dll",b"sample")
            row={"member":None,"basenamePrefix":"libscipy_openblas64_","packagedPath":"renamed.dll","sha256":hashlib.sha256(b"sample").hexdigest()}
            self.assertTrue(member_results(f,[row])[0]["matched"])
if __name__=="__main__":unittest.main()
