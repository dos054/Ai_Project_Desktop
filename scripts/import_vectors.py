"""
벡터 임포트 스크립트
vectors.json 파일을 읽어서 Weaviate에 벌크 삽입

※ 팀원에게 vectors.json 파일을 받아서 실행하면
   이미지 없이도 바로 Weaviate에 넣을 수 있음

실행: python import_vectors.py
"""

import json
import os
import sys
import time
from pathlib import Path

# 프로젝트 루트를 import 경로에 추가
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.weaviate_manager import WeaviateManager

# 설정
BASE_DIR = _PROJECT_ROOT
VECTORS_FILE = BASE_DIR / "data" / "vectors.json"

BATCH_SIZE = 100  # Weaviate 배치 삽입 단위


def load_vectors():
    """벡터 파일 로드"""
    if not VECTORS_FILE.exists():
        print(f"Error: vectors.json not found: {VECTORS_FILE}")
        print("Please run create_vectors.py first or get the file from a teammate!")
        return None
    
    with open(VECTORS_FILE, 'r', encoding='utf-8') as f:
        vectors = json.load(f)
    
    print(f"Loaded {len(vectors)} vectors from file")
    return vectors


def main():
    print("=" * 60)
    print("📥 Vector Import to Weaviate")
    print("=" * 60)
    
    # 1. 벡터 파일 로드
    print("\n[1/3] Loading vectors from file...")
    vectors = load_vectors()
    
    if not vectors:
        return
    
    # 2. Weaviate 연결
    print("\n[2/3] Connecting to Weaviate...")
    weaviate_manager = WeaviateManager()
    
    # 스키마 생성 확인
    print("\n⚠️ This will DELETE existing data in Weaviate!")
    response = input("Continue? (yes/no): ")
    if response.lower() != 'yes':
        print("Aborted.")
        return
    
    weaviate_manager.create_schema()
    
    # 3. 벌크 삽입
    print(f"\n[3/3] Inserting {len(vectors)} vectors to Weaviate...")
    print("-" * 60)
    
    start_time = time.time()
    data_to_insert = []
    inserted_count = 0
    
    for product_id, data in vectors.items():
        data_to_insert.append({
            'product_id': product_id,
            'image_path': data['relative_path'],
            'vector': data['vector']
        })
        
        # 배치 삽입
        if len(data_to_insert) >= BATCH_SIZE:
            weaviate_manager.batch_insert(data_to_insert)
            inserted_count += len(data_to_insert)
            print(f"Inserted: {inserted_count}/{len(vectors)}")
            data_to_insert = []
    
    # 남은 데이터 삽입
    if data_to_insert:
        weaviate_manager.batch_insert(data_to_insert)
        inserted_count += len(data_to_insert)
    
    elapsed = time.time() - start_time
    
    # 결과 요약
    print("\n" + "=" * 60)
    print("✅ Import Complete!")
    print("=" * 60)
    print(f"Inserted: {inserted_count} vectors")
    print(f"Time: {elapsed:.1f}s")
    
    # 확인
    print("\n" + "-" * 60)
    weaviate_manager.count_objects()
    
    weaviate_manager.close()
    print("\nDone! 🎉")


if __name__ == "__main__":
    main()
