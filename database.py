"""
AI 이미지 관리 시스템 v1 - SQLite 데이터베이스 모듈

이 파일은 image.db 파일을 만들고, 이미지 정보를 저장/조회/수정하는
함수들을 모아 둔 곳입니다.

초보자를 위한 설명:
- SQLite는 별도 서버 설치 없이 파일 하나(image.db)로 동작하는 데이터베이스입니다.
- Flask 앱이 이미지를 직접 매번 폴더에서 찾으면 10만장 이상일 때 느려집니다.
- 그래서 이미지 파일 정보는 DB에 저장하고, 화면은 DB를 빠르게 조회합니다.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "image.db"


def get_connection() -> sqlite3.Connection:
    """
    SQLite 연결을 만듭니다.

    row_factory를 sqlite3.Row로 설정하면 결과를 딕셔너리처럼 사용할 수 있어
    row["filename"] 형태로 읽을 수 있습니다.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """
    image.db와 images 테이블을 생성합니다.

    이미 테이블이 있으면 그대로 두고, 없는 컬럼은 ALTER TABLE로 추가합니다.
    이렇게 하면 나중에 기능이 추가되어도 기존 DB를 유지할 수 있습니다.
    """
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS images (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                filepath TEXT NOT NULL UNIQUE,
                folder TEXT NOT NULL,
                status TEXT DEFAULT 'company',
                width INTEGER,
                height INTEGER,
                created_at TEXT,
                tags TEXT DEFAULT '',
                prompt TEXT DEFAULT '',
                memo TEXT DEFAULT '',
                favorite INTEGER DEFAULT 0,
                is_cover INTEGER DEFAULT 0,
                thumbnail_path TEXT DEFAULT '',
                file_mtime REAL DEFAULT 0,
                file_size INTEGER DEFAULT 0
            )
            """
        )

        ensure_column(conn, "images", "favorite", "INTEGER DEFAULT 0")
        ensure_column(conn, "images", "is_cover", "INTEGER DEFAULT 0")
        ensure_column(conn, "images", "thumbnail_path", "TEXT DEFAULT ''")
        ensure_column(conn, "images", "file_mtime", "REAL DEFAULT 0")
        ensure_column(conn, "images", "file_size", "INTEGER DEFAULT 0")
        ensure_column(conn, "images", "status", "TEXT DEFAULT 'company'")
        conn.execute(
            """
            UPDATE images
            SET status = CASE folder
                WHEN '원본1' THEN 'company'
                WHEN '작업1' THEN 'board'
                WHEN '완성1' THEN 'support'
                WHEN '회사소개' THEN 'company'
                WHEN '게시판' THEN 'board'
                WHEN '고객센터' THEN 'support'
                ELSE COALESCE(status, 'company')
            END
            WHERE status IS NULL OR status = ''
            """
        )

        conn.execute("CREATE INDEX IF NOT EXISTS idx_images_folder ON images(folder)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_images_status ON images(status)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_images_filename ON images(filename)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_images_favorite ON images(favorite)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_images_cover ON images(is_cover)")
        conn.commit()


def ensure_column(
    conn: sqlite3.Connection,
    table_name: str,
    column_name: str,
    column_definition: str,
) -> None:
    """
    테이블에 특정 컬럼이 없으면 추가합니다.

    SQLite는 IF NOT EXISTS 방식의 ADD COLUMN을 지원하지 않으므로
    PRAGMA table_info로 현재 컬럼 목록을 확인합니다.
    """
    columns = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    existing_names = {column["name"] for column in columns}

    if column_name not in existing_names:
        conn.execute(
            f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_definition}"
        )


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    """sqlite3.Row를 일반 dict로 바꿉니다."""
    if row is None:
        return None
    return dict(row)


def upsert_image(image: dict[str, Any]) -> None:
    """
    이미지 정보를 DB에 저장합니다.

    filepath가 이미 있으면 기존 행을 업데이트하고,
    없으면 새 행을 추가합니다.
    """
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO images (
                filename, filepath, folder, status, width, height, created_at,
                tags, prompt, memo, favorite, is_cover,
                thumbnail_path, file_mtime, file_size
            )
            VALUES (
                :filename, :filepath, :folder, :status, :width, :height, :created_at,
                COALESCE(:tags, ''), COALESCE(:prompt, ''), COALESCE(:memo, ''),
                COALESCE(:favorite, 0), COALESCE(:is_cover, 0),
                COALESCE(:thumbnail_path, ''), :file_mtime, :file_size
            )
            ON CONFLICT(filepath) DO UPDATE SET
                filename = excluded.filename,
                folder = excluded.folder,
                status = excluded.status,
                width = excluded.width,
                height = excluded.height,
                created_at = excluded.created_at,
                file_mtime = excluded.file_mtime,
                file_size = excluded.file_size
            """
            ,
            image,
        )
        conn.commit()


