import math
import unittest
from dataclasses import replace

from chopstick import wide_proxy


class WideGeometryTests(unittest.TestCase):
    def test_curved_bulged_mesh(self):
        straight = (0.180, 0.008, 0.006, 0.5, 0.0, 0.70, 0.0, 1.0)
        curved = (0.180, 0.008, 0.006, 0.5, 0.8, 0.90, 0.8, 1.7)
        self.assertEqual(wide_proxy.centerline_at(straight, 1.0)[1], 0.0)
        self.assertNotEqual(wide_proxy.centerline_at(curved, 1.0)[1], 0.0)
        self.assertGreater(wide_proxy.radius_at(curved, 0.9),
                           wide_proxy.radius_at(straight, 0.9))
        vertices, faces = wide_proxy.mesh(curved, axial=8, radial=12)
        self.assertEqual(len(vertices), 9 * 12 + 2)
        self.assertTrue(all(math.isfinite(v) for vertex in vertices for v in vertex))
        self.assertTrue(faces)

    def test_short_fat_and_tip_larger_than_handle_are_representable(self):
        row = (0.080, 0.024, 0.024, 1.0, 1.0, 0.98, -1.0, 4.0)
        vertices, _ = wide_proxy.mesh(row, axial=2, radial=6)
        self.assertTrue(all(math.isfinite(v) for vertex in vertices for v in vertex))


@unittest.skipIf(wide_proxy.torch is None, "PyTorch is only installed in remote jobs")
class WideProxyTests(unittest.TestCase):
    def test_normalized_round_trip(self):
        torch = wide_proxy.torch
        rows = torch.tensor([
            [0.080, 0.004, 0.002, 0.0, 0.0, 0.45, -1.0, 0.25],
            [0.180, 0.006, 0.0045, 0.5, 0.0, 0.70, 0.0, 1.0],
            [0.320, 0.024, 0.024, 1.0, 1.0, 0.98, 1.0, 4.0],
            [0.140, 0.010, 0.020, 0.5, 0.8, 0.90, 0.65, 1.7],
        ])
        decoded = wide_proxy.decode_normalized(wide_proxy.encode_normalized(rows))
        self.assertTrue(torch.allclose(rows, decoded, atol=2e-5))

    def test_evaluation_is_finite_and_chunk_independent(self):
        torch = wide_proxy.torch
        config = replace(wide_proxy.ProxyConfig(), quadrature=8,
                         lift_duration=0.02, dt=0.005)
        conditions = wide_proxy.make_conditions(2, seed=31)
        parameters = wide_proxy.decode_normalized(torch.tensor([
            [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
            [0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5],
            [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0],
            [0.2, 0.8, 0.9, 0.4, 0.7, 0.8, 0.9, 0.7],
        ]))
        whole = wide_proxy.evaluate(parameters, conditions, config, chunk_size=4)
        chunked = wide_proxy.evaluate(parameters, conditions, config, chunk_size=2)
        for key in whole:
            self.assertTrue(bool(torch.isfinite(whole[key]).all()), key)
            self.assertTrue(torch.allclose(whole[key], chunked[key], atol=1e-5), key)
        self.assertEqual(whole["score"].shape, (4,))


if __name__ == "__main__":
    unittest.main()
