#!/usr/bin/env python3
"""
Verify release manifest SHA-256 checksums using LF-normalized bytes so verification
passes consistently across both LF (Linux/macOS/CI) and CRLF (Windows) checkouts.

Usage:
  python scripts/verify_manifest.py
  python scripts/verify_manifest.py sim_lab/releases/manifest_v4.json --working-tree-all
  python scripts/verify_manifest.py --self-test
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_MANIFEST = ROOT_DIR / "sim_lab" / "releases" / "manifest_v4.json"


def sha256_lf_bytes(data: bytes) -> str:
    """Compute SHA-256 over LF-normalized bytes (CRLF -> LF)."""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def sha256_lf_file(path: Path) -> str:
    return sha256_lf_bytes(path.read_bytes())


def _git_ref_exists(ref: str, repo_root: Path) -> bool:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--verify", ref],
            cwd=str(repo_root),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return res.returncode == 0
    except OSError:
        return False


def _git_show_bytes(ref: str, rel_path: str, repo_root: Path) -> bytes:
    return subprocess.check_output(["git", "show", f"{ref}:{rel_path}"], cwd=str(repo_root))


def verify_manifest(
    manifest_path: Path = DEFAULT_MANIFEST,
    *,
    repo_root: Path = ROOT_DIR,
    git_ref: str | None = None,
    working_tree_all: bool = False,
) -> tuple[bool, list[str], list[str]]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    checksums = manifest.get("checksumsSha256") or {}
    errors: list[str] = []
    warnings: list[str] = []

    # 1) Always verify frozen release artifacts in the live working tree (LF-normalized)
    for rel_path, expected in checksums.items():
        if working_tree_all or rel_path.startswith("sim_lab/releases/"):
            target = repo_root / rel_path
            if not target.exists():
                errors.append(f"MISSING working-tree file: {rel_path}")
                continue
            actual = sha256_lf_file(target)
            if actual != expected:
                errors.append(f"MISMATCH (working-tree LF) {rel_path}: expected {expected}, got {actual}")

    # 2) Verify full baseline tag snapshot via git show when baseline tag is present
    ref = git_ref or manifest.get("baselineTag")
    if not working_tree_all and ref:
        if _git_ref_exists(ref, repo_root):
            for rel_path, expected in checksums.items():
                try:
                    raw = _git_show_bytes(ref, rel_path, repo_root)
                except subprocess.CalledProcessError:
                    errors.append(f"MISSING in git ref '{ref}': {rel_path}")
                    continue
                actual = sha256_lf_bytes(raw)
                if actual != expected:
                    errors.append(f"MISMATCH (git {ref} LF) {rel_path}: expected {expected}, got {actual}")
        else:
            warnings.append(
                f"git ref '{ref}' not found — skipped baseline source checksum verification "
                "(e.g. zip download without .git or missing tag; use --working-tree-all to verify working tree files)."
            )

    return len(errors) == 0, errors, warnings


def run_self_test(manifest_path: Path = DEFAULT_MANIFEST) -> None:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    expected = manifest["checksumsSha256"]["sim_lab/releases/knowledge_v4.json"]
    src = (ROOT_DIR / "sim_lab" / "releases" / "knowledge_v4.json").read_bytes()
    lf_bytes = src.replace(b"\r\n", b"\n")
    crlf_bytes = lf_bytes.replace(b"\n", b"\r\n")

    with tempfile.TemporaryDirectory() as tmp:
        lf_file = Path(tmp) / "knowledge_v4_lf.json"
        crlf_file = Path(tmp) / "knowledge_v4_crlf.json"
        lf_file.write_bytes(lf_bytes)
        crlf_file.write_bytes(crlf_bytes)
        assert sha256_lf_file(lf_file) == expected, "LF checkout hash mismatch"
        assert sha256_lf_file(crlf_file) == expected, "CRLF checkout hash mismatch"

        # Simulate zip download (no .git): frozen release artifact passes, and a skip warning is emitted!
        zip_root = Path(tmp) / "zip_copy"
        rel_dir = zip_root / "sim_lab" / "releases"
        rel_dir.mkdir(parents=True, exist_ok=True)
        (rel_dir / "knowledge_v4.json").write_bytes(lf_bytes)
        zip_manifest = rel_dir / "manifest_v4.json"
        zip_manifest.write_bytes(manifest_path.read_bytes())
        z_ok, z_errs, z_warns = verify_manifest(zip_manifest, repo_root=zip_root)
        assert z_ok and not z_errs, f"Zip simulation failed: {z_errs}"
        assert any("skipped baseline source checksum verification" in w for w in z_warns), z_warns

    ok, errs, warns = verify_manifest(manifest_path)
    assert ok and not warns, f"Manifest verification failed: errs={errs}, warns={warns}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify LF-normalized SHA-256 release manifest checksums.")
    parser.add_argument("manifest", nargs="?", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--ref", default=None, help="Git ref to verify full baseline snapshot against")
    parser.add_argument("--working-tree-all", action="store_true", help="Verify every manifest entry against working tree")
    parser.add_argument("--self-test", action="store_true", help="Run LF & CRLF checkout self-test")
    args = parser.parse_args(argv)

    manifest_path = Path(args.manifest)
    if args.self_test:
        run_self_test(manifest_path)
        print("MANIFEST LF/CRLF VERIFICATION SELF-TEST PASSED")
        return 0

    ok, errors, warnings = verify_manifest(manifest_path, git_ref=args.ref, working_tree_all=args.working_tree_all)
    for warn in warnings:
        print(f"[WARN] {warn}", file=sys.stderr)
    if ok:
        print(f"[PASS] {manifest_path} (LF-normalized SHA-256 verified)")
        return 0
    for err in errors:
        print(f"[FAIL] {err}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
