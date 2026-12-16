"""Tests for Anatomical Studio. Fabricated data only; no network, no model weights needed.

    runtime/bin/python -I -m unittest discover -s app/tests -v

The end-to-end test needs bubblewrap (Linux) or sandbox-exec (macOS); it is skipped otherwise.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np
import pydicom

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / 'studio'))
import anatomy_palette as pal  # noqa: E402
import anatomy_run  # noqa: E402
import fixture  # noqa: E402
import intake  # noqa: E402
import studio  # noqa: E402
import worker  # noqa: E402
from voxel_frame import TestCoordinateConversion  # noqa: E402,F401  (runs the frame tests here too)

CANARIES = (fixture.CANARY_ID.encode(), b'CANARY_3916')


def make_series(folder, edit=None):
    """Fabricated 90-slice series; edit(index, dataset) may change each file before saving."""
    fixture.make(folder)
    files = sorted((folder / 'dicom').iterdir())
    if edit:
        for i, path in enumerate(files):
            ds = pydicom.dcmread(path)
            if edit(i, ds) is False:
                path.unlink()
            else:
                ds.save_as(path, enforce_file_format=True)
    return folder / 'dicom'


def rows_for(folder, **kw):
    return [r[0] for r in intake.catalog(folder, **kw)]


class IntakePolicy(unittest.TestCase):
    """Decision 11 (own-data product): missing declarations are notes; real geometry faults hold."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_clean_series_is_eligible(self):
        rows = rows_for(make_series(self.tmp))
        self.assertEqual(len(rows), 1)
        self.assertIn('token', rows[0])
        self.assertEqual(rows[0]['slices'], 90)

    def test_missing_declarations_are_notes_not_holds(self):
        def strip(i, ds):
            del ds.BurnedInAnnotation
            if 'PatientAge' in ds:
                del ds.PatientAge
        row = rows_for(make_series(self.tmp, strip))[0]
        self.assertIn('token', row)
        self.assertIn('burned-in text not declared', row['notes'])
        self.assertIn('age not recorded', row['notes'])

    def test_minor_held_unless_allowed(self):
        def child(i, ds):
            ds.PatientAge = '010Y'
        folder = make_series(self.tmp, child)
        self.assertIn('under 18', rows_for(folder)[0]['held'])
        row = rows_for(folder, allow_minor=True)[0]
        self.assertIn('token', row)
        self.assertIn('recorded age under 18', row['notes'])

    def test_float_noise_in_orientation_accepted(self):
        def noise(i, ds):
            ds.ImageOrientationPatient = [1, 2e-6, 0, -2e-6, 1, 0]
        self.assertIn('token', rows_for(make_series(self.tmp, noise))[0])

    def test_tilted_series_held(self):
        c, s = np.cos(np.radians(10)), np.sin(np.radians(10))

        def tilt(i, ds):
            ds.ImageOrientationPatient = [1, 0, 0, 0, c, s]
        self.assertIn('held', rows_for(make_series(self.tmp, tilt))[0])

    def test_missing_slice_held(self):
        self.assertIn('gap', rows_for(make_series(self.tmp, lambda i, ds: False if i == 40 else None))[0]['held'])

    def test_compressed_series_held_with_plain_reason(self):
        from pydicom.uid import RLELossless

        def rle(i, ds):
            ds.compress(RLELossless)
        self.assertIn('compressed', rows_for(make_series(self.tmp, rle))[0]['held'])

    def test_unrelated_files_are_skipped(self):
        folder = make_series(self.tmp)
        (folder / 'broken.dcm').write_bytes(b'not really dicom')
        (folder / 'sub').mkdir()
        (folder / 'sub' / 'README.TXT').write_text('viewer software notes')
        self.assertIn('token', rows_for(folder)[0])

    def test_no_ct_in_folder(self):
        (self.tmp / 'empty').mkdir()
        (self.tmp / 'empty' / 'note.txt').write_text('not dicom')
        with self.assertRaises(intake.Held):
            intake.catalog(self.tmp / 'empty')

    def test_import_is_byte_checked_and_keeps_no_identifiers(self):
        folder = make_series(self.tmp)
        token = rows_for(folder)[0]['token']
        run = self.tmp / 'run'
        run.mkdir()
        intake.ingest(folder, run, token)
        info = json.loads((run / '01-import' / 'import.json').read_text())
        self.assertEqual(info['shape_zyx'][0], 90)
        for path in (run / '01-import').iterdir():
            data = path.read_bytes()
            self.assertFalse(any(c in data for c in CANARIES), path.name)
        # A changed file after listing must stop the import.
        victim = sorted(folder.iterdir())[3]
        ds = pydicom.dcmread(victim)
        ds.SliceThickness = 9.0
        ds.save_as(victim, enforce_file_format=True)
        run2 = self.tmp / 'run2'
        run2.mkdir()
        with self.assertRaises(intake.Held):
            intake.ingest(folder, run2, token)


