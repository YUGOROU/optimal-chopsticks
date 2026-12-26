#!/usr/bin/env python3
"""Local-only MyoHand/OBJ pose editor server (Python standard library)."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import http.server
import json
import mimetypes
from pathlib import Path
import shlex
import shutil
import sys
import threading
import urllib.parse
import urllib.request
import webbrowser

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chopstick.pose_export import build_export
from chopstick.pose_model import (PoseModel, add, cross, normalize, quat_rotate,
                                  rotation_between, scale, subtract)
from chopstick.pose_scene import normalize_scene, scene_digest
from scripts.render_myohand_review import MODEL_REVISION, MODEL_URL, SUITE_REVISION


ROOT = Path(__file__).resolve().parents[1]
EDITOR_DIR = ROOT / "editor"
STAGE1 = ROOT / "artifacts/stage1"
CACHE = STAGE1 / "pose-editor-cache" / MODEL_REVISION / "myo_sim"
EXPORT_ROOT = STAGE1 / "pose-editor-exports"
CONCEPT_INPUT = STAGE1 / "concept-input"
REFERENCE_METADATA = STAGE1 / "myohand-contact/metadata.json"
FINAL_VIDEO_METADATA = STAGE1 / "wide-concept-final-metadata.json"
WIDE_RUN = STAGE1 / "wide-proxy-gpu-d7362ce38a9f75aa-20261226-105714"
NARROW_RUN = STAGE1 / "proxy-gpu-bb4d0337933ec2a3-20261226-070004"
MAX_JSON_BYTES = 2_000_000


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _obj_sort_key(path: Path) -> tuple[str, int, str]:
    digits = "".join(character for character in path.stem if character.isdigit())
    return path.stem, int(digits or 0), path.name


class PoseRepository:
    def __init__(self, root: Path = ROOT):
        self.root = Path(root)
        self.stage1 = self.root / "artifacts/stage1"
        self.cache = self.stage1 / "pose-editor-cache" / MODEL_REVISION / "myo_sim"
        self.export_root = self.stage1 / "pose-editor-exports"
        self.concept_input = self.stage1 / "concept-input"
        self.reference_metadata = self.stage1 / "myohand-contact/metadata.json"
        self.final_video_metadata = self.stage1 / "wide-concept-final-metadata.json"
        self.body_xml, self.assets_xml = self._ensure_model_files()
        self.model = PoseModel(self.body_xml, self.assets_xml, SUITE_REVISION, MODEL_REVISION)
        self.objects = self._discover_objects()
        if not self.objects:
            raise RuntimeError("No review OBJ files found under artifacts/stage1")
        self.initial_scene = self._make_initial_scene()

    def _ensure_model_files(self) -> tuple[Path, Path]:
        required = {
            "hand/assets/myohand_body.xml": "myohand_body.xml",
            "hand/assets/myohand_assets.xml": "myohand_assets.xml",
            "hand/myohand.xml": "myohand.xml",
            "scene/myosuite_scene.xml": "myosuite_scene.xml",
        }
        reference_hashes = {}
        if self.reference_metadata.exists():
            reference_hashes = json.loads(self.reference_metadata.read_text()).get("asset_sha256", {})
        for relative, local_name in required.items():
            target = self.cache / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                local = self.concept_input / local_name
                if local.exists():
                    shutil.copyfile(local, target)
                else:
                    with urllib.request.urlopen(MODEL_URL + relative, timeout=120) as response:
                        target.write_bytes(response.read())
            expected = reference_hashes.get(relative)
            if expected and _sha256(target) != expected:
                raise RuntimeError(f"Pinned MyoHand asset hash mismatch: {relative}")
        license_target = self.cache / "LICENSE"
        if not license_target.exists():
            local_license = self.stage1 / "myohand-contact/MYOSIM-LICENSE.txt"
            if local_license.exists():
                shutil.copyfile(local_license, license_target)
            else:
                with urllib.request.urlopen(MODEL_URL + "LICENSE", timeout=120) as response:
                    license_target.write_bytes(response.read())
        return self.cache / "hand/assets/myohand_body.xml", self.cache / "hand/assets/myohand_assets.xml"

    def _discover_objects(self) -> dict[str, dict]:
        objects = {}

        def add_object(name: str, path: Path, source: str):
            if path.is_file():
                objects[name] = {"name": name, "path": path,
                                 "sha256": _sha256(path), "source": source}

        for directory, prefix, label in (
            (self.stage1 / WIDE_RUN.name, "wide", "wide GPU search"),
            (self.stage1 / NARROW_RUN.name, "narrow", "narrow GPU search"),
        ):
            for path in sorted(directory.glob("shape_*.obj"), key=_obj_sort_key):
                add_object(f"{prefix}_{path.name}", path, f"{label}/{path.name}")
        baseline = self.stage1 / "baseline_a_human_v1.obj"
        add_object(baseline.name, baseline, "Baseline A")
        return objects

    def object_info(self) -> list[dict]:
        return [{key: value for key, value in record.items() if key != "path"}
                for record in self.objects.values()]

    def _make_initial_scene(self) -> dict:
        default_name = "wide_shape_0.obj" if "wide_shape_0.obj" in self.objects else next(iter(self.objects))
        obj = self.objects[default_name]
        qpos = self.model.authored_qpos(0.5)
        rods = None
        render = {"frames": 120, "fps": 30, "width": 800, "height": 800,
                  "camera_distance": None}
        if self.final_video_metadata.exists():
            metadata = json.loads(self.final_video_metadata.read_text())
            if metadata.get("obj_sha256") == obj["sha256"] and metadata.get("poses"):
                placement = metadata["poses"][0].get("placement", {})
                rods = [placement.get("bodies", {}).get(name) for name in
                        ("concept_chopstick_a", "concept_chopstick_b")]
                if all(rod and "position" in rod and "quat_wxyz" in rod for rod in rods):
                    rods = [{"name": name, "position": rod["position"],
                             "quat_wxyz": rod["quat_wxyz"]}
                            for name, rod in zip(("concept_chopstick_a", "concept_chopstick_b"), rods)]
                else:
                    rods = None
                for key in ("frames", "fps", "width", "height", "camera_distance"):
                    if key in metadata:
                        render[key] = metadata[key]
        if rods is None:
            rods = self._fallback_rods(qpos, obj["path"])
        scene = {"format": "chopstick-pose-scene/v1", "obj_name": default_name,
                 "obj_sha256": obj["sha256"], "qpos": qpos, "rods": rods,
                 "render": render}
        return normalize_scene(scene, joint_ranges=[j["range"] for j in self.model.joints],
                               expected_obj_sha256=obj["sha256"])

    def _fallback_rods(self, qpos: list[float], obj_path: Path) -> list[dict]:
        pose = self.model.forward(qpos)
        index = pose["sites"]["IFtip"]["position"]
        middle = pose["sites"]["MFtip"]["position"]
        tip_center = scale(add(index, middle), 0.5)
        direction = normalize((1.0, 0.0, 0.1))
        side = normalize(cross(direction, (0.0, 0.0, 1.0)))
        tip_center = add(tip_center, add(scale(direction, 0.025), (0.0, 0.0, 0.005)))
        vertices = [line.split() for line in obj_path.read_text().splitlines() if line.startswith("v ")]
        if not vertices:
            raise ValueError(f"OBJ has no vertices: {obj_path}")
        local_tip = tuple(float(value) for value in vertices[-1][1:4])
        quat = rotation_between(local_tip, direction)
        rods = []
        for name, sign in (("concept_chopstick_a", 1.0), ("concept_chopstick_b", -1.0)):
            target = add(tip_center, scale(side, sign * 0.012 / 2.0))
            position = subtract(target, quat_rotate(quat, local_tip))
            rods.append({"name": name, "position": list(position), "quat_wxyz": list(quat)})
        return rods

    def model_payload(self) -> dict:
        payload = self.model.to_dict()
        payload.update({"objects": self.object_info(), "initial_scene": self.initial_scene,
                        "disclaimer": self.initial_scene["disclaimer"]})
        return payload

    def pose(self, qpos: list[float]) -> dict:
        if not isinstance(qpos, list):
            raise ValueError("qpos must be a list")
        qpos = self.model.validate_qpos(qpos, enforce_ranges=True)
        result = self.model.forward(qpos)
        result["qpos"] = qpos
        return result

    def export(self, scene: dict) -> dict:
        if not isinstance(scene, dict):
            raise ValueError("scene must be a JSON object")
        if scene.get("obj_name") not in self.objects:
            raise ValueError("Unknown obj_name; choose an OBJ from the editor list")
        obj = self.objects[scene["obj_name"]]
        normalized = normalize_scene(scene, joint_ranges=[j["range"] for j in self.model.joints],
                                     expected_obj_sha256=obj["sha256"])
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        base = f"{timestamp}-{scene_digest(normalized)[:12]}"
        self.export_root.mkdir(parents=True, exist_ok=True)
        output_dir = self.export_root / base
        suffix = 1
        while output_dir.exists() or output_dir.with_suffix(".zip").exists():
            output_dir = self.export_root / f"{base}-{suffix}"
            suffix += 1
        result = build_export(normalized, obj["path"], output_dir, self.root,
                              joint_ranges=[j["range"] for j in self.model.joints])
        relative_dir = output_dir.relative_to(self.export_root)
        return {
            "directory": str(relative_dir),
            "scene_url": f"/api/download?path={urllib.parse.quote(str(relative_dir / 'scene.json'))}",
            "bundle_url": f"/api/download?path={urllib.parse.quote(str(result['bundle'].relative_to(self.export_root)))}",
            "scene_sha256": result["scene_sha256"],
            "obj_sha256": result["obj_sha256"],
            "run_command": (
                f"cd {shlex.quote(str(self.export_root))} && "
                f"unzip {shlex.quote(result['bundle'].name)} -d {shlex.quote(output_dir.name)} && "
                f"cd {shlex.quote(output_dir.name)} && bash run.sh"
            ),
        }


class PoseEditorHandler(http.server.BaseHTTPRequestHandler):
    repository: PoseRepository
    editor_dir: Path
    export_root: Path
    server_version = "ChopstickPoseEditor/1.0"

    def _bytes(self, status: int, body: bytes, content_type: str, headers: dict | None = None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                         "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                         "connect-src 'self'; worker-src 'self' blob:")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, value: dict):
        self._bytes(status, json.dumps(value).encode(), "application/json; charset=utf-8")

    def _read_json(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as error:
            raise ValueError("Invalid Content-Length") from error
        if length <= 0 or length > MAX_JSON_BYTES:
            raise ValueError(f"JSON body must be 1..{MAX_JSON_BYTES} bytes")
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            raise ValueError("Content-Type must be application/json")
        value = json.loads(self.rfile.read(length))
        if not isinstance(value, dict):
            raise ValueError("JSON body must be an object")
        return value

    def _local_host(self) -> bool:
        host = self.headers.get("Host", "").split(":", 1)[0].lower()
        return host in ("127.0.0.1", "localhost")

    def do_GET(self):
        if not self._local_host():
            self._json(403, {"error": "Local Host header required"})
            return
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        try:
            if path == "/api/model":
                self._json(200, self.repository.model_payload())
            elif path == "/api/download":
                self._download(urllib.parse.parse_qs(parsed.query))
            elif path.startswith("/obj/"):
                name = urllib.parse.unquote(path.removeprefix("/obj/"))
                record = self.repository.objects.get(name)
                if record is None:
                    raise FileNotFoundError(name)
                self._bytes(200, record["path"].read_bytes(), "text/plain; charset=utf-8")
            elif path.startswith("/vendor/"):
                self._vendor(path)
            elif path in ("/", "/index.html", "/app.js", "/geometry.js", "/pose_math.js",
                          "/style.css", "/favicon.svg"):
                self._static("index.html" if path == "/" else path.removeprefix("/"))
            else:
                raise FileNotFoundError(path)
        except FileNotFoundError:
            self._json(404, {"error": "Not found"})
        except (ValueError, RuntimeError) as error:
            self._json(400, {"error": str(error)})
        except Exception as error:
            self.log_error("GET %s failed: %r", self.path, error)
            self._json(500, {"error": "Internal server error"})

    def do_POST(self):
        if not self._local_host():
            self._json(403, {"error": "Local Host header required"})
            return
        path = urllib.parse.urlsplit(self.path).path
        try:
            body = self._read_json()
            if path == "/api/pose":
                self._json(200, self.repository.pose(body.get("qpos")))
            elif path == "/api/export":
                self._json(200, self.repository.export(body.get("scene")))
            else:
                raise FileNotFoundError(path)
        except FileNotFoundError:
            self._json(404, {"error": "Not found"})
        except (ValueError, RuntimeError, json.JSONDecodeError) as error:
            self._json(400, {"error": str(error)})
        except Exception as error:
            self.log_error("POST %s failed: %r", self.path, error)
            self._json(500, {"error": "Internal server error"})

    def _static(self, relative: str):
        path = (self.editor_dir / relative).resolve()
        if self.editor_dir.resolve() not in path.parents or not path.is_file():
            raise FileNotFoundError(relative)
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self._bytes(200, path.read_bytes(), content_type)

    def _vendor(self, path: str):
        three = self.editor_dir / "node_modules/three"
        if path in ("/vendor/three.module.js", "/vendor/three.core.js"):
            target = three / "build" / path.rsplit("/", 1)[-1]
        elif path.startswith("/vendor/addons/"):
            relative = path.removeprefix("/vendor/addons/")
            target = (three / "examples/jsm" / relative).resolve()
            if (three / "examples/jsm").resolve() not in target.parents:
                raise FileNotFoundError(path)
        else:
            raise FileNotFoundError(path)
        if not target.is_file():
            raise RuntimeError("Three.js is missing; run: npm install --prefix editor")
        self._bytes(200, target.read_bytes(), "text/javascript; charset=utf-8")

    def _download(self, query: dict):
        relative = query.get("path", [""])[0]
        target = (self.export_root / relative).resolve()
        if self.export_root.resolve() not in target.parents or not target.is_file():
            raise FileNotFoundError(relative)
        content_type = "application/zip" if target.suffix == ".zip" else "application/json"
        self._bytes(200, target.read_bytes(), content_type,
                    {"Content-Disposition": f'attachment; filename="{target.name}"'})


def create_server(host: str = "127.0.0.1", port: int = 8765, root: Path = ROOT):
    repository = PoseRepository(root)
    editor_dir = root / "editor"
    export_root = repository.export_root

    class BoundHandler(PoseEditorHandler):
        pass

    BoundHandler.repository = repository
    BoundHandler.editor_dir = editor_dir
    BoundHandler.export_root = export_root
    server = http.server.ThreadingHTTPServer((host, port), BoundHandler)
    server.daemon_threads = True
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="Default and recommended: 127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true", help="Open the editor in the default browser")
    args = parser.parse_args()
    if args.host not in ("127.0.0.1", "localhost"):
        parser.error("This unauthenticated editor is local-only; keep --host 127.0.0.1")
    server = create_server(args.host, args.port)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    if not (ROOT / "editor/node_modules/three").is_dir():
        print("Three.js is not installed yet. Run: npm install --prefix editor")
    print(f"Pose editor: {url}")
    print(f"Exports: {server.RequestHandlerClass.export_root}")
    print("Cloud jobs are NOT started by the editor. Ctrl+C stops the server.")
    if args.open:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
