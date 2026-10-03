import math
from collections import Counter
import unittest
from chopstick.geometry import Geometry, TrimmedPreview, BASELINE_A, BASELINE_B, ERGONOMIC_REFERENCE_A


class GeometryTests(unittest.TestCase):
    def test_endpoints_and_monotonicity(self):
        for alpha in (0., .25, .5, .75, 1.):
            g = Geometry(alpha=alpha)
            self.assertAlmostEqual(g.radius(0), .003)
            self.assertAlmostEqual(g.radius(1), .002)
            values = [g.radius(i/100) for i in range(101)]
            self.assertTrue(all(a >= b for a,b in zip(values, values[1:])))

    def test_linear_and_cylinder(self):
        self.assertAlmostEqual(ERGONOMIC_REFERENCE_A.radius(.5), .0025)
        self.assertAlmostEqual(BASELINE_B.volume(), math.pi*.004**2*.260)
        self.assertAlmostEqual(ERGONOMIC_REFERENCE_A.volume(), math.pi*.240/3*(.003**2+.003*.002+.002**2))

    def test_adopted_baseline_exactly_matches_cut(self):
        cut = TrimmedPreview(ERGONOMIC_REFERENCE_A, .25)
        self.assertEqual(BASELINE_A.length, .180)
        self.assertAlmostEqual(BASELINE_A.tip_diameter, .0045)
        for i in range(101):
            self.assertAlmostEqual(BASELINE_A.radius(i/100), cut.radius(i/100))
        self.assertAlmostEqual(BASELINE_A.volume(), cut.volume())

    def test_invalid(self):
        for kwargs in ({'alpha': float('nan')}, {'length': .3},
                       {'handle_diameter': .004, 'tip_diameter': .008}):
            with self.assertRaises(ValueError):
                Geometry(**kwargs)
        with self.assertRaises(ValueError):
            BASELINE_A.radius(-.1)

    def test_literal_tip_cut(self):
        for alpha in (0., .5, 1.):
            original = Geometry(alpha=alpha)
            for removed in (.20, .25):
                cut = TrimmedPreview(original, removed)
                self.assertAlmostEqual(cut.length, .240*(1-removed))
                self.assertAlmostEqual(cut.tip_diameter, 2*original.radius(1-removed))
                for u in (0., .2, .5, 1.):
                    self.assertAlmostEqual(cut.radius(u), original.radius(u*(1-removed)))
                self.assertLess(cut.volume(), original.volume())
                # Independent midpoint quadrature checks the analytic cut volume.
                n = 2000
                quadrature = math.pi*cut.length/n*sum(cut.radius((i+.5)/n)**2 for i in range(n))
                self.assertAlmostEqual(cut.volume(), quadrature, delta=cut.volume()*1e-6)
        self.assertAlmostEqual(TrimmedPreview(ERGONOMIC_REFERENCE_A, .20).tip_diameter, .0044)
        self.assertAlmostEqual(TrimmedPreview(ERGONOMIC_REFERENCE_A, .25).tip_diameter, .0045)
        with self.assertRaises(ValueError):
            TrimmedPreview(BASELINE_A, 1.)

    def test_closed_oriented_mesh(self):
        vertices, faces = BASELINE_A.mesh(8, 12)
        edges = Counter()
        directed = Counter()
        for face in faces:
            for a,b in zip(face, face[1:]+face[:1]):
                edges[tuple(sorted((a,b)))] += 1
                directed[(a,b)] += 1
        self.assertTrue(all(v == 2 for v in edges.values()))
        self.assertTrue(all(directed[(b,a)] == n for (a,b),n in directed.items()))
        self.assertEqual(len(vertices)-len(edges)+len(faces), 2)


if __name__ == '__main__':
    unittest.main()