class Surfaces(unittest.TestCase):

    def test_thick_slices_are_interpolated_smoothly(self):
        # A tube tilted 30 degrees through 5 mm slices: radius error must stay small.
        sz, sx = 5.0, 0.8
        z, y, x = np.mgrid[0:40, 0:120, 0:120].astype(float)
        zc, yc, xc = z * sz, y * sx, x * sx
        axis = np.array([np.sin(np.radians(30)), 0, np.cos(np.radians(30))])
        p = np.stack([xc - 48, yc - 48, zc - 100], -1)
        d = np.linalg.norm(np.cross(p, axis), axis=-1)
        mask = d < 12
        up, k = anatomy_run.shape_upsample(mask, (sz, sx, sx))
        self.assertGreater(k, 1)
        self.assertEqual(up.shape[0], (mask.shape[0] - 1) * k + 1)
        self.assertAlmostEqual(up.mean() / mask.mean(), 1, delta=0.08)

    def test_edge_touching_voxels_still_mesh(self):
        # Random voxels touch along edges and corners, which gives non-manifold triangles
        # (the strict check says 'orientation'). The structure must still mesh, closed.
        from label_surface import surface
        r = np.random.default_rng(0)
        mask = np.zeros((16, 16, 16), bool)
        mask[2:14, 2:14, 2:14] = r.random((12, 12, 12)) < 0.55
        with self.assertRaises(ValueError):
            surface(mask, np.eye(4))
        v, f, flags = anatomy_run.mesh_structure(mask, np.eye(4))
        self.assertGreater(len(f), 100)
        self.assertTrue('repaired' in flags or 'dropped' in flags)

    def test_body_outline_keeps_limbs_and_drops_table(self):
        hu = np.full((30, 100, 120), -1000.0)
        hu[:, 30:60, 20:50] = 40     # left leg
        hu[:, 30:60, 70:100] = 40    # right leg
        hu[:, 85:90, 5:115] = 600    # scanner table: dense plastic and metal
        hu[:, 70:80, 10:110] = 20    # positioning cushion: soft-tissue density, nothing inside
        labels = np.zeros(hu.shape, np.uint8)
        labels[:, 40:50, 30:40] = 5   # muscle in the left leg
        labels[:, 40:50, 80:90] = 6   # muscle in the right leg
        body = anatomy_run.body_outline(hu, (2.0, 2.0, 2.0), labels)
        self.assertTrue(body[:, 45, 35].all() and body[:, 45, 85].all())
        self.assertFalse(body[:, 87, 60].any())
        self.assertFalse(body[:, 75, 60].any())


class Naming(unittest.TestCase):

    def test_mac_results_avoid_icloud_documents(self):
        with mock.patch.object(studio, 'DARWIN', True):
            self.assertEqual(studio.default_out(), Path.home() / 'Anatomical Studio')

    def test_mac_dialog_flow(self):
        sys.path.insert(0, str(APP / 'mac'))
        import dialogs
        answers = iter(['Test', 'Open viewer'])
        opened = []
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / 'out'
            (out / 'Demo-1').mkdir(parents=True)
            (out / 'Demo-1' / 'Demo viewer.html').write_text('x')
            with mock.patch.object(dialogs, 'dialog', lambda *a: next(answers)), \
                    mock.patch.object(studio, 'main', lambda argv: out / 'Demo-1') as _, \
                    mock.patch.object(dialogs.subprocess, 'run', lambda cmd, **k: opened.append(cmd)):
                dialogs.main()
        self.assertEqual(opened[0][0], '/usr/bin/open')
        self.assertTrue(str(opened[0][1]).endswith('Demo viewer.html'))

    def test_case_info_validates(self):
        with tempfile.TemporaryDirectory() as d:
            run = Path(d) / 'run'
            run.mkdir()
            for name, ok in (('Knee_2026', True), ('../etc', False), ('a b', False), ('', False)):
                (run / 'case.json').write_text(json.dumps(dict(name=name, kind='local', source='')))
                if ok:
                    self.assertEqual(pal.case_info(run)['name'], name)
                else:
                    with self.assertRaises(ValueError):
                        pal.case_info(run)

    def test_cli_rejects_bad_names(self):
        self.assertIsNone(studio.NAME.fullmatch('my scan'))
        self.assertIsNotNone(studio.NAME.fullmatch('Chest-2026'))


