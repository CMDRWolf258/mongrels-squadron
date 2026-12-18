"""Offline fixture checks for narrowing the frozen Windows Qt package."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from prune_overlay_qt_modules import surplus,prune

with TemporaryDirectory() as temp:
    root=Path(temp)/"MongrelOverlayCandidate"
    removed=["_internal/PySide6/Qt6Charts.dll",
             "_internal/PySide6/Qt6Quick3DParticleEffects.dll",
             "_internal/PySide6/qml/QtQuick/Timeline/qmldir",
             "_internal/PySide6/qml/QtQuick/VirtualKeyboard/test.qml",
             "_internal/PySide6/qml/QtGraphs/qmldir",
             "_internal/PySide6/plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll",
             "_internal/PySide6/plugins/qmltooling/qmldbg_quick3dprofiler.dll"]
    retained=["MongrelOverlayCandidate.exe","_internal/PySide6/Qt6WebEngineCore.dll",
              "_internal/PySide6/Qt6Quick.dll","_internal/PySide6/Qt6Core.dll",
              "_internal/PySide6/Qt6QuickWidgets.dll",
              "_internal/PySide6/qml/QtQuick/Controls/qmldir",
              "_internal/PySide6/qml/QtWebEngine/qmldir",
              "notices/Qt6Charts.dll", "app/Qt6Quick3D.dll"]
    for path in removed+retained:
        p=root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b"fixture")
    assert all(surplus(p) and surplus(p.replace("/","\\")) for p in removed)
    assert not any(surplus(p) for p in retained)
    report=Path(temp)/"report.json"
    with patch("prune_overlay_qt_modules.native_imports",return_value={"qt6charts.dll"}):
        # A file with the same base name in notices is not a usable native DLL.
        try:prune(root,report)
        except ValueError as e:assert "Retained binaries depend" in str(e)
        else:raise AssertionError("missing native dependency was not rejected")
        assert all((root/p).is_file() for p in removed)
    with patch("prune_overlay_qt_modules.native_imports",return_value=set()):
        result=prune(root,report)
    assert result["redistributionApproved"] is False
    assert result["removedFiles"]==len(removed)
    assert all(not (root/p).exists() for p in removed)
    assert all((root/p).is_file() for p in retained)
print("Qt surplus rules, retained-file preservation, and native-import refusal passed")