def list_images(
    folder: str | None = None,
    status: str | None = None,
    query: str | None = None,
    favorite_only: bool = False,
    page: int = 1,
    per_page: int = 60,
) -> dict[str, Any]:
    """
    이미지 목록을 페이지 단위로 조회합니다.

    10만장 이상 이미지를 한 번에 전부 보내면 브라우저가 느려지므로
    page/per_page 방식으로 필요한 만큼만 가져옵니다.
    """
    conditions: list[str] = []
    params: dict[str, Any] = {}

    if folder:
        conditions.append("folder = :folder")
        params["folder"] = folder

    if status:
        conditions.append("status = :status")
        params["status"] = status

    if favorite_only:
        conditions.append("favorite = 1")

    if query:
        conditions.append(
            """
            (
                filename LIKE :query OR
                tags LIKE :query OR
                prompt LIKE :query OR
                memo LIKE :query
            )
            """
        )
        params["query"] = f"%{query}%"

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    offset = max(page - 1, 0) * per_page
    params["limit"] = per_page
    params["offset"] = offset

    with get_connection() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) AS count FROM images {where_sql}",
            params,
        ).fetchone()["count"]

        rows = conn.execute(
            f"""
            SELECT *
            FROM images
            {where_sql}
            ORDER BY is_cover DESC, favorite DESC, filename ASC
            LIMIT :limit OFFSET :offset
            """,
            params,
        ).fetchall()

    return {
        "items": [dict(row) for row in rows],
        "page": page,
        "per_page": per_page,
        "total": total,
    }


def get_status_counts() -> dict[str, int]:
    """칸반 상단에 표시할 상태별 이미지 개수를 계산합니다."""
    counts = {"company": 0, "board": 0, "support": 0}

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT status, COUNT(*) AS count
            FROM images
            GROUP BY status
            """
        ).fetchall()

    for row in rows:
        if row["status"] in counts:
            counts[row["status"]] = row["count"]

    counts["total"] = sum(counts.values())
    return counts


def get_cover_images() -> dict[str, dict[str, Any] | None]:
    """상태별 대표 이미지를 조회합니다."""
    covers: dict[str, dict[str, Any] | None] = {
        "company": None,
        "board": None,
        "support": None,
    }

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM images
            WHERE is_cover = 1
            ORDER BY filename ASC
            """
        ).fetchall()

    for row in rows:
        image = dict(row)
        if image["status"] in covers and covers[image["status"]] is None:
            covers[image["status"]] = image

    return covers


def get_image(image_id: int) -> dict[str, Any] | None:
    """id로 이미지 한 장을 조회합니다."""
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM images WHERE id = ?", (image_id,)).fetchone()
    return row_to_dict(row)


def update_metadata(image_id: int, tags: str, prompt: str, memo: str) -> bool:
    """태그, 프롬프트, 메모를 수정합니다."""
    with get_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE images
            SET tags = ?, prompt = ?, memo = ?
            WHERE id = ?
            """,
            (tags, prompt, memo, image_id),
        )
        conn.commit()
        return cursor.rowcount > 0


def set_favorite(image_id: int, favorite: bool) -> bool:
    """즐겨찾기 값을 저장합니다."""
    with get_connection() as conn:
        cursor = conn.execute(
            "UPDATE images SET favorite = ? WHERE id = ?",
            (1 if favorite else 0, image_id),
        )
        conn.commit()
        return cursor.rowcount > 0


def set_cover(image_id: int) -> bool:
    """
    앨범별 대표 이미지를 지정합니다.

    v2에서는 신규 이미지/작업 중/완료 상태를 각각 하나의 칸반 컬럼으로 봅니다.
    같은 status 안에서는 대표 이미지가 한 장만 유지되도록 처리합니다.
    """
    image = get_image(image_id)
    if not image:
        return False

    with get_connection() as conn:
        conn.execute("UPDATE images SET is_cover = 0 WHERE status = ?", (image["status"],))
        cursor = conn.execute("UPDATE images SET is_cover = 1 WHERE id = ?", (image_id,))
        conn.commit()
        return cursor.rowcount > 0


def update_image_location(
    image_id: int,
    filename: str,
    filepath: str,
    folder: str,
    status: str,
    file_mtime: float,
    file_size: int,
) -> bool:
    """이미지를 다른 상태로 이동한 뒤 DB 경로와 status를 함께 수정합니다."""
    with get_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE images
            SET filename = ?,
                filepath = ?,
                folder = ?,
                status = ?,
                file_mtime = ?,
                file_size = ?,
                thumbnail_path = ''
            WHERE id = ?
            """,
            (filename, filepath, folder, status, file_mtime, file_size, image_id),
        )
        conn.commit()
        return cursor.rowcount > 0


def delete_image(image_id: int) -> bool:
    """DB에서 이미지 정보를 삭제합니다."""
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM images WHERE id = ?", (image_id,))
        conn.commit()
        return cursor.rowcount > 0


def delete_missing_files(existing_filepaths: set[str]) -> int:
    """
    DB에는 있지만 실제 파일이 사라진 이미지 정보를 정리합니다.

    폴더 스캔 시 실제 존재하는 파일 경로 목록을 넘기면,
    그 목록에 없는 DB 행을 삭제합니다.
    """
    with get_connection() as conn:
        rows = conn.execute("SELECT id, filepath FROM images").fetchall()
        missing_ids = [
            row["id"] for row in rows if row["filepath"] not in existing_filepaths
        ]

        if missing_ids:
            placeholders = ",".join("?" for _ in missing_ids)
            conn.execute(f"DELETE FROM images WHERE id IN ({placeholders})", missing_ids)
            conn.commit()

    return len(missing_ids)
