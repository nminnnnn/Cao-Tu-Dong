"""Refine a PCHIP XY proposal using the two bounding keyframe point clouds."""
from dataclasses import replace
from functools import lru_cache

import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.signal import correlate
from nuscenes.utils.data_classes import LidarPointCloud
from propagation.openscene_loader import read_pcd_xyz

CELL = 0.2
RADIUS = 15


@lru_cache(maxsize=8)
def global_scan(path, transform):
    if path.suffix.lower() == ".pcd":
        points = read_pcd_xyz(path)
    elif path.suffix.lower() == ".bin":
        points = LidarPointCloud.from_file(str(path)).points[:3].T
    else:
        raise ValueError(f"Unsupported LiDAR format: {path}")
    pose = np.asarray(transform).reshape(4, 4)
    return points @ pose[:3, :3].T + pose[:3, 3]


def points_for(frame):
    return global_scan(frame.lidar_path, tuple(frame.global_from_lidar.ravel()))


def center(box):
    return np.array([box.center_x, box.center_y, box.center_z])


def size(box):
    return np.array([box.dimension_length, box.dimension_width, box.dimension_height])


def rotation(box):
    c, s = np.cos(box.yaw), np.sin(box.yaw)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def local(points, box):
    return (points - center(box)) @ rotation(box)


def inside(points, box):
    xyz = local(points, box)
    return xyz[np.all(abs(xyz) <= size(box)/2, axis=1)]


def grid(points, half):
    cells = np.floor(points / CELL + 0.5).astype(int) + half
    cells = cells[np.all((cells >= 0) & (cells <= 2*half), axis=1)]
    values = np.zeros(2*half + 1)
    values[tuple(cells.T)] = 1
    return values


def fit(box, points, template):
    half = np.ceil(size(box)/(2*CELL)).astype(int)
    region = half + [RADIUS, RADIUS, 0]
    xyz = local(points, box)
    observed = grid(xyz[np.all(abs(xyz) <= CELL*(region+.5), axis=1)], region)
    model = grid(template, half)
    def overlaps(kernel):
        return correlate(observed, kernel, mode="valid", method="fft")[:, :, 0]
    score = overlaps(gaussian_filter(model, .8)) / np.sqrt(np.maximum(overlaps(np.ones_like(model)), 1))
    if score.max() <= 1e-8:
        return box
    shifts = np.argwhere(score >= score.max()-1e-9) - RADIUS
    shift = shifts[np.argmin(np.sum(shifts**2, axis=1))] * CELL
    dx, dy, _ = rotation(box) @ np.r_[shift, 0.]
    return replace(box, center_x=box.center_x+dx, center_y=box.center_y+dy)


