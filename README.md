# PC 지금 살까? - AI 가격 예측 시스템

데스크탑 PC의 적정 가격을 AI로 예측하고, 구매 타이밍을 추천하는 웹 서비스입니다.

## 시스템 구조

```
┌─────────────────────────────────────────────────────────────┐
│                        Frontend                              │
│  Flask (5000) ◄──────────────────────► Vue (8082)           │
│  - AI 가격 예측                         - 용도별 PC 추천      │
│  - 학습 데이터셋                                              │
└─────────────────┬───────────────────────────┬───────────────┘
                  │                           │
                  ▼                           ▼
┌─────────────────────────────┐  ┌─────────────────────────────┐
│   Spring Boot API (8083)    │  │    Weaviate (8081)          │
│   - 상품 목록/상세           │  │    - 이미지 벡터 검색        │
│   - 용도별 추천 API          │  │                             │
└─────────────────────────────┘  └─────────────────────────────┘
                  │
                  ▼
┌─────────────────────────────────────────────────────────────┐
│                    PostgreSQL Database                       │
│   price_prediction │ danawa_db │ danawa_new_db               │
└─────────────────────────────────────────────────────────────┘
```

## 주요 기능

- **AI 가격 예측**: 다나와 URL 입력 → 적정 가격 분석
- **구매 타이밍 추천**: 시세 추세 분석으로 구매/대기 판단
- **용도별 PC 추천**: 게이밍/사무용/영상편집 등 용도별 최적 PC 추천
- **이미지 유사도 검색**: 비슷한 외관의 PC 찾기

## 사전 요구사항

- Python 3.10+
- Node.js 18+
- Java 17+
- PostgreSQL 14+
- Docker (Weaviate용)
- Ollama (AI 추천 챗봇용)
- Chrome (크롤링용)

## 설치 방법

### 1. 저장소 클론

```bash
git clone <repository-url>
cd price_prediction_web
```

### 2. 환경 변수 설정

```bash
cp .env.example .env
```

`.env` 파일을 열어 DB 비밀번호를 수정합니다:

```env
# Flask 앱 (price_prediction DB)
DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/price_prediction

# Spring Boot (application.yml에서 별도 설정)
# → recommendService-main/script_image1/src/main/resources/application.yml
```

### 3. PostgreSQL 데이터베이스 설정

```bash
# 데이터베이스 3개 생성
createdb price_prediction   # Flask 앱용
createdb danawa_db          # Spring Boot (secondary)
createdb danawa_new_db      # Spring Boot (primary)
```

**방법 A: dump 파일로 복원** (추천 - 전체 데이터 포함)

```bash
psql danawa_db < data/dumps/danawa_db.dump
psql danawa_new_db < data/dumps/danawa_new_db.dump
```

**방법 B: JSON → DB 마이그레이션** (price_prediction DB용)

```bash
python scripts/migrate_json_to_db.py
```

이 스크립트는 `data/db_export/` 내 JSON 파일들을 `price_prediction` DB에 삽입합니다:
- products, price_history, product_benchmarks
- cpu_mapping_rules (JSON), gpu_mapping_rules (CSV)

### 4. Python 환경 설정

```bash
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 5. 모델 파일 배치

`models/` 폴더에 다음 파일들을 배치합니다 (별도 다운로드 또는 학습 필요):

```
models/
├── price_model_efn2_base.pth          # 가격 예측 모델 (base)
├── price_model_efn2_base_config.pkl
├── price_model_efn2_v1.pth            # 가격 예측 모델 (v1)
├── price_model_efn2_v1_config.pkl
├── price_model_efn2_v2.pth            # 가격 예측 모델 (v2)
├── price_model_efn2_v2_config.pkl
├── price_model_efn2_v3.pth            # 가격 예측 모델 (v3)
├── price_model_efn2_v3_config.pkl
├── trend_model.pkl                    # 시세 추세 모델
├── trend_model_config.pkl
└── trend_history_cache.pkl            # 히스토리 캐시
```

모델이 없으면 직접 학습할 수 있습니다:

```bash
# 가격 예측 모델 학습 (GPU 권장, 약 1~2시간)
python scripts/train_model_v2.py

# 추세 모델 학습 (CPU 가능, 약 5분)
python scripts/train_trend_model.py
```

### 6. 이미지 데이터 배치

`data/images/` 폴더에 상품 이미지를 배치합니다:

```
data/images/
└── images_category_112756/
    ├── 20798351.jpg
    ├── 20798352.jpg
    └── ...
```

### 7. Weaviate (Docker) 실행

```bash
docker-compose up -d
```

이미지 벡터 인덱싱 (최초 1회):

```bash
# 방법 A: vectors.json으로 임포트 (빠름)
python scripts/import_vectors.py

# 방법 B: 이미지에서 직접 CLIP 벡터 생성
python scripts/batch_indexing_local.py
```

### 8. Vue 프론트엔드 설정

```bash
cd recommendService-main/vue-main
npm install
cd ../..
```

### 9. Ollama 설치 (AI 추천 챗봇용)

[Ollama 공식 사이트](https://ollama.com)에서 설치 후:

```bash
# 모델 다운로드
ollama pull exaone3.5:7.8b
```

Spring Boot의 `application.yml`에 설정된 Ollama 포트는 `11435`입니다.
기본 포트(11434)와 다르므로, 실행 시 환경변수로 지정합니다:

```bash
# Windows
set OLLAMA_HOST=0.0.0.0:11435 && ollama serve

