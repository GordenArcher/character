"""Enforce the three-file folder ceiling from the coding style.

Run from the repo root with:
    python3 mascot/checks/validate_layout.py

Generated caches and tool state (.git, __pycache__, virtualenvs, node_modules)
are ignored because they are not authored files. Test files count toward the
limit, which is why both validation scripts share one checks/ folder.
"""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
IGNORED_DIRECTORIES = {
    ".git",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "venv",
    "node_modules",
}
MAX_FILES_PER_FOLDER = 3


# os.walk pruned in place is deliberate: Path.rglob descends into .git before
# filters run, which made sample hooks under .git/hooks look like authored files
# and tripped the file ceiling on a brand-new repository.
def authored_directories():
    for root, dirnames, _ in os.walk(PROJECT_ROOT):
        dirnames[:] = sorted(
            name
            for name in dirnames
            if name not in IGNORED_DIRECTORIES and not name.startswith(".")
        )
        yield Path(root)


def authored_files(directory):
    return sorted(
        path
        for path in directory.iterdir()
        if path.is_file() and path.name != ".DS_Store"
    )


def main():
    violations = []
    for directory in authored_directories():
        files = authored_files(directory)
        if len(files) > MAX_FILES_PER_FOLDER:
            relative = directory.relative_to(PROJECT_ROOT)
            names = ", ".join(path.name for path in files)
            violations.append(f"{relative}: {len(files)} files ({names})")

    if violations:
        for violation in violations:
            print("Over the file ceiling:", violation)
        raise SystemExit(1)

    print(
        "Layout validation passed:",
        f"every authored folder has {MAX_FILES_PER_FOLDER} files or fewer",
    )


if __name__ == "__main__":
    main()
