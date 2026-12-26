import unittest
from dataclasses import replace

from chopstick import proxy


@unittest.skipIf(proxy.torch is None, "PyTorch is only installed in remote jobs")
class ProxyTests(unittest.TestCase):
    def test_normalized_round_trip_and_bounds(self):
        torch = proxy.torch
        rows = torch.tensor([
            [0.180, 0.006, 0.0045, 0.5],
            [0.240, 0.006, 0.004, 0.5],
            [0.260, 0.008, 0.008, 0.5],
            [0.280, 0.010, 0.002, 1.0],
        ])
        encoded = proxy.encode_normalized(rows)
        decoded = proxy.decode_normalized(encoded)
        self.assertTrue(torch.allclose(rows, decoded, atol=1e-6))
        self.assertTrue(bool((decoded[:, 2] <= decoded[:, 1]).all()))

    def test_conditions_are_reproducible(self):
        torch = proxy.torch
        first = proxy.make_conditions(3, seed=17)
        second = proxy.make_conditions(3, seed=17)
        self.assertEqual(first["radius"].shape, (12,))
        self.assertTrue(torch.equal(first["radius"], second["radius"]))
        self.assertEqual(set(first["class_id"].tolist()), {0, 1, 2, 3})

    def test_evaluation_is_finite_and_chunk_independent(self):
        torch = proxy.torch
        config = replace(proxy.ProxyConfig(), quadrature=8, lift_duration=0.02, dt=0.005)
        conditions = proxy.make_conditions(2, seed=23)
        parameters = proxy.decode_normalized(torch.tensor([
            [0.0, 0.0, 0.0, 0.0],
            [0.5, 0.5, 0.5, 0.5],
            [1.0, 1.0, 1.0, 1.0],
            [0.2, 0.8, 0.4, 0.7],
        ]))
        whole = proxy.evaluate(parameters, conditions, config, chunk_size=4)
        chunked = proxy.evaluate(parameters, conditions, config, chunk_size=2)
        for key in whole:
            self.assertTrue(bool(torch.isfinite(whole[key]).all()), key)
            self.assertTrue(torch.allclose(whole[key], chunked[key], atol=1e-6), key)
        self.assertEqual(whole["score"].shape, (4,))


if __name__ == "__main__":
    unittest.main()
