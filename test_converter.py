import shutil
import tempfile
import unittest
from pathlib import Path

from su2_to_tecplot import convert

SAMPLE = Path(__file__).parent / "examples" / "mixed2d.su2"
MIXED = """NDIME=3
NPOIN=8
0 0 0
1 0 0
1 1 0
0 1 0
0 0 1
1 0 1
1 1 1
0 1 1
NELEM=4
13 0 1 2 4 5 6
10 0 1 2 4
14 0 1 2 3 6
12 0 1 2 3 4 5 6 7
NMARK=1
MARKER_TAG=wing
MARKER_ELEMS=2
5 2 4 6
9 0 1 2 3
"""


class TestConverter(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source = Path(folder.name) / "input mesh.su2"
        self.output = self.source.with_suffix(".dat")

    def run_mesh(self, data):
        self.source.write_text(data, encoding="utf-8")
        convert(self.source, self.output)
        return self.output.read_text().split("ZONE ")[1:]

    def test_interleaved(self):
        zones = self.run_mesh(SAMPLE.read_text())
        self.assertEqual(len(zones), 4)
        self.assertEqual(zones[0].splitlines()[1:],
                         ["1 0", "2 0", "1 1", "2 1", "1 2 4", "1 4 3"])
        self.assertIn('T="wall"', zones[2])
        self.assertIn("FELINESEG", zones[3])
        self.assertEqual(zones[3].splitlines()[-1], "3 1")

    def test_mixed_volume_and_boundary(self):
        zones = self.run_mesh(MIXED)
        self.assertEqual(len(zones), 6)
        self.assertEqual([z.splitlines()[-1] for z in zones], [
            "1 2 3 3 4 5 6 6", "1 2 3 4", "1 2 3 4 5 5 5 5",
            "1 2 3 4 5 6 7 8", "1 2 3", "1 2 3 4"])
        self.assertIn('T="wing / Triangles"', zones[4])
        self.assertIn('T="wing / Quadrilaterals"', zones[5])

    def test_invalid(self):
        for data in (MIXED[:-6], MIXED.replace("13 0", "13 -1"),
                     MIXED.replace("13 0", "13 8"), MIXED.replace("13 0", "42 0"),
                     MIXED.replace("0 0 0", "nan 0 0"),
                     MIXED.replace("0 0 0", "0 0 0 7"), MIXED + "NZONE=2"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.run_mesh(data)
            self.assertFalse(self.output.exists())

    def test_protect_output(self):
        self.output.write_text("keep")
        with self.assertRaises(FileExistsError):
            convert(SAMPLE, self.output)
        with self.assertRaises(ValueError):
            convert(self.output, self.output, force=True)
        self.assertEqual(self.output.read_text(), "keep")

    def test_missing_preplot(self):
        with self.assertRaisesRegex(ValueError, "Preplot"):
            convert(SAMPLE, self.output.with_suffix(".plt"), preplot="missing-preplot-xyz")

    @unittest.skipUnless(shutil.which("preplot"), "optional Tecplot executable")
    def test_preplot(self):
        for source in [SAMPLE, self.source]:
            self.source.write_text(MIXED)
            plt = self.output.with_suffix(".plt")
            convert(source, plt, force=True)
            self.assertEqual(plt.read_bytes()[:5], b"#!TDV")
