import io
import unittest
from retain_advanced_hud_native_sources import check_blob, fetch, git_blob, validate_path

class TestNativeSourceRetention(unittest.TestCase):
    def test_pinned_blob(self):
        data=b"sample source"
        row={"path":"source.c","bytes":len(data),"gitBlob":git_blob(data)}
        self.assertEqual(check_blob(data,row),data)
        with self.assertRaises(ValueError):check_blob(b"x"*len(data),row)
    def test_length(self):
        self.assertEqual(fetch("https://example.net/source","example.net",3,lambda *_:io.BytesIO(b"abc")),b"abc")
        with self.assertRaises(ValueError):fetch("https://example.net/source","example.net",2,lambda *_:io.BytesIO(b"abc"))
    def test_source_only_paths(self):
        self.assertEqual(validate_path("sources/build/a.tar.xz"),"sources/build/a.tar.xz")
        for path in ("../../evil","C:/evil","/tmp/evil","a.dll","a.EXE","a\\b"):
            with self.assertRaises(ValueError):validate_path(path)
if __name__=="__main__":unittest.main()
