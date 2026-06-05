"""
AI 이미지 관리 시스템 v1 - 이미지 파일 관리 모듈

이 파일은 실제 이미지 파일과 관련된 일을 담당합니다.

담당 기능:
- 원본1/작업1/완성1/thumbnail_cache 폴더 자동 생성
- 이미지 파일 스캔 후 image.db에 저장
- Pillow로 이미지 크기 읽기
- 필요한 썸네일만 캐시에 생성
- 선택 이미지 일괄 이동
- AI 작업 준비용 JSON 파일 생성
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps, UnidentifiedImageError

import database


BASE_DIR = Path(__file__).resolve().parent

# 화면에는 회사 홈페이지 섹션명을 보여주고, 실제 파일은 섹션별 폴더에 저장합니다.
STATUS_CONFIG = {
    "company": {
        "label": "회사 소개",
        "folder_name": "회사소개",
        "path": BASE_DIR / "회사소개",
    },
    "board": {
        "label": "게시판",
        "folder_name": "게시판",
        "path": BASE_DIR / "게시판",
    },
    "support": {
        "label": "고객센터",
        "folder_name": "고객센터",
        "path": BASE_DIR / "고객센터",
    },
}

# 이전 v1 API와 내부 코드 호환을 위해 실제 폴더명 매핑도 유지합니다.
IMAGE_FOLDERS = {
    config["folder_name"]: config["path"] for config in STATUS_CONFIG.values()
}

THUMBNAIL_DIR = BASE_DIR / "thumbnail_cache"
AI_READY_FILE = BASE_DIR / "ai_ready_images.json"

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}
THUMBNAIL_SIZE = (320, 320)


def ensure_directories() -> None:
    """앱 실행에 필요한 폴더들을 자동으로 생성합니다."""
    for config in STATUS_CONFIG.values():
        config["path"].mkdir(parents=True, exist_ok=True)
    THUMBNAIL_DIR.mkdir(parents=True, exist_ok=True)


def get_status_options() -> list[dict[str, str]]:
    """프론트엔드에서 칸반 컬럼을 만들 때 사용할 상태 목록을 반환합니다."""
    return [
        {
            "status": status,
            "label": str(config["label"]),
            "folder_name": str(config["folder_name"]),
        }
        for status, config in STATUS_CONFIG.items()
    ]


def is_supported_image(path: Path) -> bool:
    """지원하는 이미지 확장자인지 확인합니다."""
    return path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS


def get_image_size(path: Path) -> tuple[int, int]:
    """
    Pillow로 이미지 크기를 읽습니다.

    ImageOps.exif_transpose를 사용하는 이유:
    - 스마트폰 사진은 EXIF 회전 정보가 들어 있는 경우가 많습니다.
    - 이 정보를 반영해야 실제 보이는 방향 기준의 너비/높이를 얻을 수 있습니다.
    """
    with Image.open(path) as image:
        image = ImageOps.exif_transpose(image)
        return image.size


def scan_images() -> dict[str, int]:
    """
    원본1/작업1/완성1 폴더를 스캔하고 DB를 업데이트합니다.

    10만장 이상을 고려해 os.scandir를 사용합니다.
    os.scandir는 pathlib의 glob보다 파일 정보 접근이 빠른 편입니다.
    """
    ensure_directories()

    scanned = 0
    skipped = 0
    existing_filepaths: set[str] = set()

    for status, config in STATUS_CONFIG.items():
        folder_name = str(config["folder_name"])
        folder_path = Path(config["path"])

        for entry in os.scandir(folder_path):
            path = Path(entry.path)

            if not is_supported_image(path):
                continue

            try:
                stat = entry.stat()
                width, height = get_image_size(path)
                created_at = datetime.fromtimestamp(stat.st_ctime).isoformat(
                    timespec="seconds"
                )

                database.upsert_image(
                    {
                        "filename": path.name,
                        "filepath": str(path.resolve()),
                        "folder": folder_name,
                        "status": status,
                        "width": width,
                        "height": height,
                        "created_at": created_at,
                        "tags": "",
                        "prompt": "",
                        "memo": "",
                        "favorite": 0,
                        "is_cover": 0,
                        "thumbnail_path": "",
                        "file_mtime": stat.st_mtime,
                        "file_size": stat.st_size,
                    }
                )
                existing_filepaths.add(str(path.resolve()))
                scanned += 1
            except (OSError, UnidentifiedImageError):
                skipped += 1

    removed = database.delete_missing_files(existing_filepaths)

    return {
        "scanned": scanned,
        "skipped": skipped,
        "removed": removed,
    }


def get_thumbnail_path(image: dict[str, Any]) -> Path:
    """
    이미지 정보로 썸네일 캐시 경로를 만듭니다.

    파일 경로, 수정 시간, 크기를 해시로 묶어 이름을 만들면
    원본이 바뀌었을 때 다른 썸네일 파일이 생성되어 캐시 충돌을 줄일 수 있습니다.
    """
    key = f"{image['filepath']}|{image.get('file_mtime', 0)}|{image.get('file_size', 0)}"
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return THUMBNAIL_DIR / f"{digest}.jpg"


def create_thumbnail(image_id: int) -> Path | None:
    """
    썸네일 파일을 생성하거나 이미 있으면 기존 캐시를 반환합니다.

    목록 화면에서는 원본 이미지를 직접 보여주지 않고 작은 썸네일을 보여줍니다.
    이렇게 해야 이미지가 많아도 브라우저와 서버 부담이 줄어듭니다.
    """
    image = database.get_image(image_id)
    if not image:
        return None

    source_path = Path(image["filepath"])
    if not source_path.exists():
        return None

    thumbnail_path = get_thumbnail_path(image)
    if thumbnail_path.exists():
        return thumbnail_path

    THUMBNAIL_DIR.mkdir(parents=True, exist_ok=True)

    with Image.open(source_path) as img:
        img = ImageOps.exif_transpose(img)
        img.thumbnail(THUMBNAIL_SIZE)

        # JPEG는 투명도를 지원하지 않으므로 RGB로 변환합니다.
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")

        img.save(thumbnail_path, format="JPEG", quality=82, optimize=True)

    return thumbnail_path


def resolve_safe_target(status: str, filename: str) -> Path:
    """
    이동 대상 경로를 만듭니다.

    같은 이름의 파일이 이미 있으면 덮어쓰지 않고 _1, _2 번호를 붙입니다.
    """
    if status not in STATUS_CONFIG:
        raise ValueError(f"알 수 없는 상태입니다: {status}")

    target_dir = Path(STATUS_CONFIG[status]["path"])
    target_dir.mkdir(parents=True, exist_ok=True)

    source_name = Path(filename)
    candidate = target_dir / source_name.name
    counter = 1

    while candidate.exists():
        candidate = target_dir / f"{source_name.stem}_{counter}{source_name.suffix}"
        counter += 1

    return candidate


def move_images(image_ids: list[int], target_status: str) -> dict[str, Any]:
    """
    선택한 이미지들을 target_status에 연결된 실제 폴더로 일괄 이동합니다.

    성공/실패 목록을 따로 반환해서 화면에서 사용자에게 보여줄 수 있습니다.
    """
    moved: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []

    for image_id in image_ids:
        image = database.get_image(image_id)
        if not image:
            failed.append({"id": image_id, "reason": "DB에서 이미지를 찾지 못했습니다."})
            continue

        source_path = Path(image["filepath"])
        if not source_path.exists():
            failed.append({"id": image_id, "reason": "원본 파일이 존재하지 않습니다."})
            continue

        try:
            target_path = resolve_safe_target(target_status, source_path.name)
            shutil.move(str(source_path), str(target_path))
            stat = target_path.stat()
            target_folder = str(STATUS_CONFIG[target_status]["folder_name"])

            database.update_image_location(
                image_id=image_id,
                filename=target_path.name,
                filepath=str(target_path.resolve()),
                folder=target_folder,
                status=target_status,
                file_mtime=stat.st_mtime,
                file_size=stat.st_size,
            )
            moved.append({"id": image_id, "path": str(target_path.resolve())})
        except OSError as error:
            failed.append({"id": image_id, "reason": str(error)})

    return {"moved": moved, "failed": failed}


def delete_images(image_ids: list[int]) -> dict[str, Any]:
    """
    선택한 이미지들을 실제 파일과 DB에서 삭제합니다.

    삭제는 되돌릴 수 없으므로 프론트엔드에서 confirm을 띄운 뒤 호출합니다.
    """
    deleted: list[int] = []
    failed: list[dict[str, Any]] = []

    for image_id in image_ids:
        image = database.get_image(image_id)
        if not image:
            failed.append({"id": image_id, "reason": "DB에서 이미지를 찾지 못했습니다."})
            continue

        try:
            path = Path(image["filepath"])
            if path.exists():
                path.unlink()
            database.delete_image(image_id)
            deleted.append(image_id)
        except OSError as error:
            failed.append({"id": image_id, "reason": str(error)})

    return {"deleted": deleted, "failed": failed}


def create_ai_ready_json(image_ids: list[int]) -> dict[str, Any]:
    """
    선택한 이미지 경로 목록을 AI 작업용 JSON 파일로 저장합니다.

    저장 예시:
    [
      {"file": "001.png", "path": "D:/Images/001.png"}
    ]
    """
    payload: list[dict[str, str]] = []

    for image_id in image_ids:
        image = database.get_image(image_id)
        if not image:
            continue

        path = Path(image["filepath"])
        payload.append(
            {
                "file": image["filename"],
                "path": path.as_posix(),
            }
        )

    AI_READY_FILE.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return {
        "count": len(payload),
        "output": str(AI_READY_FILE.resolve()),
        "items": payload,
    }


def get_image_file(image_id: int) -> Path | None:
    """원본 이미지를 브라우저로 보낼 때 사용할 실제 파일 경로를 반환합니다."""
    image = database.get_image(image_id)
    if not image:
        return None

    path = Path(image["filepath"])
    if not path.exists():
        return None

    return path
