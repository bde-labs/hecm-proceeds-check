"""The installed wheel must ship the HECM tables and run a sample."""
import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _clean_build_debris():
    for name in ("build", "hecm_proceeds_check.egg-info", "hecm-proceeds-check.egg-info", ".wheel-test"):
        path = ROOT / name
        if path.exists():
            shutil.rmtree(path)
    for path in list(ROOT.rglob("__pycache__")):
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)


def _tool_env(home: Path, tmp: Path, pythonpath: str = "") -> dict:
    """Build a small environment. Do not copy the process environment."""
    python_dir = str(Path(sys.executable).resolve().parent)
    env = {
        "PATH": python_dir + ":/usr/bin:/bin",
        "HOME": str(home),
        "TMPDIR": str(tmp),
        "TEMP": str(tmp),
        "TMP": str(tmp),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        "PYTHONNOUSERSITE": "1",
    }
    if pythonpath:
        env["PYTHONPATH"] = pythonpath
    return env


class InstalledWheelTests(unittest.TestCase):
    def test_wheel_ships_tables_and_runs_sample(self):
        # The offline check has no network and must not provision a build backend.
        if importlib.util.find_spec("setuptools") is None:
            self.skipTest("setuptools is not installed")
        sample = ROOT / "samples" / "ok_arm_traditional.json"
        scratch = ROOT / ".wheel-test"
        scratch.mkdir(exist_ok=True)
        try:
            with tempfile.TemporaryDirectory(dir=scratch) as tmp:
                work = Path(tmp)
                self.assertTrue(str(work.resolve()).startswith(str(ROOT.resolve()) + "/"))
                env = _tool_env(work, work)
                wheel_dir = work / "wheels"
                site = work / "site"
                wheel_dir.mkdir()
                built = subprocess.run(
                    [
                        sys.executable, "-m", "pip", "wheel",
                        "--no-deps", "--no-build-isolation", "--no-cache-dir",
                        "-w", str(wheel_dir), str(ROOT),
                    ],
                    cwd=work,
                    env=env,
                    text=True,
                    capture_output=True,
                )
                self.assertEqual(built.returncode, 0, built.stderr[-500:])
                wheels = list(wheel_dir.glob("*.whl"))
                self.assertEqual(len(wheels), 1)
                import zipfile
                with zipfile.ZipFile(wheels[0]) as archive:
                    names = archive.namelist()
                self.assertIn("hecm_proceeds_check/limits.json", names)
                self.assertIn("hecm_proceeds_check/plf_excerpt.csv", names)
                installed = subprocess.run(
                    [
                        sys.executable, "-m", "pip", "install",
                        "--no-deps", "--no-index", "--no-cache-dir",
                        "--target", str(site), str(wheels[0]),
                    ],
                    cwd=work,
                    env=env,
                    text=True,
                    capture_output=True,
                )
                self.assertEqual(installed.returncode, 0, installed.stderr[-500:])
                ran = subprocess.run(
                    [
                        sys.executable, "-B", "-c",
                        "import sys\n"
                        "from hecm_proceeds_check.cli import main_cli\n"
                        "sys.argv = ['hecm-proceeds-check', %r]\n"
                        "raise SystemExit(main_cli())\n" % str(sample),
                    ],
                    cwd=work,
                    env=_tool_env(work, work, str(site)),
                    text=True,
                    capture_output=True,
                )
                self.assertEqual(ran.returncode, 0, ran.stderr[-500:])
                self.assertIn("files: 1, errors: 0, warnings: 0", ran.stdout)
        finally:
            _clean_build_debris()


if __name__ == "__main__":
    unittest.main()
