# -*- coding: utf-8 -*-
"""
로컬 이미지 → Weaviate 배치 인덱싱 (1회성 스크립트)

IMAGE_DIR 내 이미지를 CLIP 벡터화 → Weaviate에 저장
product_id = 파일명 (예: "20798351.jpg")

실행:
  1. docker-compose up -d  (Weaviate 시작)
  2. python batch_indexing_local.py
"""

import os
import sys

# 프로젝트 루트를 import 경로에 추가
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)
os.chdir(_PROJECT_ROOT)

# 팀원 scripts 디렉토리를 import 경로에 추가
_TEAM_SCRIPTS_DIR = os.path.join(_PROJECT_ROOT,
                                 'danawa_crawl_dataAnalysis-main', 'script_image1', 'scripts')
sys.path.insert(0, _TEAM_SCRIPTS_DIR)

from clip_processor import CLIPImageProcessor
from core.weaviate_manager import WeaviateManager

# ── 설정 ──
IMAGE_BASE_DIR = 'data/images'
WEAVIATE_PORT = 8081
REMOVE_BG = True
BATCH_SIZE = 16
IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}


def main():
    abs_base = os.path.abspath(IMAGE_BASE_DIR)
    if not os.path.isdir(abs_base):
        print(f"이미지 베이스 디렉토리 없음: {abs_base}")
        return

    # 모든 카테고리 디렉토리 수집
    category_dirs = sorted(
        d for d in os.listdir(abs_base)
        if os.path.isdir(os.path.join(abs_base, d)) and d.startswith('images_category_')
    )
    print(f"카테고리 {len(category_dirs)}개 발견: {category_dirs}")

    # CLIP 프로세서 초기화
    print("CLIP 모델 로딩...")
    clip = CLIPImageProcessor()

    # Weaviate 연결 + 스키마 재생성
    print(f"Weaviate 연결 (port={WEAVIATE_PORT})...")
    wm = WeaviateManager(port=WEAVIATE_PORT)
    print("스키마 생성 (기존 데이터 삭제됨)...")
    wm.create_schema()

    total_ok = total_fail = 0

    for cat_dir in category_dirs:
        abs_dir = os.path.join(abs_base, cat_dir)
        files = sorted(
            f for f in os.listdir(abs_dir)
            if os.path.splitext(f)[1].lower() in IMAGE_EXTENSIONS
        )
        print(f"\n[{cat_dir}] 이미지 {len(files)}개 처리 시작...")

        buf = []
        ok = fail = 0

        for i, fname in enumerate(files, 1):
            path = os.path.join(abs_dir, fname)
            result = clip.process_image(path, remove_bg=REMOVE_BG)

            if result['success']:
                buf.append({
                    'product_id': fname,
                    'image_path': path,
                    'vector': result['vector'],
                })
                ok += 1
            else:
                fail += 1
                print(f"  [{i}/{len(files)}] FAIL {fname}: {result['error']}")

            if len(buf) >= BATCH_SIZE:
                wm.batch_insert(buf)
                print(f"  [{cat_dir}] [{i}/{len(files)}] 배치 저장 완료 ({ok} ok / {fail} fail)")
                buf = []

        if buf:
            wm.batch_insert(buf)

        print(f"[{cat_dir}] 완료: 성공 {ok} / 실패 {fail}")
        total_ok += ok
        total_fail += fail

    print("=" * 50)
    print(f"전체 완료: 성공 {total_ok} / 실패 {total_fail} / 합계 {total_ok + total_fail}")
    wm.count_objects()
    wm.close()


if __name__ == '__main__':
    main()
