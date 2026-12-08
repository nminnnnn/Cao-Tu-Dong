"""Offline comparison on the four prepared OpenScene clips. Run with the repo venv."""
import base64
import csv
import json
import sys
from dataclasses import replace
from pathlib import Path
from time import perf_counter

import numpy as np
from scipy.interpolate import PchipInterpolator


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from evaluation.cuboid import Cuboid
from evaluation.geometry import bev_corners, center_error_m, yaw_error_deg, iou_3d
from evaluation.scoring import DEFAULT_CONFIG, EvalConfig, _passes
from propagation.openscene_loader import read_pcd_xyz
from propagation.confidence import ConfidenceConfig, assess, keyframe_context

OUT = ROOT / "bev/comparison"
METHODS = ("C_original", "PCHIP", "C_template", "PCHIP_template")
from propagation.template_fit import center, inside, fit


def read(path):
    return json.loads(path.read_bytes())


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)


def build(clip, cfg, conf):
    root = ROOT/"results/openscene"/clip
    run = ROOT/"results/openscene-pchip-template"/clip/"propagation/fixed"
    dest = OUT/clip
    dest.mkdir(parents=True, exist_ok=True)
    frames = read(root/"manifest.json")
    poses = {f["frame_id"]: np.array(f["global_from_lidar"]) for f in frames}
    def scan(f):
        pose = poses[f["frame_id"]]
        return read_pcd_xyz(ROOT/"data/openscene"/f["lidar_path"]) @ pose[:3,:3].T + pose[:3,3]
    keys = sorted(map(Cuboid.from_dict, read(run/"keyframe_boxes.json")), key=lambda b:b.timestamp)
    key_ids = {k.frame_id for k in keys}
    times = [k.timestamp for k in keys]
    curve = PchipInterpolator(times, [center(k)[:2] for k in keys], extrapolate=False)
    scans = {f["frame_id"]:scan(f) for f in frames}
    samples = {k.frame_id:inside(scans[k.frame_id], k) for k in keys}
    baseline = {b.frame_id:b for b in map(Cuboid.from_dict, read(dest/"pred_C_original.json"))}
    truth = {r["frame_id"]:Cuboid.from_dict(r) for r in read(root/"gt.json") if r["object_id"] == keys[0].object_id}
    rows, visuals = [], []
    for index, f in enumerate(frames):
        token = f["frame_id"]
        a = baseline[token]
        xyz = scans[token]
        is_key = token in key_ids
        origin = center(a)
        # Common global XY view centred on the original prediction for all four viewers.
        nearby = xyz[np.all(abs(xyz[:,:2]-origin[:2]) <= 28, axis=1)]
        points = (nearby[:,:2]-origin[:2]).astype("<f4")
        def projected(box):
            return (bev_corners(box)-origin[:2]).tolist()
        pic = dict(sample=index, key=is_key, xy=base64.b64encode(points.tobytes()).decode(),
                   gt=projected(truth[token]), methods={})
        if is_key:
            template = samples[token]
        else:
            right = np.searchsorted(times, a.timestamp)
            template = np.concatenate([samples[k.frame_id] for k in keys[right-1:right+1]])
        pic["template"] = template[:,:2].tolist()
        for method in METHODS:
            start = perf_counter()
            pred = a
            if not is_key and method.startswith("PCHIP"):
                x,y = curve(a.timestamp)
                pred = replace(a, center_x=x, center_y=y)
            seed = pred
            if not is_key and method.endswith("template"):
                pred = fit(seed, xyz, template)
            elapsed = perf_counter()-start
            gt = truth[token]
            error = center_error_m(pred, gt)
            yaw = yaw_error_deg(pred.yaw, gt.yaw)
            iou = iou_3d(pred, gt)
            passed = {name:_passes(lv, cfg.is_vulnerable(pred.category), error, yaw, iou) for name,lv in cfg.levels.items()}
            count = len(inside(xyz, pred))
            level, reasons = "keyframe", ()
            if not is_key:
                ctx = keyframe_context(keys, pred.timestamp)
                level,reasons = assess(pred.category,count,len(samples[ctx.nearest_keyframe.frame_id]),ctx,conf)
            row = dict(clip=clip,sample=index,frame_id=token,object_id=a.object_id,method=method,
                       keyframe=is_key,center_error_m=error,iou_3d=iou,yaw_error_deg=yaw,
                       fit_shift_m=center_error_m(seed,pred),lidar_points=count,t15=level,
                       reasons=";".join(reasons),prediction_ms=elapsed*1000,**passed)
            rows.append(row)
            pic["methods"][method] = dict(box=projected(pred), xy=(center(pred)-origin)[:2].tolist(), yaw=pred.yaw, stats=row)
        visuals.append(pic)
    (dest/"frames.js").write_text("const frames="+json.dumps(visuals, allow_nan=False,separators=(",",":"))+";",encoding="utf-8")
    html = (HERE/"viewer.html").read_text(encoding="utf-8")
    for method in METHODS:
        (dest/f"bev_{method}.html").write_text(html.replace("__METHOD__",method).replace("__CLIP__",clip),encoding="utf-8")
    write_csv(dest/"frames.csv", rows)
    return rows


def main():
    cfg = EvalConfig.load(DEFAULT_CONFIG)
    conf = ConfidenceConfig.load()
    summary = []
    links = []
    for clip in ("moving-vehicle","ego-turn","ego-stationary","near-stationary-vehicle"):
        rows = build(clip,cfg,conf)
        predicted = [r for r in rows if not r["keyframe"]]
        base = {(r["sample"],r["method"]):r for r in predicted}
        links.append(f"<h2>{clip}</h2>")
        for method in METHODS:
            group = [r for r in predicted if r["method"] == method]
            reference = "PCHIP" if method=="PCHIP_template" else "C_original"
            pairs = [(r,base[r["sample"],reference]) for r in group]
            summary.append(dict(clip=clip,method=method,n=len(group),strict=sum(r["strict"] for r in group),
                                loose=sum(r["loose"] for r in group),reference=reference,
                                gained=sum(r["loose"] and not old["loose"] for r,old in pairs),
                                lost=sum(old["loose"] and not r["loose"] for r,old in pairs),
                                green_fail_loose=sum(r["t15"]=="green" and not r["loose"] for r in group),
                                prediction_ms=sum(r["prediction_ms"] for r in group)))
            links.append(f'<p><a href="{clip}/bev_{method}.html">{method}</a> ({summary[-1]["loose"]}/{len(group)} loose)</p>')
    write_csv(OUT/"summary.csv",summary)
    (OUT/"index.html").write_text('<meta charset=utf-8><title>So sánh BEV</title><h1>So sánh BEV</h1>'+''.join(links),encoding="utf-8")

if __name__=="__main__":
    main()
