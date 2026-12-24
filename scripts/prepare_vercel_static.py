"""Copy the built Vite app into Vercel's public static directory."""

from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "web" / "dist" / "assets"
PUBLIC_DIRECTORY = ROOT / "public"
DESTINATION = PUBLIC_DIRECTORY / "assets"


def main() -> None:
    if not SOURCE.is_dir():
        raise SystemExit(f"Frontend build directory not found: {SOURCE}")
    if PUBLIC_DIRECTORY.exists():
        shutil.rmtree(PUBLIC_DIRECTORY)
    PUBLIC_DIRECTORY.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SOURCE, DESTINATION)
    print(f"Copied frontend assets to {DESTINATION}; the HTML shell stays on FastAPI")


if __name__ == "__main__":
    main()
