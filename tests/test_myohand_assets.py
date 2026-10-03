"""Dependency-free checks; remote rendering is validated separately on HF."""
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import render_myohand_review as review


class MyoHandAssetTests(unittest.TestCase):
    def fake_download(self, url, timeout):
        if url.endswith('myohand_assets.xml'):
            return io.BytesIO(b'<mujocoinclude><asset><mesh file="../myo_sim/meshes/test.stl"/></asset></mujocoinclude>')
        if url.endswith('.xml'):
            return io.BytesIO(b'<mujoco/>')
        return io.BytesIO(b'fixture')

    def test_pinned_paths_and_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(review.urllib.request, 'urlopen', side_effect=self.fake_download) as request:
                root, pose, hashes = review.download_assets(Path(directory))
                self.assertEqual(root.name, 'myo_sim')
                self.assertEqual(root.parent.name, review.MODEL_REVISION)
                self.assertTrue((root/'meshes/test.stl').exists())
                self.assertTrue((root/'LICENSE').exists())
                self.assertTrue(pose.exists())
                self.assertIn('myosuite:myohand_pose.xml', hashes)
                self.assertTrue(all(len(value) == 64 for value in hashes.values()))
                for call in request.call_args_list:
                    url = call.args[0]
                    self.assertTrue(review.MODEL_REVISION in url or review.SUITE_REVISION in url)
                calls = request.call_count
                _, _, repeated = review.download_assets(Path(directory))
                self.assertEqual(request.call_count, calls)
                self.assertEqual(hashes, repeated)

    def test_unexpected_asset_path_fails(self):
        def download(url, timeout):
            if url.endswith('myohand_assets.xml'):
                return io.BytesIO(b'<mujoco><asset><mesh file="unexpected.stl"/></asset></mujoco>')
            return self.fake_download(url, timeout)
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(review.urllib.request, 'urlopen', side_effect=download):
                with self.assertRaisesRegex(ValueError, 'Unexpected upstream asset path'):
                    review.download_assets(Path(directory))


if __name__ == '__main__':
    unittest.main()
