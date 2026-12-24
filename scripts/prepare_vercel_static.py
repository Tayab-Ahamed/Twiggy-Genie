"""Copy the built Vite app into Vercel's public static directory."""

from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "web" / "dist"
DESTINATION = ROOT / "public"


def main() -> None:
    if not SOURCE.is_dir():
        raise SystemExit(f"Frontend build directory not found: {SOURCE}")
    if DESTINATION.exists():
        shutil.rmtree(DESTINATION)
    DESTINATION.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SOURCE, DESTINATION, dirs_exist_ok=True)
    print(f"Copied frontend assets to {DESTINATION}")


if __name__ == "__main__":
    main()
