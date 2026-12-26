import json
import math
from pathlib import Path
import unittest

from chopstick.pose_model import PoseModel, TIP_SITES, quat_rotate
from chopstick.pose_scene import DISCLAIMER, ROD_NAMES, SCENE_FORMAT, normalize_scene, scene_digest
from scripts.render_myohand_review import MODEL_REVISION, SUITE_REVISION


ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "artifacts/stage1/concept-input"
REFERENCE = ROOT / "artifacts/stage1/myohand-contact/metadata.json"


@unittest.skipUnless((INPUT / "myohand_body.xml").exists() and REFERENCE.exists(),
                     "pinned local MyoHand review inputs are unavailable")
class PoseModelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = PoseModel(INPUT / "myohand_body.xml", INPUT / "myohand_assets.xml",
                              SUITE_REVISION, MODEL_REVISION)
        cls.reference = json.loads(REFERENCE.read_text())

    def test_model_counts_and_joint_addresses(self):
        self.assertEqual(len(self.model.joints), 23)
        self.assertEqual([j["address"] for j in self.model.joints], list(range(23)))
        self.assertEqual(len(self.model.geoms), self.reference["hand_contact_geoms"])
        self.assertEqual({s["name"] for s in self.model.sites}, set(TIP_SITES))

    def test_forward_kinematics_matches_mujoco_reference_poses(self):
        for pose in self.reference["poses"]:
            with self.subTest(pose=pose["name"]):
                result = self.model.forward(pose["qpos"])
                for name in TIP_SITES:
                    actual = result["sites"][name]["position"]
                    expected = pose["fingertip_positions"][name]
                    error = math.dist(actual, expected)
                    self.assertLess(error, 2e-6,
                                    f"{pose['name']} {name}: error={error}, actual={actual}, expected={expected}")

    def test_joint_range_validation_does_not_silently_clamp(self):
        qpos = self.model.nominal_qpos
        qpos[9] = self.model.joints[9]["range"][0] - 0.01
        with self.assertRaisesRegex(ValueError, "outside joint ranges"):
            self.model.validate_qpos(qpos)
        self.assertEqual(self.model.validate_qpos(qpos, enforce_ranges=False), qpos)

    def test_quaternion_rotation_preserves_length(self):
        rotated = quat_rotate((0.5, 0.5, 0.5, 0.5), (1.0, 2.0, 3.0))
        self.assertAlmostEqual(math.sqrt(sum(v * v for v in rotated)), math.sqrt(14.0))


class PoseSceneTest(unittest.TestCase):
    def valid_scene(self):
        return {
            "format": SCENE_FORMAT,
            "obj_name": "shape_0.obj",
            "obj_sha256": "a" * 64,
            "qpos": [0.0] * 23,
            "rods": [
                {"name": ROD_NAMES[0], "position": [0.0, 0.0, 1.0],
                 "quat_wxyz": [1.0, 0.0, 0.0, 0.0]},
                {"name": ROD_NAMES[1], "position": [0.0, 0.01, 1.0],
                 "quat_wxyz": [2.0, 0.0, 0.0, 0.0]},
            ],
            "render": {"frames": 120, "fps": 30, "width": 800, "height": 800},
        }

    def test_roundtrip_normalizes_quaternion_and_defaults(self):
        scene = normalize_scene(self.valid_scene())
        self.assertEqual(scene["disclaimer"], DISCLAIMER)
        self.assertEqual(scene["rods"][1]["quat_wxyz"], [1.0, 0.0, 0.0, 0.0])
        self.assertIsNone(scene["render"]["camera_distance"])
        self.assertEqual(scene_digest(scene), scene_digest(normalize_scene(scene)))

    def test_rejects_wrong_obj_hash(self):
        with self.assertRaisesRegex(ValueError, "OBJ hash"):
            normalize_scene(self.valid_scene(), expected_obj_sha256="b" * 64)

    def test_rejects_outside_joint_range_when_ranges_are_supplied(self):
        scene = self.valid_scene()
        scene["qpos"][0] = 2.0
        ranges = [[-1.5708, 1.5708]] + [[-100.0, 100.0]] * 22
        with self.assertRaisesRegex(ValueError, "outside joint ranges"):
            normalize_scene(scene, joint_ranges=ranges)

    def test_rejects_odd_video_dimensions(self):
        scene = self.valid_scene()
        scene["render"]["width"] = 801
        with self.assertRaisesRegex(ValueError, "must be even"):
            normalize_scene(scene)


if __name__ == "__main__":
    unittest.main()