# Linux/Mac
OLLAMA_HOST=0.0.0.0:11435 ollama serve
```

### 10. Spring Boot 설정

`recommendService-main/script_image1/src/main/resources/application.yml`에서 DB 비밀번호를 수정합니다:

```yaml
spring:
  datasource:
    primary:
      jdbc-url: jdbc:postgresql://localhost:5432/danawa_new_db
      username: postgres
      password: YOUR_PASSWORD    # ← 수정
    secondary:
      jdbc-url: jdbc:postgresql://localhost:5432/danawa_db
      username: postgres
      password: YOUR_PASSWORD    # ← 수정
```

## 실행 방법

### 전체 서비스 시작 (5개)

```bash
# 1. Weaviate (이미 실행 중이면 생략)
docker-compose up -d

# 2. Ollama (새 터미널) - AI 추천 챗봇용
set OLLAMA_HOST=0.0.0.0:11435 && ollama serve

# 3. Flask 서버 (포트 5000) - 새 터미널
python web_app.py

# 4. Spring Boot 서버 (포트 8083) - 새 터미널
cd recommendService-main/script_image1
gradlew.bat bootRun    # Linux/Mac: ./gradlew bootRun

# 5. Vue 개발 서버 (포트 8082) - 새 터미널
cd recommendService-main/vue-main
npm run serve
```

## 접속 URL

| 서비스 | URL | 설명 |
|--------|-----|------|
| 메인 페이지 | http://localhost:5000 | AI 가격 예측 |
| 데이터셋 | http://localhost:5000/dataset | 학습 데이터 열람 |
| 용도별 추천 | http://localhost:8082 | PC 추천 (Vue) |
| 추천 API | http://localhost:8083 | Spring Boot API |

## 프로젝트 구조

```
price_prediction_web/
├── web_app.py                          # Flask 메인 앱 (엔트리포인트)
│
├── core/                               # 앱 핵심 모듈
│   ├── db_config.py                    #   DB 연결 설정
│   ├── models_db.py                    #   SQLAlchemy 모델 정의
│   ├── price_ai_model.py              #   AI 모델 아키텍처 (EfficientNet + Cross-Attention)
│   └── weaviate_manager.py            #   Weaviate 벡터 DB 클라이언트
│
├── scripts/                            # 1회성 실행 스크립트
│   ├── train_model_v2.py              #   가격 예측 모델 학습
│   ├── train_trend_model.py           #   시세 추세 모델 학습
│   ├── test_trend_accuracy.py         #   추세 모델 정확도 테스트
│   ├── batch_indexing_local.py        #   이미지 → Weaviate 인덱싱
│   ├── import_vectors.py              #   vectors.json → Weaviate 임포트
│   └── migrate_json_to_db.py          #   JSON → PostgreSQL 마이그레이션
│
├── models/                             # AI 모델 가중치 (.pth, .pkl)
├── data/                               # 데이터 파일
│   ├── csv/                            #   passmark_cpu_id.csv 등
│   ├── db_export/                      #   DB 내보내기 JSON 파일
│   ├── images/                         #   상품 이미지
│   │   └── images_category_112756/
│   ├── dumps/                          #   PostgreSQL 덤프 파일
│   └── vectors.json                    #   이미지 CLIP 벡터
│
├── templates/                          # Flask HTML 템플릿
│   ├── index.html
│   └── dataset.html
│
├── danawa_crawl_dataAnalysis-main/     # 팀원 크롤링/분석 코드 + Vue dist
├── recommendService-main/              # 용도별 추천 서비스 (Spring Boot + Vue)
│
├── docker-compose.yml                  # Weaviate Docker 설정
├── requirements.txt                    # Python 의존성
├── .env.example                        # 환경 변수 템플릿
└── .gitignore
```

## 기술 스택

### Backend
- **Flask** (Python) - 가격 예측 API, 웹 서버
- **Spring Boot** (Java) - 상품/추천 API
- **PostgreSQL** - 데이터베이스
- **Weaviate** - 벡터 검색 엔진

### Frontend
- **Vue 3** - 용도별 추천 UI
- **Vanilla JS** - Flask 템플릿

### AI/ML
- **PyTorch** - 가격 예측 모델 (4-Model Ensemble)
- **EfficientNet-B0** - 이미지 특징 추출
- **CLIP** - 이미지 벡터화 (유사도 검색)
- **KNN** - 시세 추세 예측 (유사 상품 패턴 매칭)

## 문제 해결

### DB 연결 오류
- PostgreSQL 서비스가 실행 중인지 확인
- `.env`의 `DATABASE_URL` 비밀번호 확인
- DB가 생성되어 있는지 확인: `psql -l`

### 모델 로드 실패
- `models/` 폴더에 .pth, .pkl 파일이 있는지 확인
- 모델이 없으면 `scripts/train_model_v2.py`로 학습

### Chrome 드라이버 오류
- Chrome 브라우저가 설치되어 있어야 합니다
- webdriver-manager가 자동으로 드라이버를 다운로드합니다

### CUDA 오류
- GPU가 없으면 자동으로 CPU 모드로 실행됩니다
- CUDA 버전과 PyTorch 버전이 맞는지 확인하세요

### Weaviate 연결 오류
- Docker Desktop이 실행 중인지 확인
- `docker-compose up -d` 실행
- 이미지 유사도 검색만 비활성화되고 나머지 기능은 정상 동작

## 라이선스

MIT License
