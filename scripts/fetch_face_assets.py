#!/usr/bin/env python3
"""Download the face sign-in assets (pinned and verified) into static/face/vendor/.

All free, with permissive licenses, and nothing is called at run time:
- onnxruntime-web 1.31.1 (MIT), npm registry: the WebAssembly runtime.
- YuNet face detector 2023mar (MIT), OpenCV Zoo: face box and 5 landmarks.
- SFace recognizer, block-quantized int8 (Apache-2.0), OpenCV Zoo: 128-number
  face signature. Same accuracy as the full model (LFW 99.42 %) at 1/4 the size.

Both models are adjusted for onnxruntime with the `onnx` package: YuNet gets a
dynamic input size (small frames are fast), SFace loses stray graph inputs.
Downloads are checked against sha256 before use. The Docker build runs this in
its own stage; the running app only serves the resulting files.

Usage: python scripts/fetch_face_assets.py [--out static/face/vendor] [--strict]
Without --strict a failed download only prints a warning (face sign-in then
reports that its files are missing; FACE_LOGIN_ENABLED stays off elsewhere).
"""

import argparse
import hashlib
import io
import json
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ZOO = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/"
SOURCES = {
    "ort": (
        "https://registry.npmjs.org/onnxruntime-web/-/onnxruntime-web-1.31.1.tgz",
        "bdccdb9fbb9ab537247c0c734e9b1d2b1b338b4f2a09faa58f0dc1cfa27c312c",
    ),
    "yunet": (
        ZOO + "face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    ),
    "sface": (
        ZOO + "face_recognition_sface/face_recognition_sface_2021dec_int8bq.onnx",
        "fb143eea07838aa532d1c95df5f69899974ea0140e1fba05e94204be13ed74ee",
    ),
}
ORT_FILES = (
    "dist/ort.wasm.min.mjs",
    "dist/ort-wasm-simd-threaded.mjs",
    "dist/ort-wasm-simd-threaded.wasm",
    "package.json",  # states the MIT license and version
)


def download(name):
    url, digest = SOURCES[name]
    request = urllib.request.Request(url, headers={"User-Agent": "ksnb-build"})
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read()
    actual = hashlib.sha256(data).hexdigest()
    if actual != digest:
        raise RuntimeError(f"{name}: sha256 {actual} does not match {digest}")
    return data


def unpack_ort(data, out):
    target = out / "ort"
    target.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for member in ORT_FILES:
            source = archive.extractfile("package/" + member)
            (target / Path(member).name).write_bytes(source.read())


def adjust_models(yunet, sface, out):
    import onnx

    detector = onnx.load_from_string(yunet)
    for value in list(detector.graph.input) + list(detector.graph.output):
        dims = value.type.tensor_type.shape.dim
        if value.name == "input":
            dims[2].dim_param, dims[3].dim_param = "height", "width"
        else:
            dims[1].dim_param = "anchors"
    del detector.graph.value_info[:]  # stale fixed shapes of the 640 px export
    onnx.checker.check_model(detector)
    onnx.save(detector, str(out / "yunet-2023mar.onnx"))

    recognizer = onnx.load_from_string(sface)
    keep = [value for value in recognizer.graph.input if value.name == "data"]
    del recognizer.graph.input[:]
    recognizer.graph.input.extend(keep)
    onnx.checker.check_model(recognizer)
    onnx.save(recognizer, str(out / "sface-2021dec-int8bq.onnx"))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(ROOT / "static" / "face" / "vendor"))
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    try:
        unpack_ort(download("ort"), out)
        adjust_models(download("yunet"), download("sface"), out)
    except Exception as exc:  # noqa: BLE001 - report any failure the same way
        print(f"Face sign-in assets not prepared: {exc}", file=sys.stderr)
        if args.strict:
            return 1
        return 0
    manifest = {
        path.relative_to(out).as_posix(): path.stat().st_size
        for path in sorted(out.rglob("*"))
        if path.is_file() and path.name != "manifest.json"
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print(f"Face sign-in assets ready in {out}: {len(manifest)} files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
