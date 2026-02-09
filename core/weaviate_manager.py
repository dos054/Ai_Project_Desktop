"""
Weaviate 벡터 DB 관리 모듈
- 스키마 생성
- 벡터 저장
- 유사도 검색
"""

import sys
import subprocess

# --- Python 3.13+ 호환성 수정: httpx 업그레이드 ---
# Python 3.13에서 cgi 모듈이 제거되어 구버전 httpx가 오류 발생
# weaviate import 전에 httpx를 최신 버전으로 업그레이드
def ensure_httpx_compatibility():
    import sys
    if sys.version_info < (3, 13):
        return  # Python 3.12 이하는 문제 없음
    
    try:
        import subprocess
        # pip show로 버전 확인 (import 없이)
        result = subprocess.run(
            [sys.executable, "-m", "pip", "show", "httpx"],
            capture_output=True, text=True
        )
        
        version_line = [l for l in result.stdout.split('\n') if l.startswith('Version:')]
        if version_line:
            version = version_line[0].split(':')[1].strip()
            major, minor = int(version.split('.')[0]), int(version.split('.')[1])
            
            if major == 0 and minor < 24:
                print(f"[Auto-fix] httpx {version} 업그레이드 중 (Python 3.13 호환성)...", file=sys.stderr)
                subprocess.check_call(
                    [sys.executable, "-m", "pip", "install", "--upgrade", "httpx"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )
                print("[Auto-fix] httpx 업그레이드 완료. 스크립트를 재시작합니다...", file=sys.stderr)
                # 재시작 대신 현재 프로세스에서 다시 시도
                import importlib
                import httpx
                importlib.reload(httpx)
    except Exception as e:
        print(f"[Auto-fix] httpx 호환성 체크 중 오류: {e}", file=sys.stderr)
        # 오류가 나도 계속 진행 시도

ensure_httpx_compatibility()

import weaviate
from weaviate.classes.config import Configure, Property, DataType
from weaviate.classes.query import Filter  # Filter import 추가
import os
from pathlib import Path

class WeaviateManager:
    def __init__(self, host="localhost", port=8081):
        """Weaviate 클라이언트 초기화"""
        url = f"http://{host}:{port}"
        print(f"Connecting to Weaviate at {url}...", file=sys.stderr)
        self.client = weaviate.connect_to_local(host=host, port=port)
        print("Connected to Weaviate", file=sys.stderr)
        self.collection_name = "ProductImage"
    
    def create_schema(self):
        """ProductImage 컬렉션 생성"""
        try:
            # 기존 컬렉션 삭제 (있으면)
            if self.client.collections.exists(self.collection_name):
                self.client.collections.delete(self.collection_name)
                print(f"Deleted existing collection: {self.collection_name}", file=sys.stderr)
            
            # 새 컬렉션 생성
            self.client.collections.create(
                name=self.collection_name,
                vectorizer_config=Configure.Vectorizer.none(),  # 우리가 직접 벡터 제공
                properties=[
                    Property(name="product_id", data_type=DataType.TEXT),  # INT -> TEXT 변경
                    Property(name="image_path", data_type=DataType.TEXT),
                    Property(name="image_name", data_type=DataType.TEXT),
                ]
            )
            print(f"Created collection: {self.collection_name}", file=sys.stderr)
            return True
        except Exception as e:
            print(f"Schema creation failed: {e}", file=sys.stderr)
            return False
    
    def insert_image(self, product_id, image_path, vector):
        """단일 이미지 벡터 저장"""
        try:
            collection = self.client.collections.get(self.collection_name)
            
            image_name = os.path.basename(image_path)
            
            collection.data.insert(
                properties={
                    "product_id": product_id,
                    "image_path": image_path,
                    "image_name": image_name,
                },
                vector=vector
            )
            
            print(f"✓ Inserted: {image_name} (ID: {product_id})", file=sys.stderr)
            return True
        except Exception as e:
            print(f"✗ Insert failed for {image_path}: {e}", file=sys.stderr)
            return False
    
    def batch_insert(self, data_list):
        """배치로 여러 이미지 저장
        data_list: [{'product_id': 1, 'image_path': '...', 'vector': [...]}]
        """
        collection = self.client.collections.get(self.collection_name)
        
        success_count = 0
        fail_count = 0
        
        with collection.batch.dynamic() as batch:
            for data in data_list:
                try:
                    image_name = os.path.basename(data['image_path'])
                    
                    batch.add_object(
                        properties={
                            "product_id": data['product_id'],
                            "image_path": data['image_path'],
                            "image_name": image_name,
                        },
                        vector=data['vector']
                    )
                    success_count += 1
                except Exception as e:
                    print(f"✗ Batch insert failed: {e}", file=sys.stderr)
                    fail_count += 1
        
        print(f"\nBatch insert completed: {success_count} success, {fail_count} failed", file=sys.stderr)
        return success_count, fail_count
    
    def search_similar(self, query_vector, limit=10, filter_ids=None):
        """벡터 유사도 검색 (필터 포함)"""
        try:
            collection = self.client.collections.get(self.collection_name)
            
            # 필터 조건 생성
            filters = None
            if filter_ids and len(filter_ids) > 0:
                filters = Filter.by_property("product_id").contains_any(filter_ids)
            
            response = collection.query.near_vector(
                near_vector=query_vector,
                limit=limit,
                filters=filters,
                return_metadata=['distance', 'certainty']
            )
            
            results = []
            for item in response.objects:
                distance = item.metadata.distance if hasattr(item.metadata, 'distance') else 0.5
                certainty = item.metadata.certainty if hasattr(item.metadata, 'certainty') else None
                
                # certainty가 있으면 사용, 없으면 distance로 계산
                if certainty is not None:
                    similarity = certainty
                else:
                    # distance는 0에 가까울수록 유사, 따라서 1-distance
                    similarity = max(0.0, min(1.0, 1 - distance))
                
                results.append({
                    'product_id': item.properties['product_id'],
                    'image_path': item.properties['image_path'],
                    'image_name': item.properties['image_name'],
                    'similarity': similarity,
                    'distance': distance  # 디버깅용
                })
            
            return results
        except Exception as e:
            print(f"Search failed: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc(file=sys.stderr)
            return []
    
    def get_vector_by_id(self, product_id):
        """product_id로 벡터 조회"""
        try:
            collection = self.client.collections.get(self.collection_name)
            
            response = collection.query.fetch_objects(
                filters=Filter.by_property("product_id").equal(product_id),
                limit=1,
                include_vector=True
            )
            
            if response.objects:
                vector = response.objects[0].vector
                # Weaviate v4는 {'default': [...]} 형태로 반환
                if isinstance(vector, dict) and 'default' in vector:
                    return vector['default']
                return vector
            else:
                print(f"No vector found for product_id: {product_id}", file=sys.stderr)
                return None
        except Exception as e:
            print(f"Get vector failed: {e}", file=sys.stderr)
            return None
    
    def count_objects(self):
        """저장된 객체 수 확인"""
        try:
            collection = self.client.collections.get(self.collection_name)
            result = collection.aggregate.over_all(total_count=True)
            count = result.total_count
            print(f"Total objects in {self.collection_name}: {count}", file=sys.stderr)
            return count
        except Exception as e:
            print(f"Count failed: {e}", file=sys.stderr)
            return 0
    
    def close(self):
        """연결 종료"""
        self.client.close()
        print("Weaviate connection closed", file=sys.stderr)


if __name__ == "__main__":
    # 테스트
    manager = WeaviateManager()
    
    # 스키마 생성
    manager.create_schema()
    
    # 테스트 데이터 삽입
    test_vector = [0.1] * 512  # CLIP 벡터 차원
    manager.insert_image(1, "test_image.jpg", test_vector)
    
    # 카운트 확인
    manager.count_objects()
    
    manager.close()