class Isolation(unittest.TestCase):

    @unittest.skipUnless(sys.platform.startswith('linux') and
                         {n for _, n in __import__('socket').if_nameindex()} - {'lo'}, 'host has no network')
    def test_worker_refuses_with_network(self):
        with self.assertRaises(RuntimeError):
            worker.check_network()

    @unittest.skipUnless(studio.isolation() in ('bubblewrap', 'sandbox-exec'), 'no write-confining sandbox')
    def test_sandbox_blocks_network_and_outside_writes(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d) / 'work'
            work.mkdir()
            outside = Path(d) / 'outside.txt'
            code = ('import socket,sys,pathlib\n'
                    'sys.path.insert(0, %r)\nimport worker\nworker.check_network()\n'
                    'pathlib.Path(%r).write_text("x")\n') % (str(APP / 'studio'), str(work / 'ok.txt'))
            ok = subprocess.run(studio.boxed([sys.executable, '-I', '-c', code], work), capture_output=True)
            self.assertEqual(ok.returncode, 0, ok.stderr[-400:])
            bad = subprocess.run(studio.boxed([sys.executable, '-I', '-c',
                                               'open(%r, "w").write("x")' % str(outside)], work), capture_output=True)
            self.assertNotEqual(bad.returncode, 0)
            self.assertFalse(outside.exists())


@unittest.skipUnless(studio.isolation() in ('bubblewrap', 'sandbox-exec'), 'no sandbox available')
class EndToEnd(unittest.TestCase):
    """Fabricated scan through list, import, segment (truth engine), surfaces and viewer."""

    def test_demo_viewer_only(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            env = dict(os.environ, STUDIO_HOME=str(d / 'home'))
            done = subprocess.run([sys.executable, '-I', '-B', str(APP / 'studio' / 'studio.py'), 'demo',
                                   '--engine', 'truth', '--no-blender', '--out', str(d / 'out'), '--threads', '2'],
                                  env=env, capture_output=True, text=True, timeout=900)
            self.assertEqual(done.returncode, 0, done.stdout[-800:] + done.stderr[-800:])
            (result,) = (d / 'out').iterdir()
            report = json.loads((result / 'report.json').read_text())
            self.assertEqual(report['structures'], 3)
            self.assertEqual(report['failed_surfaces'], [])
            page = (result / 'Demo viewer.html').read_bytes()
            self.assertIn(b"connect-src 'none'", page)
            for path in result.rglob('*'):
                if path.is_file():
                    self.assertEqual(path.stat().st_mode & 0o077, 0, path.name)
                    self.assertFalse(any(c in path.read_bytes() for c in CANARIES), path.name)
            self.assertEqual(list((d / 'home' / 'work').iterdir()), [], 'workspace not cleaned up')
            self.assertIn('no Blender scene', done.stdout)

    @unittest.skipUnless(studio.find_blender(None), 'Blender not installed')
    def test_demo_with_blender_scene(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            env = dict(os.environ, STUDIO_HOME=str(d / 'home'))
            done = subprocess.run([sys.executable, '-I', '-B', str(APP / 'studio' / 'studio.py'), 'demo',
                                   '--engine', 'truth', '--out', str(d / 'out'), '--threads', '2'],
                                  env=env, capture_output=True, text=True, timeout=900)
            self.assertEqual(done.returncode, 0, done.stdout[-800:] + done.stderr[-800:])
            (result,) = (d / 'out').iterdir()
            self.assertTrue((result / 'Demo.blend').is_file())
            self.assertIn('Blender scene Demo.blend', done.stdout)
            report = json.loads((result / 'report.json').read_text())
            self.assertEqual(report['scene']['status'], 'ok')
            self.assertLess(report['scene']['checks']['max_vertex_displacement_mm'], 0.01)


if __name__ == '__main__':
    unittest.main()
