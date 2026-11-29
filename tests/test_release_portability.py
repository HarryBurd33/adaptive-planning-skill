import contextlib
import io
import json
from pathlib import Path, PureWindowsPath
import runpy
import shutil
import tempfile
import unittest
from unittest import mock
import zipfile


ROOT = Path(__file__).resolve().parents[1]


class ReleasePortabilityTests(unittest.TestCase):
    def test_windows_relative_paths_preserve_the_canonical_manifest_and_zip(self):
        with tempfile.TemporaryDirectory() as directory:
            checkout = Path(directory).resolve()
            for source in (*ROOT.glob('*.md'), ROOT / 'LICENSE'):
                shutil.copyfile(source, checkout / source.name)
            skill = checkout / 'adaptive-planning'
            shutil.copytree(ROOT / skill.name, skill, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
            shutil.copytree(ROOT / 'scripts', checkout / 'scripts')
            manifest = skill / 'validation/manifest.json'
            original_manifest = manifest.read_bytes()

            def package():
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    runpy.run_path(str(checkout / 'scripts/package_skill.py'), run_name='__main__')
                return checkout / json.loads(output.getvalue())['archive']

            native_archive = package().read_bytes()
            relative_to = Path.relative_to

            def windows_relative_to(path, parent, *args, **kwargs):
                relative = relative_to(path, parent, *args, **kwargs)
                return PureWindowsPath(*relative.parts) if parent == skill else relative

            with mock.patch.object(Path, 'relative_to', windows_relative_to):
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    with self.assertRaises(SystemExit) as result:
                        runpy.run_path(str(checkout / 'scripts/validate_release.py'), run_name='__main__')
                self.assertEqual(result.exception.code, 0, output.getvalue())
                rebuilt = package()
            self.assertEqual(manifest.read_bytes(), original_manifest)
            self.assertEqual(rebuilt.read_bytes(), native_archive)
            expected = {'adaptive-planning/' + name for name in json.loads(original_manifest)['files']}
            expected.add('adaptive-planning/validation/manifest.json')
            with zipfile.ZipFile(rebuilt) as archive:
                self.assertEqual(set(archive.namelist()), expected)
                self.assertTrue(all(member.create_system == 3 for member in archive.infolist()))


if __name__ == '__main__':
    unittest.main()
