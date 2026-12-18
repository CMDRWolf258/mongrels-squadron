from pathlib import Path
from tempfile import TemporaryDirectory
import io,tarfile,zipfile
from extract_advanced_hud_qt_notices import extract_archive,is_notice
assert is_notice("qt/qtbase/LICENSES/LGPL-3.0-only.txt",qt=True)
assert is_notice("qt/qtwebengine/src/3rdparty/chromium/third_party/foo/README.chromium",qt=True)
assert not is_notice("qt/qtcharts/LICENSE",qt=True)
assert not is_notice("qt/qtbase/license.cpp",qt=True)
assert not is_notice("qt/../LICENSE",qt=True)
with TemporaryDirectory() as d:
    archive=Path(d)/"source.tar.xz";out=Path(d)/"notices.zip"
    with tarfile.open(archive,"w:xz") as z:
        for name in ("qt/qtbase/LICENSES/LGPL-3.0-only.txt","qt/qtwebengine/src/3rdparty/chromium/LICENSE",
                "qt/qtcharts/LICENSE","qt/qtbase/license.cpp"):
            data=b"inert license fixture";m=tarfile.TarInfo(name);m.size=len(data);z.addfile(m,io.BytesIO(data))
    records=[]
    with zipfile.ZipFile(out,"w") as z:extract_archive(archive,z,qt=True,records=records)
    assert len(records)==2
    with zipfile.ZipFile(out) as z:assert set(z.namelist())=={r["path"] for r in records}
print("Qt source notice selection and archive fixture passed")
