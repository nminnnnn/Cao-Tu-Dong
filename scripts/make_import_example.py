"""Create two matching, entirely synthetic ZIPs for a local CVAT / EgoProp smoke test."""
import argparse
import csv
import io
from pathlib import Path
import struct
from zipfile import ZipFile, ZIP_DEFLATED


def make_example(destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=False)
    rows = io.StringIO(newline="")
    writer = csv.writer(rows)
    writer.writerow("frame_id pointcloud_path timestamp_us tx_m ty_m tz_m qw qx qy qz".split())
    with (ZipFile(destination / "cvat-scans.zip", "x", ZIP_DEFLATED) as cvat,
          ZipFile(destination / "egoprop-demo.zip", "x", ZIP_DEFLATED) as egoprop):
        for i in range(41):
            name = f"{i:06d}.pcd"
            # A fixed sensor sees one cuboid move 4 m along X.
            points = [(6 + i/10 + x/5, 2 + y/5, 1 + z/5)
                      for x in range(-10, 11) for y in range(-5, 6) for z in range(-4, 5)
                      if abs(x) == 10 or abs(y) == 5 or abs(z) == 4]
            header = ("VERSION .7\nFIELDS x y z\nSIZE 4 4 4\nTYPE F F F\nCOUNT 1 1 1\n"
                      f"WIDTH {len(points)}\nHEIGHT 1\nPOINTS {len(points)}\nDATA binary\n")
            scan = header.encode("ascii") + b"".join(struct.pack("<3f", *point) for point in points)
            cvat.writestr(name, scan)
            egoprop.writestr("scans/" + name, scan)
            writer.writerow([f"demo-{i}", "scans/" + name, i*100000, 0, 0, 0, 1, 0, 0, 0])
        egoprop.writestr("poses.csv", rows.getvalue())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="New output directory")
    make_example(parser.parse_args().destination)
