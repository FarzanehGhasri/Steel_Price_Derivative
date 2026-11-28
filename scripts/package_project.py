"""Build a source-only Ubuntu transfer archive without credentials or a venv."""
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    files = []
    for directory, patterns in {
        "steel_prices": ("*.py",),
        "migrations": ("*.sql",),
        "tests": ("*.py",),
        "deploy/systemd": ("*.service", "*.timer"),
        "sql": ("*.sql",),
        "scripts": ("*.py",),
    }.items():
        for pattern in patterns:
            files.extend((ROOT / directory).glob(pattern))
    files.extend(ROOT / name for name in (
        "requirements.txt", ".env.example", "schema.sql", "README.md",
        "PROJECT_GUIDE.md", "ARCHITECTURE.md", "DEPLOYMENT.md",
    ))
    destination = ROOT / "dist" / "steel-price-project.tar.gz"
    destination.parent.mkdir(exist_ok=True)
    with tarfile.open(destination, "w:gz") as archive:
        for path in sorted(set(files)):
            archive.add(path, arcname=path.relative_to(ROOT).as_posix(), recursive=False)
    print(destination)


if __name__ == "__main__":
    main()
