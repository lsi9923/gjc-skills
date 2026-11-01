#!/usr/bin/env python3
"""Standard-library-only installer. Default is a write-free dry run.

python scripts/install_skill.py --install --backup-dir PATH
python scripts/install_skill.py --rollback PATH/manifest.json
--source, --target and repeated --route arguments support isolated testing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import uuid

HOME = Path.home()
DEFAULT_TARGET = HOME / ".codex/skills/maker-selling-register"
DEFAULT_ROUTES = [
    HOME / ".agents/skills/naver-coupang-register/SKILL.md",
    HOME / ".gjc/agent/skills/naver-coupang-register/SKILL.md",
    HOME / ".aside/u/0/skills/user/naver-coupang-register/SKILL.md",
]
BEGIN = "<!-- MAKER-SELLING-REGISTER:START -->"
END = "<!-- MAKER-SELLING-REGISTER:END -->"


def digest(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None


def safe_path(path):
    path = Path(os.path.abspath(path))
    for part in (path, *path.parents):
        if part.is_symlink() or getattr(part, "is_junction", lambda: False)():
            raise ValueError(f"Linked paths are not supported: {part}")
    return path


def read_optional(path):
    return path.read_bytes() if path.exists() else None


def route_bytes(original, target):
    text = original.decode("utf-8")
    newline = "\r\n" if "\r\n" in text else "\n"
    if text.count(BEGIN) != text.count(END) or text.count(BEGIN) > 1:
        raise ValueError("Malformed or duplicate Maker routing block")
    if BEGIN in text:
        start = text.index(BEGIN)
        end = text.index(END) + len(END)
        if text.index(END) < start:
            raise ValueError("Reversed Maker routing markers")
        if text[end:].startswith(newline):
            end += len(newline)
        text = text[:start] + text[end:]
    match = re.match(r"\ufeff?---\r?\n.*?\r?\n---(?:\r?\n|$)", text, re.S)
    if not match:
        raise ValueError("Routing SKILL.md must have YAML frontmatter")
    canonical = (target / "SKILL.md").as_posix()
    block = f"""{BEGIN}
