import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from matrix_connectors.__main__ import main
from tools.bundle import build


class InstalledPackages(unittest.TestCase):
    def test_each_snapshot_runs_from_outside_the_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("onvif", "axis", "mjpeg"):
                with self.subTest(connector=name):
                    package = Path(tmp, name)
                    manifest = build(name, package)
                    files = {
                        p.relative_to(package).as_posix()
                        for p in package.rglob("*")
                        if p.is_file()
                    }
                    self.assertEqual(files, {"manifest.json", *manifest["files"]})
                    self.assertEqual("relay_entrypoint" in manifest, name == "mjpeg")
                    self.assertNotIn("refresh_seconds", manifest)
                    module = manifest["entrypoint"][:-3].replace("/", ".")
                    result = subprocess.run(
                        [
                            sys.executable,
                            "-I",
                            "-B",
                            "-c",
                            (
                                "import runpy,sys; p,m=sys.argv[1:]; sys.path.insert(0,p); "
                                "sys.argv=[m]; runpy.run_module(m,run_name='__main__')"
                            ),
                            str(package),
                            module,
                        ],
                        cwd=tmp,
                        capture_output=True,
                        timeout=15,
                        check=True,
                        input=b'{"version":1,"op":"identify","config":{},"secrets":{}}\n',
                    )
                    self.assertEqual(json.loads(result.stdout)["error"], "config")

    def test_independent_manifest_and_template(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp, "snapshot")
            build(root / "examples/manifest.json", target, source_root=root)
            self.assertTrue((target / "examples/template.py").is_file())
            self.assertFalse((target / "matrix_connectors/host.py").exists())
            own = Path(tmp, "vendor.json")
            own.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "id": "vendor",
                        "runtime": "python",
                        "entrypoint": "../device.py",
                        "files": ["../device.py"],
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                build(own, Path(tmp, "broken"))

    def test_renewal_and_voluntary_native_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp, "bundle")
            cfg = Path(tmp, "camera.json")
            cfg.write_text('{"host":"127.0.0.1"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                build("onvif", pkg, 0)
            self.assertEqual(build("onvif", pkg, 60)["refresh_seconds"], 60)
            with self.assertRaises(FileExistsError):
                build("onvif", pkg)
            with (
                patch(
                    "matrix_connectors.__main__.native",
                    return_value={"id": "example", "enabled": False},
                ) as native,
                patch(
                    "matrix_connectors.__main__.getpass.getpass",
                    return_value="fixture-only",
                ),
                redirect_stdout(io.StringIO()) as out,
            ):
                self.assertEqual(
                    main(
                        [
                            "install",
                            str(pkg),
                            "--name",
                            "Camera",
                            "--config",
                            str(cfg),
                            "--user",
                            "viewer",
                        ]
                    ),
                    0,
                )
            args, kwargs = native.call_args
            self.assertEqual(args, ("matric", "connector-install"))
            self.assertEqual(
                kwargs["data"]["secrets"],
                {"username": "viewer", "password": "fixture-only"},
            )
            self.assertEqual(
                kwargs["data"]["interpreter"], str(Path(sys.executable).absolute())
            )
            self.assertEqual(
                json.loads(out.getvalue()), {"id": "example", "enabled": False}
            )
            native.assert_called_once()
