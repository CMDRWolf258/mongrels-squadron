"""Build-time component identity, not source correspondence approval.

Run with the same dependency environment used to freeze the HUD.
The qualification artifact combines this evidence with native file hashes.
"""
import contextlib
import io
import json
from pathlib import Path
import ssl
import sys
import tkinter

import cv2
import numpy
import onnxruntime
import shapely
from PIL import features

def main():
    numpy_info=io.StringIO()
    with contextlib.redirect_stdout(numpy_info):numpy.show_config()
    pillow_info=io.StringIO()
    features.pilinfo(out=pillow_info)
    info={
        "python":sys.version,
        "openssl":ssl.OPENSSL_VERSION,
        "tcl":tkinter.Tcl().eval("info patchlevel"),
        "opencv":cv2.getBuildInformation(),
        "numpy":numpy_info.getvalue(),
        "onnxRuntime":onnxruntime.get_build_info(),
        "geos":shapely.geos_version_string,
        "geosCapi":shapely.geos_capi_version_string,
        "pillow":pillow_info.getvalue(),
        "correspondingSourceVerified":False,
        "redistributionApproved":False,
    }
    Path("hud-native-build-details.json").write_text(json.dumps(info,indent=2),encoding="utf-8")
if __name__=="__main__":main()
