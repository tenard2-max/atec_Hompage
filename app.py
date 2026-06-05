"""
AI 이미지 관리 시스템 v1 - Flask 앱

실행 방법:
1. pip install flask pillow
2. python app.py
3. 브라우저에서 http://127.0.0.1:5000 접속

초보자를 위한 구조 설명:
- app.py: Flask 화면과 API 주소를 관리합니다.
- database.py: SQLite DB(image.db)를 관리합니다.
- image_manager.py: 이미지 파일, 썸네일, 파일 이동을 관리합니다.
- templates/index.html: 화면 HTML입니다.
- static/app.css, static/app.js: 디자인과 브라우저 동작입니다.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from flask import Flask, jsonify, render_template, request, send_file, send_from_directory

import database
import image_manager


app = Flask(__name__)


@app.after_request
def add_live_server_headers(response):
    """Live Server로 연 정적 HTML에서도 Flask API를 호출할 수 있게 합니다."""
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
    return response


def parse_int(value: Any, default: int, minimum: int | None = None) -> int:
    """문자열 값을 안전하게 정수로 바꿉니다."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = default

    if minimum is not None:
        number = max(number, minimum)

    return number


def parse_id_list(payload: dict[str, Any]) -> list[int]:
    """JSON 요청에서 ids 값을 정수 리스트로 안전하게 변환합니다."""
    raw_ids = payload.get("ids", [])
    if not isinstance(raw_ids, list):
        return []

    ids: list[int] = []
    for raw_id in raw_ids:
        try:
            ids.append(int(raw_id))
        except (TypeError, ValueError):
            continue

    return ids


@app.route("/")
def index() -> str:
    """메인 화면을 보여줍니다."""
    return render_template(
        "index.html",
        statuses=image_manager.get_status_options(),
        app_title="ATEC 미래형 홈페이지 시스템 v2",
    )


@app.route("/image/<int:image_id>")
def image_file(image_id: int):
    """원본 이미지를 브라우저에 전송합니다."""
    path = image_manager.get_image_file(image_id)
    if not path:
        return jsonify({"error": "이미지를 찾을 수 없습니다."}), 404

    return send_file(path)


@app.route("/thumbnail/<int:image_id>")
def thumbnail_file(image_id: int):
    """썸네일 이미지를 브라우저에 전송합니다."""
    path = image_manager.create_thumbnail(image_id)
    if not path:
        return jsonify({"error": "썸네일을 만들 수 없습니다."}), 404

    return send_file(path, mimetype="image/jpeg")


@app.route("/KakaoTalk_20241007_152634342.jpg")
def hero_image_file():
    """Flask로 접속해도 Live Server와 같은 탑 메인 이미지를 제공합니다."""
    return send_from_directory(Path(__file__).resolve().parent, "KakaoTalk_20241007_152634342.jpg")


@app.route("/api/sync", methods=["POST"])
def api_sync():
    """
    이미지 폴더를 스캔하고 DB를 업데이트합니다.

    대용량 폴더에서는 시간이 걸릴 수 있으므로 버튼을 눌렀을 때 실행합니다.
    """
    result = image_manager.scan_images()
    return jsonify({"ok": True, **result})


@app.route("/api/images")
def api_images():
    """
    이미지 목록 API입니다.

    지원 쿼리:
    - status: new/working/done
    - q: 검색어
    - favorite: 1이면 즐겨찾기만
    - page: 페이지 번호
    - per_page: 한 번에 가져올 개수
    """
    status = request.args.get("status") or None
    query = request.args.get("q") or None
    favorite_only = request.args.get("favorite") == "1"
    page = parse_int(request.args.get("page"), default=1, minimum=1)
    per_page = parse_int(request.args.get("per_page"), default=60, minimum=1)
    per_page = min(per_page, 200)

    result = database.list_images(
        status=status,
        query=query,
        favorite_only=favorite_only,
        page=page,
        per_page=per_page,
    )
    return jsonify(result)


@app.route("/api/search")
def api_search():
    """검색 전용 API입니다. 파일명/태그/프롬프트/메모를 검색합니다."""
    query = request.args.get("q", "")
    status = request.args.get("status") or None
    page = parse_int(request.args.get("page"), default=1, minimum=1)
    per_page = parse_int(request.args.get("per_page"), default=60, minimum=1)
    per_page = min(per_page, 200)

    result = database.list_images(
        status=status,
        query=query,
        page=page,
        per_page=per_page,
    )
    return jsonify(result)