## 속도 우선 기본 경로 — Maker 우선, 필수값만 게이트
- 네이버는 Maker Selling Helper의 실제 `maker_ui.json`을 기본 경로로 읽고 `maker_ui` 출처를 유지한다. F12 패킷 수집·terms 분석은 사용자가 요청한 경우에만 한다. Maker 데이터를 F12로 가장하지 않는다.
- 유효 조건은 실제 UI 캡처(file fixture 아님), 상품 핵심어와 일치하는 query, 같은 세션의 추출 세 가지다. 유효하지 않으면 "Maker 근거 무효"로 멈추고 F12로 묵시적 폴백하지 않는다.
- Maker 결과에서 상품명 후보·카테고리·고유 태그 10개를 사용한다. 태그는 실제 입력창에서 선택 가능한지 확인하고, 거부된 것만 원상품 사실이나 Maker 후보로 대체한다. 검색량·숨은 탭·전체 스키마 완성도는 등록 게이트가 아니다.
- Coupang 카테고리는 Wing live 검색의 상위 1~3개에서 경로·말단 ID를 확인해 상품과 맞는 선택 가능 후보를 고른다. 전체 taxonomy나 약 5.5만 행 분류표는 수집·비교하지 않는다. 후보가 맞지 않으면 검색어를 한 번 좁혀 재검색한다.
- Coupang 검색어 20개는 최대치이며 미달은 WARN이다. 플랫폼 길이·문자·홍보어·브랜드 유출 제한은 계속 BLOCK이다. 검색어 provenance JSON과 검색면 포화 조사는 기본 게이트가 아니다.
- 등록 필수값은 상품명·카테고리·가격·이미지·상세페이지·태그 및 live form/법률상 추가 필수값이다. 미확정 필수값만 해당 상품 제출을 막는다. 자체 브랜드 `끄롱마제` KIPRIS 조회는 생략하며 제3자 표장은 별도로 확인한다.
- 여러 상품은 준비를 연속 진행해 간결한 통합 확인표로 승인받는다. 확인표 승인 후 값이 바뀌면 재승인을 받는다. Claude 검토나 "등록해" 요청은 제출 승인이 아니다. 승인 뒤 순차 제출하고 판매자·공개 상태를 확인한다.
{END}
""".replace("\n", newline)
    return (text[:match.end()] + block + text[match.end():]).encode("utf-8")


def payload(source):
    source = safe_path(source)
    skill = safe_path(source / "SKILL.md")
    if not skill.is_file() or not skill.read_bytes().strip():
        raise ValueError(f"Canonical payload missing or empty: {skill}")
    text = skill.read_text(encoding="utf-8-sig")
    if not re.search(r"(?m)^name:\s*[\"']?maker-selling-register[\"']?\s*$", text):
        raise ValueError("Canonical SKILL.md name must be maker-selling-register")
    files = {"SKILL.md": skill.read_bytes()}
    for folder in ("scripts", "references", "assets", "tests"):
        root = source / folder
        if root.exists():
            safe_path(root)
            for item in sorted(root.rglob("*")):
                safe_path(item)
                if item.is_file() and "__pycache__" not in item.parts and item.suffix in {".py", ".js", ".cjs", ".md", ".json"}:
                    files[item.relative_to(source).as_posix()] = item.read_bytes()
    required = {"scripts/build_registration_evidence.py"}
    required.update(re.findall(r"\b(?:scripts|references|assets|tests)/[A-Za-z0-9_./-]+\.(?:py|js|cjs|md|json)\b", text))
    if "scripts/collect_fixture.cjs" in files or "scripts/collect_fixture.cjs" in required:
        required.update({"scripts/fixture_dom.cjs", "scripts/fixture_tree.py", "scripts/maker_ui_extract.js"})
    missing = sorted(name for name in required if not files.get(name, b"").strip())
    if missing:
        raise ValueError(f"Canonical payload missing or empty: {', '.join(missing)}")
    if not any(name.startswith("scripts/") and name.endswith(".js") and data.strip() for name, data in files.items()):
        raise ValueError("Canonical payload missing JavaScript UI collector")
    return source, files


def plan(source, target, routes):
    source, files = payload(source)
    target = safe_path(target)
    if source == target or source in target.parents or target in source.parents:
        raise ValueError("Source and target must be separate trees")
    routes = [safe_path(p) for p in routes]
    if len(set(routes)) != len(routes):
        raise ValueError("Duplicate routing path")
    writes = []
    for name, data in files.items():
        writes.append((safe_path(target / name), data))
    for route in routes:
        if target == route or target in route.parents or source in route.parents:
            raise ValueError("Routing path overlaps payload")
        writes.append((route, route_bytes(route.read_bytes(), target)))
    changes = [(p, read_optional(p), data) for p, data in writes if read_optional(p) != data]
    return target, routes, writes, changes


def atomic_write(path, data):
    fd, temp = tempfile.mkstemp(prefix=".maker-install-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def save_manifest(path, manifest):
    atomic_write(path, (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def install(source, target, routes, backup_dir, dry_run=False):
    target, routes, writes, changes = plan(source, target, routes)
    result = {"ok": True, "status": "dry_run" if dry_run else "unchanged", "target": str(target),
              "files": [{"path": str(p), "sha256": digest(data)} for p, data in writes],
              "changed": [str(p) for p, _, _ in changes]}
    if dry_run or not changes:
        return result
    backup_dir = safe_path(backup_dir)
    source = safe_path(source)
    if backup_dir == target or target in backup_dir.parents or backup_dir == source or source in backup_dir.parents:
        raise ValueError("Backups must be outside source and target")
    backup = backup_dir / uuid.uuid4().hex
    backup.mkdir(parents=True)
    entries = []
    dirs = set()
    for index, (path, before, after) in enumerate(changes):
        parent = path.parent
        while not parent.exists():
            dirs.add(parent)
            parent = parent.parent
        entry = {"path": str(path), "before_sha256": digest(before), "after_sha256": digest(after),
                 "backup": f"{index:04d}.bin" if before is not None else None}
        if before is not None:
            (backup / f"{index:04d}.bin").write_bytes(before)
        entries.append(entry)
    manifest = {"version": 1, "status": "prepared", "target": str(target),
                "routes": [str(p) for p in routes], "entries": entries,
                "created_dirs": [str(p) for p in sorted(dirs, key=lambda p: (len(p.parts), str(p)))]}
    manifest_path = backup / "manifest.json"
    save_manifest(manifest_path, manifest)
    try:
        for path, before, after in changes:
            safe_path(path)
            if read_optional(path) != before:
                raise ValueError(f"Concurrent change detected: {path}")
            path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(path, after)
        for path, data in writes:
            if path.read_bytes() != data:
                raise ValueError(f"Installed verification failed: {path}")
        manifest["status"] = "installed"
        save_manifest(manifest_path, manifest)
    except Exception as exc:
        raise ValueError(f"Install incomplete; recover using {manifest_path}: {exc}") from exc
    return dict(result, status="installed", manifest=str(manifest_path))


def rollback(manifest_path):
    manifest_path = safe_path(manifest_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("version") != 1 or manifest.get("status") not in {"prepared", "installed", "rolled_back"}:
        raise ValueError("Unsupported manifest")
    target = safe_path(manifest["target"])
    routes = {safe_path(p) for p in manifest["routes"]}
    pending = []
    seen = set()
    for entry in manifest["entries"]:
        path = safe_path(entry["path"])
        if (target not in path.parents and path not in routes) or path in seen:
            raise ValueError(f"Manifest path outside install scope or duplicated: {path}")
        seen.add(path)
        before = None
        if entry["before_sha256"] is not None:
            name = entry["backup"]
            if not isinstance(name, str) or not re.fullmatch(r"\d{4,}\.bin", name):
                raise ValueError("Invalid backup path")
            before = safe_path(manifest_path.parent / name).read_bytes()
            if digest(before) != entry["before_sha256"]:
                raise ValueError(f"Backup checksum mismatch: {path}")
        elif entry["backup"] is not None:
            raise ValueError("Unexpected backup for new file")
        current = read_optional(path)
        if digest(current) not in {entry["before_sha256"], entry["after_sha256"]}:
            raise ValueError(f"Refusing to overwrite later edits: {path}")
        if current != before:
            pending.append((path, current, before))
    dirs = [safe_path(p) for p in manifest["created_dirs"]]
    if any(not any(directory in p.parents for p in seen) for directory in dirs):
        raise ValueError("Invalid created directory in manifest")
    for path, current, before in reversed(pending):
        if read_optional(path) != current:
            raise ValueError(f"Concurrent change detected: {path}")
        if before is None:
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(path, before)
    for directory in sorted(dirs, key=lambda p: len(p.parts), reverse=True):
        if directory.is_dir() and not any(directory.iterdir()):
            directory.rmdir()
    if manifest["status"] != "rolled_back":
        manifest["status"] = "rolled_back"
        save_manifest(manifest_path, manifest)
    return {"ok": True, "status": "rolled_back", "restored": len(pending), "manifest": str(manifest_path)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--dry-run", action="store_true")
    actions.add_argument("--install", action="store_true")
    actions.add_argument("--validate", action="store_true", help="Validate installed payload bytes and routing")
    actions.add_argument("--rollback", type=Path, metavar="MANIFEST")
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--target", type=Path, default=DEFAULT_TARGET)
    parser.add_argument("--route", type=Path, action="append", help="Repeat for each route; replaces default routes")
    parser.add_argument("--backup-dir", type=Path, default=HOME / ".codex/backups/maker-selling-register")
    args = parser.parse_args(argv)
    try:
        if args.rollback:
            result = rollback(args.rollback)
        else:
            result = install(args.source, args.target, args.route if args.route is not None else DEFAULT_ROUTES,
                             args.backup_dir, dry_run=not args.install)
            if args.validate:
                if result["changed"]:
                    raise ValueError("Installed canonical payload or routing is missing/different: " + json.dumps(result["changed"]))
                result["status"] = "validated"
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
