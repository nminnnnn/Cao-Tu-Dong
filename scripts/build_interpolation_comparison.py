"""Build the standalone four-clip comparison from the local OpenScene demo."""
import base64
import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
from scipy.interpolate import Akima1DInterpolator, CubicHermiteSpline, CubicSpline, PchipInterpolator, make_interp_spline

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from evaluation.geometry import iou_3d
from propagation.methods import propagate_tracks
from propagation.template_fit import points_for
from run_eval import load_boxes
from run_propagation import load_manifest


def box_view(box, origin):
    return [round(float(value), 5) for value in (
        box.center_x - origin[0], box.center_y - origin[1], box.yaw,
        box.dimension_length, box.dimension_width)]


def benchmark(frames, truth, stride, origin):
    keys = sorted(set(range(0, len(frames), stride)) | {len(frames) - 1})
    seeds = [truth[i] for i in keys]
    times = np.array([f.timestamp - frames[0].timestamp for f in frames])
    t = times[keys]
    xy = np.array([[b.center_x, b.center_y] for b in seeds]) - origin
    curves = {
        "Linear": make_interp_spline(t, xy, k=1),
        "PCHIP": PchipInterpolator(t, xy),
        "Cubic spline": CubicSpline(t, xy, bc_type="natural"),
        "Akima": Akima1DInterpolator(t, xy),
        "Hermite": CubicHermiteSpline(t, xy, np.gradient(xy, t, axis=0)),
    }
    obj = seeds[0].object_id
    tracks = {}
    for label, method in [("EgoProp C", "C"), ("Copy box", "A"), ("Ego-pose", "B"), ("Nội suy LiDAR", "baseline")]:
        actual = propagate_tracks({obj: seeds}, frames, method)
        tracks[label] = [actual[obj, f.frame_id] for f in frames]
    z = np.interp(times, t, [b.center_z for b in seeds])
    yaw = np.interp(times, t, np.unwrap([b.yaw for b in seeds]))
    for name, curve in curves.items():
        tracks[name] = [
            replace(seeds[0], frame_id=f.frame_id, timestamp=f.timestamp,
                    center_x=x, center_y=y, center_z=z[i], yaw=yaw[i])
            for i, (f, (x, y)) in enumerate(zip(frames, curve(times) + origin))]
    result = {}
    for name, track in tracks.items():
        scores = np.array([[np.hypot(b.center_x-g.center_x, b.center_y-g.center_y), iou_3d(b,g)]
                           for b,g in zip(track, truth)])
        assert np.isfinite(scores).all() and np.max(scores[keys,0]) < 1e-6
        held = np.delete(scores, keys, axis=0)
        result[name] = dict(boxes=[box_view(b, origin) for b in track],
                            scores=scores.round(6).tolist(), mean=held.mean(axis=0).round(6).tolist())
    return dict(keys=keys, methods=result)


def scene(folder):
    frames = load_manifest(folder / "manifest.json", ROOT / "data/openscene")
    by_id = {b.frame_id: b for b in load_boxes(folder / "gt.json")}
    truth = [by_id[f.frame_id] for f in frames]
    origin = np.array([truth[0].center_x, truth[0].center_y])
    clouds = []
    ego = []
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    for f,b,row in zip(frames,truth,manifest):
        local = points_for(f) - [b.center_x,b.center_y,b.center_z]
        region = local[(np.abs(local[:,:2]) <= 160).all(axis=1)]
        sample = region[::max(1,int(np.ceil(len(region)/32000))),:2]
        clouds.append(base64.b64encode(np.rint(sample * 100).astype("<i2").tobytes()).decode("ascii"))
        pose = np.asarray(row["global_from_ego"])
        ego.append([*(pose[:2,3]-origin),np.arctan2(pose[1,0],pose[0,0])])
    return dict(gt=[box_view(b,origin) for b in truth], clouds=clouds,ego=ego,
                seconds=[round(f.timestamp-frames[0].timestamp,3) for f in frames],
                runs={s:benchmark(frames,truth,s,origin) for s in (2,4,8)})


if __name__ == "__main__":
    names = ["moving-vehicle","near-stationary-vehicle","ego-turn","ego-stationary"]
    scenes = {name:scene(ROOT/"results/openscene"/name) for name in names}
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    studio = (ROOT/"demo/bev.html").read_text(encoding="utf-8")
    template = template.replace("__STUDIO_STYLE__", studio.split("<style>",1)[1].split("</style>",1)[0])
    (ROOT/"bev"/"so-sanh-noi-suy.html").write_text(
        template.replace("__SCENE_DATA__", json.dumps(scenes,separators=(",",":"),allow_nan=False)),
        encoding="utf-8")
