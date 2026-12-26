import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
import urllib.parse
import zipfile

from chopstick.pose_export import build_export, SCRIPT_FILES
from scripts.pose_editor_server import ROOT, PoseRepository, create_server


@unittest.skipUnless((ROOT / "artifacts/stage1/concept-input/myohand_body.xml").exists(),
                     "local MyoHand editor inputs are unavailable")
class PoseRepositoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repository = PoseRepository(ROOT)

    def test_initial_scene_recovers_previous_video_placement(self):
        scene = self.repository.initial_scene
        self.assertEqual(scene["obj_name"], "wide_shape_0.obj")
        self.assertEqual(len(scene["qpos"]), 23)
        self.assertEqual([rod["name"] for rod in scene["rods"]],
                         ["concept_chopstick_a", "concept_chopstick_b"])
        metadata_path = ROOT / "artifacts/stage1/wide-concept-final-metadata.json"
        if metadata_path.exists():
            metadata = json.loads(metadata_path.read_text())
            expected = metadata["poses"][0]["placement"]["bodies"]
            for rod in scene["rods"]:
                self.assertEqual(rod["position"], expected[rod["name"]]["position"])
                self.assertEqual(rod["quat_wxyz"], expected[rod["name"]]["quat_wxyz"])

    def test_export_bundle_is_self_contained_and_explicit(self):
        scene = dict(self.repository.initial_scene)
        scene["rods"] = [dict(rod) for rod in scene["rods"]]
        scene["rods"][0]["position"] = list(scene["rods"][0]["position"])
        scene["rods"][0]["position"][0] += 0.001
        obj = self.repository.objects[scene["obj_name"]]
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "export"
            result = build_export(scene, obj["path"], output, ROOT,
                                  joint_ranges=[j["range"] for j in self.repository.model.joints])
            self.assertTrue(result["bundle"].is_file())
            exported_scene = json.loads(result["scene"].read_text())
            self.assertAlmostEqual(exported_scene["rods"][0]["position"][0],
                                   scene["rods"][0]["position"][0])
            self.assertEqual(exported_scene["obj_sha256"], obj["sha256"])
            run_sh = (output / "run.sh").read_text()
            self.assertIn("env -u HF_TOKEN bash scripts/launch_pose_scene.sh", run_sh)
            self.assertIn("source job.env", run_sh)
            with zipfile.ZipFile(result["bundle"]) as bundle:
                names = set(bundle.namelist())
                expected = {"scene.json", "job.env", "run.sh", "README.md", scene["obj_name"],
                            *SCRIPT_FILES}
                self.assertTrue(expected.issubset(names), expected - names)
                zipped_scene = json.loads(bundle.read("scene.json"))
                self.assertEqual(zipped_scene, exported_scene)
                self.assertEqual(bundle.read(scene["obj_name"]), obj["path"].read_bytes())


@unittest.skipUnless((ROOT / "artifacts/stage1/concept-input/myohand_body.xml").exists(),
                     "local MyoHand editor inputs are unavailable")
class PoseEditorHTTPTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = create_server(port=0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.port = cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        request_headers = dict(headers or {})
        payload = None
        if body is not None:
            payload = json.dumps(body)
            request_headers["Content-Type"] = "application/json"
        connection.request(method, path, body=payload, headers=request_headers)
        response = connection.getresponse()
        data = response.read()
        result = (response.status, dict(response.getheaders()), data)
        connection.close()
        return result

    def test_model_and_static_editor(self):
        status, _, data = self.request("GET", "/api/model")
        self.assertEqual(status, 200)
        model = json.loads(data)
        self.assertEqual(len(model["joints"]), 23)
        self.assertTrue(model["objects"])
        self.assertEqual(model["initial_scene"]["format"], "chopstick-pose-scene/v1")
        status, headers, data = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"Chopstick Pose Editor", data)
        self.assertIn("default-src 'self'", headers["Content-Security-Policy"])
        status, _, data = self.request("GET", "/app.js")
        self.assertEqual(status, 200)
        self.assertIn(b"TransformControls", data)

    def test_pose_endpoint_and_range_error(self):
        model = self.server.RequestHandlerClass.repository.model_payload()
        status, _, data = self.request("POST", "/api/pose", {"qpos": model["nominal_qpos"]})
        self.assertEqual(status, 200)
        pose = json.loads(data)
        self.assertIn("IFtip", pose["sites"])
        self.assertEqual(len(pose["geoms"]), len(model["geoms"]))
        invalid = list(model["nominal_qpos"])
        invalid[9] = -0.1
        status, _, data = self.request("POST", "/api/pose", {"qpos": invalid})
        self.assertEqual(status, 400)
        self.assertIn("outside joint ranges", json.loads(data)["error"])

    def test_vendor_and_download_traversal(self):
        three = ROOT / "editor/node_modules/three/build/three.module.js"
        if three.exists():
            status, _, data = self.request("GET", "/vendor/three.module.js")
            self.assertEqual(status, 200)
            self.assertEqual(data, three.read_bytes())
        status, _, _ = self.request("GET", "/api/download?path=../CURRENT.md")
        self.assertEqual(status, 404)

    def test_export_endpoint_and_copy_paste_command(self):
        handler = self.server.RequestHandlerClass
        repository = handler.repository
        original_repository_root = repository.export_root
        original_handler_root = handler.export_root
        with tempfile.TemporaryDirectory() as temporary:
            repository.export_root = Path(temporary)
            handler.export_root = Path(temporary)
            try:
                scene = repository.model_payload()["initial_scene"]
                status, _, data = self.request("POST", "/api/export", {"scene": scene})
                self.assertEqual(status, 200, data)
                result = json.loads(data)
                self.assertIn(str(temporary), result["run_command"])
                self.assertIn("bash run.sh", result["run_command"])
                relative = urllib.parse.parse_qs(
                    urllib.parse.urlsplit(result["bundle_url"]).query)["path"][0]
                self.assertTrue((Path(temporary) / relative).is_file())
                status, _, data = self.request("GET", result["bundle_url"])
                self.assertEqual(status, 200)
                self.assertTrue(data.startswith(b"PK"))
            finally:
                repository.export_root = original_repository_root
                handler.export_root = original_handler_root

    def test_non_local_host_is_rejected(self):
        status, _, _ = self.request("GET", "/api/model", headers={"Host": "example.com"})
        self.assertEqual(status, 403)


if __name__ == "__main__":
    unittest.main()
