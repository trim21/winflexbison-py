import json
import os
import shlex
import shutil
import subprocess
import tarfile
import urllib.request
from pathlib import Path

from pdm.backend.hooks import Context

ROOT_DIR = Path(__file__).parent.resolve()
UPSTREAM_JSON = ROOT_DIR / "winflexbison.json"
TARBALL_URL_TEMPLATE = (
    "https://github.com/lexxmark/winflexbison/archive/refs/tags/v{version}.tar.gz"
)
DEFAULT_BUILD_TYPE = os.environ.get("CMAKE_BUILD_TYPE", "Release")


def _run(command: "list[str]", *, env: "dict[str, str]") -> None:
    print(f"pdm-build execute: {shlex.join(command)}")
    subprocess.run(command, check=True, env=env)


def _ensure_tarball() -> Path:
    version = json.loads(UPSTREAM_JSON.read_text(encoding="utf-8"))["version"]
    tarball_path = ROOT_DIR / f"winflexbison-{version}.tar.gz"
    if tarball_path.exists():
        return tarball_path

    url = TARBALL_URL_TEMPLATE.format(version=version)
    print(f"pdm-build downloading {url}")
    with urllib.request.urlopen(url, timeout=600) as response:
        tarball_path.write_bytes(response.read())
    return tarball_path


def _extract_source(tarball_path: Path, source_parent: Path) -> Path:
    if source_parent.exists():
        shutil.rmtree(source_parent)
    source_parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(tarball_path, "r:gz") as tf:
        tf.extractall(source_parent)
    roots = [path for path in source_parent.iterdir() if path.is_dir()]
    if len(roots) != 1:
        raise RuntimeError(
            f"Expected one root directory in {tarball_path}, got {roots}"
        )
    return roots[0]


def pdm_build_hook_enabled(context: Context) -> bool:
    return True


def pdm_build_initialize(context: Context) -> None:
    tarball_path = _ensure_tarball()
    if context.target == "sdist":
        return

    context.ensure_build_dir()
    build_dir = Path(context.build_dir)
    cmake_dir = build_dir / "cmake-build"
    package_dest = build_dir / "winflexbison_bin"
    payload_root = package_dest / "_payload"

    # Ensure the wheel advertises a generic Python tag and no limited API usage.
    context.builder.config_settings = {
        "--python-tag": "py3",
        "--py-limited-api": "none",
        **context.builder.config_settings,
    }

    build_dir.mkdir(parents=True, exist_ok=True)
    if package_dest.exists():
        shutil.rmtree(package_dest)

    source_dir = _extract_source(tarball_path, build_dir / "source")

    env = os.environ.copy()

    cmake_configure = [
        "cmake",
        "-S",
        str(source_dir),
        "-B",
        str(cmake_dir),
        f"-DCMAKE_BUILD_TYPE={DEFAULT_BUILD_TYPE}",
    ]
    cmake_build = [
        "cmake",
        "--build",
        str(cmake_dir),
        "--config",
        DEFAULT_BUILD_TYPE,
        "--parallel",
        "--target",
        "win_bison",
        "win_flex",
    ]
    cmake_install = [
        "cmake",
        "--install",
        str(cmake_dir),
        "--config",
        DEFAULT_BUILD_TYPE,
        "--prefix",
        str(payload_root),
    ]

    _run(cmake_configure, env=env)
    _run(cmake_build, env=env)
    _run(cmake_install, env=env)

    for relative, name in (
        ("COPYING", "COPYING.winflexbison"),
        ("bison/src/COPYING", "COPYING.bison"),
        ("flex/src/COPYING", "COPYING.flex"),
        ("COPYING.DOC", "COPYING.DOC"),
    ):
        src_file = source_dir / relative
        if src_file.exists():
            shutil.copy2(src_file, payload_root / name)

    shutil.rmtree(cmake_dir, ignore_errors=True)


def pdm_build_finalize(context: "Context", artifact: Path) -> None:
    build_dir = Path(context.build_dir)
    for path in (
        build_dir / "cmake-build",
        build_dir / "source",
        build_dir / "stage",
        build_dir / "winflexbison_bin",
    ):
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)
