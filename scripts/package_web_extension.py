"""Package the static launcher and unpacked MV3 extension without npm/build tools."""
from pathlib import Path
import argparse
import shutil
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def package(out: Path) -> None:
    if (ROOT / "web/dist/job-link.js").read_bytes() != (ROOT / "extension/job-link.js").read_bytes():
        raise ValueError("Sync web/dist/job-link.js to extension/job-link.js before packaging")
    out.mkdir(parents=True, exist_ok=True)
    website = out / "website"
    website.mkdir(exist_ok=True)
    for name in ("index.html", "start.html", "intro.css", "intro.js", "research.js", "pose.svg", "compare-C.webp", "compare-baseline.webp", "trajectory.webp", "confidence.webp", "frame-review.webp", "moving-vehicle-summary.csv", "traffic-overhead.webp", "road-interchange.webp", "landing.js", "style.css", "job-link.js", "guide.html", "site.css", "site.js", "egofield.css", "egofield.js", "traffic-road.webp", "traffic-cars.webp", "bg-lidar-light.webp", "bg-lidar-tint.webp", "bg-lidar-dark.webp", "bg-lidar-dark-tint.webp", "bg-road-tint.webp", "bg-road-dark.webp", "track-asphalt.webp", "track-concrete.webp", "track-kerb.webp", "f1-kerb.webp", "f1-turf.webp", "night-asphalt.webp"):
        shutil.copyfile(ROOT / "web/dist" / name, website / name)
    # The separately hosted landing page launches the workspace on the visitor's machine.
    landing = website / "index.html"
    landing.write_text(landing.read_text(encoding="utf-8").replace('href="/login"', 'href="http://127.0.0.1:8000/login"'), encoding="utf-8")
    shutil.copytree(ROOT / "web/dist/fonts", website / "fonts", dirs_exist_ok=True)
    with ZipFile(out / "egoprop-extension.zip", "w", ZIP_DEFLATED) as archive:
        for path in sorted((ROOT / "extension").iterdir()):
            if path.is_file():
                archive.write(path, path.name)
    shutil.copyfile(out / "egoprop-extension.zip", website / "extension.zip")
    print(f"Static website: {website.resolve()}")
    print(f"Extension ZIP: {(out / 'egoprop-extension.zip').resolve()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "results/egoprop-release")
    package(parser.parse_args().out)