@app.route("/api/image/<int:image_id>")
def api_image_detail(image_id: int):
    """이미지 한 장의 상세 정보를 반환합니다."""
    image = database.get_image(image_id)
    if not image:
        return jsonify({"error": "이미지를 찾을 수 없습니다."}), 404

    return jsonify(image)


@app.route("/api/image/<int:image_id>", methods=["PUT"])
def api_update_image(image_id: int):
    """태그, 프롬프트, 메모를 수정합니다."""
    payload = request.get_json(silent=True) or {}

    ok = database.update_metadata(
        image_id=image_id,
        tags=str(payload.get("tags", "")),
        prompt=str(payload.get("prompt", "")),
        memo=str(payload.get("memo", "")),
    )
    if not ok:
        return jsonify({"error": "이미지를 찾을 수 없습니다."}), 404

    return jsonify({"ok": True})


@app.route("/api/favorite", methods=["POST"])
def api_favorite():
    """
    즐겨찾기 API입니다.

    요청 예:
    {"id": 1, "favorite": true}
    """
    payload = request.get_json(silent=True) or {}
    image_id = parse_int(payload.get("id"), default=0, minimum=0)
    favorite = bool(payload.get("favorite"))

    ok = database.set_favorite(image_id, favorite)
    if not ok:
        return jsonify({"error": "이미지를 찾을 수 없습니다."}), 404

    return jsonify({"ok": True, "id": image_id, "favorite": favorite})


@app.route("/api/cover", methods=["POST"])
def api_cover():
    """
    앨범별 대표 이미지 지정 API입니다.

    원본1/작업1/완성1을 각각 앨범처럼 보고, 폴더별 대표 이미지를 한 장 지정합니다.
    """
    payload = request.get_json(silent=True) or {}
    image_id = parse_int(payload.get("id"), default=0, minimum=0)

    ok = database.set_cover(image_id)
    if not ok:
        return jsonify({"error": "이미지를 찾을 수 없습니다."}), 404

    return jsonify({"ok": True, "id": image_id})


@app.route("/api/move", methods=["POST"])
def api_move():
    """선택한 이미지를 다른 칸반 상태로 일괄 이동합니다."""
    payload = request.get_json(silent=True) or {}
    ids = parse_id_list(payload)
    target_status = str(payload.get("target_status", ""))

    if not ids:
        return jsonify({"error": "선택된 이미지가 없습니다."}), 400

    if target_status not in image_manager.STATUS_CONFIG:
        return jsonify({"error": "이동 대상 상태가 올바르지 않습니다."}), 400

    result = image_manager.move_images(ids, target_status)
    return jsonify({"ok": True, **result})


@app.route("/api/delete", methods=["POST"])
def api_delete():
    """선택한 이미지 파일과 DB 정보를 삭제합니다."""
    payload = request.get_json(silent=True) or {}
    ids = parse_id_list(payload)

    if not ids:
        return jsonify({"error": "삭제할 이미지가 없습니다."}), 400

    result = image_manager.delete_images(ids)
    return jsonify({"ok": True, **result})


@app.route("/api/prepare-ai", methods=["POST"])
def api_prepare_ai():
    """선택한 이미지 경로 리스트를 AI 작업용 JSON 파일로 저장합니다."""
    payload = request.get_json(silent=True) or {}
    ids = parse_id_list(payload)

    if not ids:
        return jsonify({"error": "선택된 이미지가 없습니다."}), 400

    result = image_manager.create_ai_ready_json(ids)
    return jsonify({"ok": True, **result})


@app.route("/api/folders")
def api_folders():
    """프론트엔드에서 사용할 상태/폴더 매핑을 반환합니다."""
    return jsonify({"statuses": image_manager.get_status_options()})


@app.route("/api/stats")
def api_stats():
    """전체/상태별 개수, 진행률, 대표 이미지 정보를 반환합니다."""
    counts = database.get_status_counts()
    covers = database.get_cover_images()
    total = counts["total"]
    progress = round((counts["support"] / total) * 100, 1) if total else 0

    return jsonify(
        {
            "counts": counts,
            "progress": progress,
            "covers": covers,
        }
    )


def bootstrap() -> None:
    """앱 실행 전 필요한 DB와 폴더를 준비합니다."""
    database.init_db()
    image_manager.ensure_directories()


if __name__ == "__main__":
    bootstrap()
    app.run(host="127.0.0.1", port=5000, debug=True)
