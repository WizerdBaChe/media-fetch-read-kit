"""Build the AI kit zip: the post-brief kit, the installer, and their checksums.

One release asset, `media-fetch-pipeline-<version>-ai-kit.zip`, shaped like a
health-kit bundle: a person unzips it, opens their AI assistant in the folder
and pastes one sentence. Everything the assistant needs is at the zip ROOT --
the kit's own files (`kits/post-brief/kit.json` lists them), the setup
installer, and `SHA256SUMS` over all of them -- so `START-HERE.md` is the same
file in the repository and in the zip, and no second copy of it exists.

**Why the installer and not the portable exe.** The portable shell extracts
itself to a temporary folder on every launch, so it has no stable `mfp.exe`
an assistant could call. The installer puts `mfp.exe` at a fixed path and its
"AI Agent" page adds that folder to PATH.

**The zip is reproducible.** Entries are written in sorted order with a fixed
timestamp and fixed permissions, so the same inputs give the same bytes -- a
changed digest then means changed content, never a rebuild.

**`--check` is the gate**, and it is the same rule START-HERE step 0 gives the
assistant: every entry except `SHA256SUMS` is listed in it exactly once with a
matching digest, and nothing else is in the zip. A build always runs it on
its own output before reporting success.

Usage:
    python scripts/build_ai_kit.py            # build from release/windows
    python scripts/build_ai_kit.py --check <zip>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT_DIR = ROOT / "kits" / "post-brief"
SUMS = "SHA256SUMS"
#: Fixed so that two builds of the same inputs are byte-identical.
EPOCH = (2026, 1, 1, 0, 0, 0)


def program_version(root: Path = ROOT) -> str:
    """The version the installer was built under: electron-builder names the
    setup exe from `electron/package.json`, so that file is the one to ask."""
    return json.loads((root / "electron" / "package.json").read_text(encoding="utf-8"))["version"]


def kit_manifest(kit_dir: Path = KIT_DIR) -> dict:
    return json.loads((kit_dir / "kit.json").read_text(encoding="utf-8"))


def sums_text(entries: dict[str, bytes]) -> bytes:
    lines = [f"{hashlib.sha256(data).hexdigest()}  {name}" for name, data in sorted(entries.items())]
    return ("\n".join(lines) + "\n").encode("utf-8")


def _info(name: str, *, store: bool) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, date_time=EPOCH)
    info.compress_type = zipfile.ZIP_STORED if store else zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    return info


def build(setup: Path, out: Path, kit_dir: Path = KIT_DIR) -> Path:
    """Write the zip. Refuses rather than shipping a partial kit."""
    manifest = kit_manifest(kit_dir)
    if not setup.is_file():
        raise SystemExit(f"installer not found: {setup} -- run scripts\\build-all.ps1 first")
    entries: dict[str, bytes] = {}
    for name in manifest["files"]:
        path = kit_dir / name
        if not path.is_file():
            raise SystemExit(f"kit.json lists {name}, which is not in {kit_dir}")
        entries[name] = path.read_bytes()
    entries[setup.name] = setup.read_bytes()

    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".part")
    with zipfile.ZipFile(tmp, "w") as zf:
        for name in sorted(entries):
            # An installer is already compressed; deflating it again only costs time.
            zf.writestr(_info(name, store=name.endswith(".exe")), entries[name])
        zf.writestr(_info(SUMS, store=False), sums_text(entries))
    problems = check(tmp, expected=set(entries))
    if problems:
        tmp.unlink()
        raise SystemExit("REFUSED -- the zip failed its own check:\n  " + "\n  ".join(problems))
    tmp.replace(out)
    return out


def check(zip_path: Path, expected: set[str] | None = None) -> list[str]:
    """Every problem with a kit zip, or an empty list. Never raises on content."""
    problems: list[str] = []
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        if len(names) != len(set(names)):
            problems.append("duplicate entries")
        for name in names:
            if "/" in name or "\\" in name or name.startswith(".."):
                problems.append(f"entry outside the zip root: {name}")
        if SUMS not in names:
            return problems + [f"{SUMS} is missing"]
        listed: dict[str, str] = {}
        for line in zf.read(SUMS).decode("utf-8").splitlines():
            digest, sep, name = line.partition("  ")
            if not sep or len(digest) != 64:
                problems.append(f"malformed {SUMS} line: {line!r}")
                continue
            if name in listed:
                problems.append(f"listed twice in {SUMS}: {name}")
            listed[name] = digest
        content = set(names) - {SUMS}
        for name in sorted(content - set(listed)):
            problems.append(f"in the zip but not in {SUMS}: {name}")
        for name in sorted(set(listed) - content):
            problems.append(f"in {SUMS} but not in the zip: {name}")
        for name in sorted(content & set(listed)):
            if hashlib.sha256(zf.read(name)).hexdigest() != listed[name]:
                problems.append(f"digest mismatch: {name}")
        if expected is not None:
            for name in sorted(expected - content):
                problems.append(f"expected but missing: {name}")
            for name in sorted(content - expected):
                problems.append(f"not expected: {name}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", type=Path, help="verify an existing zip and exit")
    parser.add_argument("--setup", type=Path, help="installer to include")
    parser.add_argument("--out", type=Path, help="zip to write")
    args = parser.parse_args(argv)

    if args.check:
        problems = check(args.check)
        for problem in problems:
            print(problem, file=sys.stderr)
        print(json.dumps({"zip": str(args.check), "ok": not problems, "problems": problems}))
        return 1 if problems else 0

    version = program_version()
    release = ROOT / "release" / "windows"
    setup = args.setup or release / f"media-fetch-pipeline-{version}-setup.exe"
    out = args.out or release / f"media-fetch-pipeline-{version}-ai-kit.zip"
    built = build(setup, out)
    digest = hashlib.sha256(built.read_bytes()).hexdigest()
    print(json.dumps({"zip": str(built), "bytes": built.stat().st_size, "sha256": digest,
                      "kitVersion": kit_manifest()["version"], "programVersion": version}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
