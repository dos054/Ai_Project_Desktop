"""
JSON → PostgreSQL 마이그레이션 스크립트

실행: python migrate_json_to_db.py

전제 조건:
  - PostgreSQL 서버 실행 중
  - DB 생성 완료: createdb price_prediction
  - .env 파일에 DATABASE_URL 설정 (선택, 기본값 사용 가능)
"""

import csv
import json
import os
import sys
from datetime import datetime

# 프로젝트 루트를 import 경로에 추가
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from core.db_config import engine, SessionLocal
from core.models_db import (
    Base, Product, PriceHistory, ProductBenchmark,
    CpuMappingRule, GpuMappingRule,
)

BATCH_SIZE = 1000
BASE_DIR = _PROJECT_ROOT
DB_EXPORT_DIR = os.path.join(BASE_DIR, "data", "db_export")


def parse_datetime(val):
    """ISO 형식 문자열 → datetime 객체"""
    if not val:
        return None
    try:
        return datetime.fromisoformat(val.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None


def parse_date(val):
    """날짜 문자열 → date 객체"""
    dt = parse_datetime(val)
    return dt.date() if dt else None


def load_json(filename):
    path = os.path.join(DB_EXPORT_DIR, filename)
    print(f"  읽는 중: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def migrate_products(session):
    print("\n[1/6] products 마이그레이션...")
    data = load_json("danawa_new_db_products.json")
    objects = []
    for row in data:
        objects.append(Product(
            id=row["id"],
            product_code=str(row["product_code"]),
            name=row.get("name"),
            manufacturer=row.get("manufacturer"),
            category_id=row.get("category_id"),
            specifications=row.get("specifications"),
            registered_date=parse_datetime(row.get("registered_date")),
            created_at=parse_datetime(row.get("created_at")),
            updated_at=parse_datetime(row.get("updated_at")),
        ))
        if len(objects) >= BATCH_SIZE:
            session.bulk_save_objects(objects)
            session.flush()
            objects.clear()
    if objects:
        session.bulk_save_objects(objects)
    session.commit()
    count = session.query(Product).count()
    print(f"  → products: {count}건 저장")
    return count


def migrate_price_history(session):
    print("\n[2/6] price_history 마이그레이션...")
    data = load_json("danawa_new_db_price_history.json")
    objects = []
    for row in data:
        objects.append(PriceHistory(
            id=row["id"],
            product_id=row["product_id"],
            price=row["price"],
            crawled_date=parse_date(row.get("crawled_date")),
            created_at=parse_datetime(row.get("created_at")),
        ))
        if len(objects) >= BATCH_SIZE:
            session.bulk_save_objects(objects)
            session.flush()
            objects.clear()
    if objects:
        session.bulk_save_objects(objects)
    session.commit()
    count = session.query(PriceHistory).count()
    print(f"  → price_history: {count}건 저장")
    return count


def migrate_benchmarks(session):
    print("\n[3/6] product_benchmarks 마이그레이션...")
    data = load_json("danawa_new_db_product_benchmarks.json")
    objects = []
    for row in data:
        objects.append(ProductBenchmark(
            id=row["id"],
            product_id=row["product_id"],
            cpu_korean_name=row.get("cpu_korean_name"),
            cpu_english_name=row.get("cpu_english_name"),
            cpu_score=row.get("cpu_score"),
            gpu_korean_name=row.get("gpu_korean_name"),
            gpu_english_name=row.get("gpu_english_name"),
            gpu_score=row.get("gpu_score"),
            created_at=parse_datetime(row.get("created_at")),
        ))
        if len(objects) >= BATCH_SIZE:
            session.bulk_save_objects(objects)
            session.flush()
            objects.clear()
    if objects:
        session.bulk_save_objects(objects)
    session.commit()
    count = session.query(ProductBenchmark).count()
    print(f"  → product_benchmarks: {count}건 저장")
    return count


def migrate_cpu_mapping(session):
    print("\n[4/6] cpu_mapping_rules 마이그레이션...")
    data = load_json("danawa_new_db_cpu_mapping_rules_passmark.json")
    objects = []
    for row in data:
        cpu_mark = row.get("cpu_mark")
        if cpu_mark is not None:
            try:
                cpu_mark = int(cpu_mark)
            except (ValueError, TypeError):
                cpu_mark = None
        objects.append(CpuMappingRule(
            korean_name=row.get("korean_name"),
            english_name=row.get("english_name"),
            cpu_mark=cpu_mark,
            source=row.get("source"),
        ))
        if len(objects) >= BATCH_SIZE:
            session.bulk_save_objects(objects)
            session.flush()
            objects.clear()
    if objects:
        session.bulk_save_objects(objects)
    session.commit()
    count = session.query(CpuMappingRule).count()
    print(f"  → cpu_mapping_rules: {count}건 저장")
    return count


def migrate_gpu_mapping(session):
    print("\n[5/6] gpu_mapping_rules 마이그레이션 (CSV)...")
    csv_path = os.path.join(BASE_DIR, "data", "csv", "passmark_gpu_id.csv")
    print(f"  읽는 중: {csv_path}")
    objects = []
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            score_str = row.get("score", "").strip()
            try:
                score = int(float(score_str)) if score_str else None
            except (ValueError, TypeError):
                score = None
            objects.append(GpuMappingRule(
                gpu_name=row.get("gpu_name", "").strip(),
                score=score,
                price_usd=row.get("price_usd", "").strip() or None,
                gpu_id=row.get("gpu_id", "").strip() or None,
            ))
            if len(objects) >= BATCH_SIZE:
                session.bulk_save_objects(objects)
                session.flush()
                objects.clear()
    if objects:
        session.bulk_save_objects(objects)
    session.commit()
    count = session.query(GpuMappingRule).count()
    print(f"  → gpu_mapping_rules: {count}건 저장")
    return count


def main():
    print("=" * 60)
    print("JSON → PostgreSQL 마이그레이션 시작")
    print("=" * 60)

    # 테이블 생성
    print("\n테이블 생성 중...")
    Base.metadata.create_all(engine)
    print("  → 테이블 생성 완료")

    session = SessionLocal()
    try:
        counts = {}
        counts["products"] = migrate_products(session)
        counts["price_history"] = migrate_price_history(session)
        counts["product_benchmarks"] = migrate_benchmarks(session)
        counts["cpu_mapping_rules"] = migrate_cpu_mapping(session)
        counts["gpu_mapping_rules"] = migrate_gpu_mapping(session)

        print("\n" + "=" * 60)
        print("[6/6] 마이그레이션 결과 검증")
        print("=" * 60)
        for table, cnt in counts.items():
            print(f"  {table:30s} → {cnt:,}건")
        print("\n마이그레이션 완료!")

    except Exception as e:
        session.rollback()
        print(f"\n오류 발생: {e}")
        sys.exit(1)
    finally:
        session.close()


if __name__ == "__main__":
    main()
