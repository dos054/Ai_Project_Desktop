# -*- coding: utf-8 -*-
"""
가격 예측 비교 웹 애플리케이션
- PostgreSQL DB 기반 데이터 로드
- 실제 가격 vs 예측 가격 비교
- 통계 대시보드
"""

from flask import Flask, render_template, jsonify, request, send_from_directory
import json
import os
import pickle
import pandas as pd
import numpy as np
import torch
from PIL import Image
from torchvision import transforms
import re
import requests
from bs4 import BeautifulSoup
from io import BytesIO
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from sqlalchemy import text
from core.db_config import get_db, engine
from core.models_db import CrawlResult

# 팀원 scripts 디렉토리를 sys.path에 추가 (weaviate_manager, clip_processor import용)
import sys
_SCRIPTS_DIR = os.path.join(os.path.dirname(__file__),
                            'danawa_crawl_dataAnalysis-main', 'script_image1', 'scripts')
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

# Weaviate 전역 변수
WEAVIATE_PORT = 8081
WEAVIATE_MANAGER = None

app = Flask(__name__)

# 설정
DEVICE = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
IMAGE_DIR = 'data/images/images_category_112756'

# Transform
transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
])

# 제조사 패턴
MANUFACTURER_PATTERNS = [
    ('한성컴퓨터', r'한성컴퓨터|한성'),
    ('주연테크', r'주연테크'),
    ('삼성전자', r'삼성전자|삼성'),
    ('HP', r'^HP\s|HP\s'),
    ('MSI', r'^MSI\s|MSI\s'),
    ('ASUS', r'^ASUS\s|ASUS\s|에이수스'),
    ('DELL', r'^DELL\s|DELL\s|델\s'),
    ('레노버', r'레노버|Lenovo'),
    ('LG전자', r'LG전자|LG\s'),
    ('GIGABYTE', r'GIGABYTE|기가바이트'),
    ('APPLE', r'^APPLE\s|애플|아이맥|맥미니|맥스튜디오'),
]

# 전역 데이터 캐시
DATA_CACHE = {
    'products': None,
    'prices': None,
    'benchmarks': None,
    'merged': None
}

# 추세 모델 관련 전역
TREND_DATA = None  # trend_model.pkl 전체
HISTORY_CACHE = {}  # product_code -> 실제 히스토리

# CPU/GPU 벤치마크 매핑 로드
CPU_BENCHMARK_MAP = {}
GPU_BENCHMARK_MAP = {}

def load_benchmark_maps():
    """벤치마크 매핑 데이터 로드 (PostgreSQL DB)"""
    global CPU_BENCHMARK_MAP, GPU_BENCHMARK_MAP

    # CPU 매핑 — DB에서 로드, 실패 시 JSON 폴백
    try:
        db = get_db()
        rows = db.execute(text("SELECT korean_name, cpu_mark FROM cpu_mapping_rules")).fetchall()
        db.close()
        for name, score in rows:
            if name and score:
                CPU_BENCHMARK_MAP[name.upper()] = int(score)
        print(f"  CPU 매핑 로드 (DB): {len(CPU_BENCHMARK_MAP)}개")
    except Exception as e:
        print(f"  CPU 매핑 DB 로드 실패: {e}, JSON 폴백 시도...")
        try:
            with open('data/db_export/danawa_new_db_cpu_mapping_rules_passmark.json', 'r', encoding='utf-8') as f:
                cpu_rules = json.load(f)
            for r in cpu_rules:
                name = r.get('korean_name', '')
                score = r.get('cpu_mark')
                if name and score:
                    CPU_BENCHMARK_MAP[name.upper()] = int(score)
            print(f"  CPU 매핑 로드 (JSON 폴백): {len(CPU_BENCHMARK_MAP)}개")
        except Exception as e2:
            print(f"  CPU 매핑 JSON 폴백도 실패: {e2}")

    # GPU 매핑 — DB에서 로드, 실패 시 CSV → 하드코딩 폴백
    try:
        db = get_db()
        rows = db.execute(text("SELECT gpu_name, score FROM gpu_mapping_rules")).fetchall()
        db.close()
        for gpu_name, score_val in rows:
            if not gpu_name or score_val is None:
                continue
            gpu_name = gpu_name.strip()
            score_val = int(score_val)
            short_name = gpu_name
            for prefix in ['GeForce ', 'Radeon ', 'Intel ', 'NVIDIA ']:
                short_name = short_name.replace(prefix, '')
            short_name = short_name.upper().strip()
            if short_name not in GPU_BENCHMARK_MAP:
                GPU_BENCHMARK_MAP[short_name] = score_val
            gpu_upper = gpu_name.upper().strip()
            if gpu_upper not in GPU_BENCHMARK_MAP:
                GPU_BENCHMARK_MAP[gpu_upper] = score_val
        print(f"  GPU 매핑 로드 (DB): {len(GPU_BENCHMARK_MAP)}개")
    except Exception as e:
        print(f"  GPU DB 로드 실패: {e}, CSV 폴백 시도...")
        try:
            import csv
            with open('data/csv/passmark_gpu_id.csv', 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    gpu_name = row['gpu_name'].strip()
                    score = row['score']
                    if gpu_name and score:
                        try:
                            score_val = int(float(score))
                        except (ValueError, TypeError):
                            continue
                        short_name = gpu_name
                        for prefix in ['GeForce ', 'Radeon ', 'Intel ', 'NVIDIA ']:
                            short_name = short_name.replace(prefix, '')
                        short_name = short_name.upper().strip()
                        if short_name not in GPU_BENCHMARK_MAP:
                            GPU_BENCHMARK_MAP[short_name] = score_val
                        gpu_upper = gpu_name.upper().strip()
                        if gpu_upper not in GPU_BENCHMARK_MAP:
                            GPU_BENCHMARK_MAP[gpu_upper] = score_val
            print(f"  GPU 매핑 로드 (CSV 폴백): {len(GPU_BENCHMARK_MAP)}개")
        except Exception as e2:
            print(f"  GPU CSV 폴백도 실패: {e2}")
            GPU_BENCHMARK_MAP = {
                'RTX 5090': 38830, 'RTX 5080': 35779, 'RTX 5070 TI': 32478,
                'RTX 5070': 28814, 'RTX 5060 TI': 22544, 'RTX 5060': 20779,
                'RTX 4090': 38107, 'RTX 4080 SUPER': 34224, 'RTX 4080': 34446,
                'RTX 4070 TI SUPER': 31837, 'RTX 4070 TI': 31576,
                'RTX 4070 SUPER': 29964, 'RTX 4070': 26914,
                'RTX 4060 TI': 22628, 'RTX 4060': 19538,
                'RTX 3060': 16953, 'RTX 3050': 12514,
                'GTX 1660 SUPER': 12690, 'GTX 1650': 7867,
                'RX 7900 XTX': 31318, 'RX 7800 XT': 24292,
                'RX 7600': 16551, 'RX 6600 XT': 16443,
                'ARC A770': 13351, 'ARC A750': 12615,
            }
            print(f"  GPU 하드코딩 폴백 매핑: {len(GPU_BENCHMARK_MAP)}개")

# 스펙 키 매핑 (크롤링 키 -> 학습 데이터 키)
SPEC_KEY_MAP = {
    'CPU 넘버': 'CPU 넘버',
    'CPU 시리즈': 'CPU 시리즈',
    'CPU 제조사': 'CPU 제조사',
    'CPU 종류': 'CPU 종류',
    'CPU 코드명': 'CPU 코드명',
    '그래픽카드': '그래픽 카드',
    '그래픽 카드': '그래픽 카드',
    'GPU': '그래픽 카드',
    '메모리': '메모리 용량',
    '메모리 용량': '메모리 용량',
    'RAM': '메모리 용량',
    'SSD': 'SSD 용량',
    'SSD용량': 'SSD 용량',
    'SSD 용량': 'SSD 용량',
    'HDD': 'HDD 용량',
    'HDD용량': 'HDD 용량',
    'HDD 용량': 'HDD 용량',
    '파워': '파워 용량',
    '파워용량': '파워 용량',
    '파워 용량': '파워 용량',
}

def get_cpu_score(name, specs):
    """상품명/스펙에서 CPU 점수 추출"""
    # 스펙에서 CPU 넘버 확인
    cpu_num = specs.get('CPU 넘버', '') or specs.get('CPU넘버', '')
    if cpu_num:
        cpu_upper = cpu_num.upper().strip()
        if cpu_upper in CPU_BENCHMARK_MAP:
            return CPU_BENCHMARK_MAP[cpu_upper]

    # 상품명에서 CPU 모델 추출 시도
    name_upper = name.upper()
    name_nospace = name_upper.replace(' ', '')
    for cpu_name, score in sorted(CPU_BENCHMARK_MAP.items(), key=lambda x: -len(x[0])):
        if cpu_name in name_upper or cpu_name.replace(' ', '') in name_nospace:
            return score

    return 0

def get_gpu_score(name, specs):
    """상품명/스펙에서 GPU 점수 추출"""
    # 스펙에서 그래픽 카드 확인 (다양한 키명 대응)
    gpu_name = specs.get('그래픽 카드', '') or specs.get('그래픽카드', '') or specs.get('VGA', '') or ''

    # 상품명 + 스펙 합쳐서 검색
    search_text = f"{name} {gpu_name}".upper()
    # 한글 접두사 제거 (지포스, 라데온 등)
    for kr_prefix in ['지포스 ', '지포스', '라데온 ', '라데온', '인텔 ', '인텔']:
        search_text = search_text.replace(kr_prefix.upper(), '')
    search_text_nospace = search_text.replace(' ', '')

    # 데스크탑 GPU 우선 매칭 (Laptop GPU 제외)
    desktop_gpus = []
    laptop_gpus = []
    for gpu, score in sorted(GPU_BENCHMARK_MAP.items(), key=lambda x: -len(x[0])):
        if 'LAPTOP' in gpu:
            laptop_gpus.append((gpu, score))
        else:
            desktop_gpus.append((gpu, score))

    # 데스크탑 먼저 매칭 시도
    for gpu, score in desktop_gpus:
        if gpu in search_text or gpu.replace(' ', '') in search_text_nospace:
            return score
    # 없으면 노트북 GPU 매칭
    for gpu, score in laptop_gpus:
        if gpu in search_text or gpu.replace(' ', '') in search_text_nospace:
            return score

    return 0

def map_spec_keys(specs):
    """크롤링된 스펙 키를 학습 데이터 키로 매핑"""
    mapped = {}
    for key, value in specs.items():
        mapped_key = SPEC_KEY_MAP.get(key, key)
        mapped[mapped_key] = value
    return mapped

# 앱 시작 시 벤치마크 매핑 로드
load_benchmark_maps()


def load_trend_data():
    """추세 모델 + 히스토리 캐시 로드"""
    global TREND_DATA, HISTORY_CACHE

    try:
        with open('models/trend_model.pkl', 'rb') as f:
            TREND_DATA = pickle.load(f)
        print(f"  추세 모델 로드 완료 (상품 {len(TREND_DATA['product_ids'])}개, K={TREND_DATA['K']})")
        val = TREND_DATA.get('validation', {})
        if val:
            print(f"  검증: 방향정확도 {val.get('direction_accuracy')}%, 변동률MAE {val.get('change_mae')}%p")
    except Exception as e:
        print(f"  추세 모델 로드 실패: {e}")
        print(f"  → train_trend_model.py를 먼저 실행하세요")

    try:
        with open('models/trend_history_cache.pkl', 'rb') as f:
            HISTORY_CACHE = pickle.load(f)
        print(f"  히스토리 캐시 로드: {len(HISTORY_CACHE)}개 상품")
    except Exception as e:
        print(f"  히스토리 캐시 로드 실패: {e}")


def build_trend_features(row, current_price, apply_scaling=True):
    """추세 예측용 피처 벡터 생성 (KNN 매칭용)

    Args:
        row: 상품 데이터
        current_price: 현재 가격
        apply_scaling: True면 글로벌 스케일러 적용 (fallback용), False면 원시 피처 반환
    """
    if not TREND_DATA:
        return None

    specs = row.get('specifications', {}) or {}

    def _extract_num(value):
        if not value:
            return 0
        value = str(value).replace(',', '')
        if 'TB' in value.upper():
            numbers = re.findall(r'[\d.]+', value)
            if numbers:
                return float(numbers[0]) * 1024
        numbers = re.findall(r'[\d.]+', value)
        if numbers:
            try:
                return float(numbers[0])
            except (ValueError, TypeError):
                return 0
        return 0

    def _price_cat(price):
        if price < 1000000: return 0
        elif price < 1500000: return 1
        elif price < 2000000: return 2
        elif price < 3000000: return 3
        return 4

    cpu_score = float(row.get('cpu_score', 0) or 0)
    gpu_score = float(row.get('gpu_score', 0) or 0)
    total_score = cpu_score + gpu_score
    perf_price = total_score / (current_price / 10000) if current_price > 0 else 0

    memory_gb = _extract_num(specs.get('메모리 용량', ''))
    ssd_gb = _extract_num(specs.get('SSD 용량', ''))
    hdd_gb = _extract_num(specs.get('HDD 용량', ''))
    power_w = _extract_num(specs.get('파워 출력', '') or specs.get('파워 용량', ''))

    le_cpu = TREND_DATA['le_cpu_type']
    le_gpu = TREND_DATA['le_gpu_type']
    le_mem = TREND_DATA['le_mem_type']
    le_form = TREND_DATA['le_form_type']

    cpu_type_val = str(specs.get('CPU 종류', '_MISSING_') or '_MISSING_')
    gpu_type_val = str(specs.get('그래픽 카드', '_MISSING_') or '_MISSING_')
    mem_type_val = str(specs.get('메모리 타입', '_MISSING_') or '_MISSING_')
    form_type_val = str(specs.get('형태', '_MISSING_') or '_MISSING_')

    cpu_enc = le_cpu.transform([cpu_type_val])[0] if cpu_type_val in le_cpu.classes_ else 0
    gpu_enc = le_gpu.transform([gpu_type_val])[0] if gpu_type_val in le_gpu.classes_ else 0
    mem_enc = le_mem.transform([mem_type_val])[0] if mem_type_val in le_mem.classes_ else 0
    form_enc = le_form.transform([form_type_val])[0] if form_type_val in le_form.classes_ else 0

    gpu_kind = str(specs.get('그래픽 종류', '') or '')
    has_ext_gpu = 1 if '외장' in gpu_kind else 0

    features = np.array([[
        current_price, _price_cat(current_price),
        cpu_score, gpu_score, perf_price,
        memory_gb, ssd_gb, hdd_gb, power_w,
        cpu_enc, gpu_enc, mem_enc, form_enc,
        has_ext_gpu,
    ]], dtype=np.float32)

    if not apply_scaling:
        return features

    return TREND_DATA['scaler'].transform(features)


def predict_trend(row, predicted_price, crawled_price=None):
    """
    유사 상품 패턴 매칭으로 시세 예측.

    핵심 로직:
    - DB 가격(1/10~11 기준) + 유사 상품 일평균 변동률 → 오늘 예측 가격
    - crawled_price가 있으면 (크롤링 실제 가격) 오늘 예측과 비교

    Args:
        row: 상품 데이터 (product_code, price=DB가격, specifications, cpu_score, gpu_score)
        predicted_price: AI 가격 예측값 (앙상블)
        crawled_price: 크롤링으로 얻은 오늘 실제 가격 (없으면 None)
    """
    from datetime import datetime, date

    product_code = str(row.get('product_code', ''))
    db_price = int(row.get('price', 0))  # DB에 저장된 가격 (1/10~11 기준)

    if db_price <= 0:
        return None

    def _price_cat(price):
        if price < 1000000: return 0
        elif price < 1500000: return 1
        elif price < 2000000: return 2
        elif price < 3000000: return 3
        return 4

    # 실제 히스토리가 있는 상품
    has_real = product_code in HISTORY_CACHE
    actual_history = HISTORY_CACHE.get(product_code)

    # KNN으로 유사 상품 매칭 → 일평균 변동률 구하기
    predicted_daily_rate = 0  # %/일
    predicted_trajectory = None
    similar_count = 0
    neighbor_indices = []

    if TREND_DATA:
        # 원시 피처 생성 (스케일링 전)
        raw_features = build_trend_features(row, db_price, apply_scaling=False)
        if raw_features is not None:
            pattern_matrix = TREND_DATA['pattern_matrix']
            daily_rates = TREND_DATA['daily_rates']
            dates = TREND_DATA['dates']

            price_cat = _price_cat(db_price)
            K = TREND_DATA.get('best_K_by_cat', {}).get(price_cat, TREND_DATA.get('K', 10))

            # 가격대별 KNN 사용 (카테고리 스케일러 + 피처 마스크 적용)
            cat_scalers = TREND_DATA.get('cat_scalers', {})
            cat_feature_masks = TREND_DATA.get('cat_feature_masks', {})

            if price_cat in TREND_DATA.get('knn_by_cat', {}) and price_cat in cat_scalers:
                knn_cat = TREND_DATA['knn_by_cat'][price_cat]
                cat_idx = TREND_DATA['cat_indices_map'][price_cat]
                # 피처 마스크 적용 후 카테고리 스케일러로 변환
                fmask = cat_feature_masks[price_cat]
                masked_features = raw_features[:, fmask]
                scaled_features = cat_scalers[price_cat].transform(masked_features)
                distances, indices = knn_cat.kneighbors(scaled_features)
                # cat 내 인덱스 → 원본 인덱스 매핑, 자기 자신 제외
                neighbor_indices = []
                neighbor_dists = []
                for j, idx_in_cat in enumerate(indices[0]):
                    orig_idx = cat_idx[idx_in_cat]
                    if TREND_DATA['product_codes'][orig_idx] != product_code:
                        neighbor_indices.append(orig_idx)
                        neighbor_dists.append(max(distances[0][j], 1e-6))
                    if len(neighbor_indices) >= K:
                        break
            else:
                # 전체 KNN fallback (글로벌 스케일러)
                features = TREND_DATA['scaler'].transform(raw_features)
                knn = TREND_DATA.get('knn_global') or TREND_DATA.get('knn')
                distances, indices = knn.kneighbors(features)
                neighbor_indices = []
                neighbor_dists = []
                for j, idx in enumerate(indices[0]):
                    if TREND_DATA['product_codes'][idx] != product_code:
                        neighbor_indices.append(idx)
                        neighbor_dists.append(max(distances[0][j], 1e-6))
                    if len(neighbor_indices) >= K:
                        break

            if neighbor_indices:
                # 거리 가중 평균
                weights = [1.0 / d for d in neighbor_dists]
                weight_sum = sum(weights)
                weights = [w / weight_sum for w in weights]

                # 이웃 daily_rate 윈저화: 이웃 내 극단값이 평균을 왜곡하는 것 방지
                nb_rates = np.array([float(daily_rates[idx]) for idx in neighbor_indices])
                if len(nb_rates) >= 4:
                    q1 = np.percentile(nb_rates, 25)
                    q3 = np.percentile(nb_rates, 75)
                    iqr = q3 - q1
                    clip_lo = q1 - 1.5 * iqr
                    clip_hi = q3 + 1.5 * iqr
                    nb_rates = np.clip(nb_rates, clip_lo, clip_hi)

                # 횡보 상품 + 소수 flat 이웃: flat 이웃 친화 가중
                # 이웃 대부분이 비횡보인데 소수 flat 이웃만 있을 때,
                # flat 이웃의 신호를 강화하여 과대예측 방지
                flat_th = TREND_DATA.get('flat_threshold', 0.05)
                nb_vols = TREND_DATA.get('volatilities')
                if nb_vols is not None and has_real and actual_history:
                    hist_prices = actual_history.get('prices', [])
                    if len(hist_prices) >= 2:
                        hist_mean = np.mean(hist_prices)
                        hist_cv = (np.std(hist_prices) / hist_mean * 100) if hist_mean > 0 else 0
                        if hist_cv < flat_th:
                            n_flat_nb = sum(1 for oi in neighbor_indices if float(nb_vols[oi]) < flat_th)
                            flat_ratio = n_flat_nb / len(neighbor_indices) if neighbor_indices else 0
                            # flat 이웃이 소수(10~50%)일 때만 부스트 적용
                            # 이웃 대부분 flat이면 이미 rate가 낮아 부스트 불필요
                            if 0 < flat_ratio <= 0.5:
                                FLAT_AFFINITY_BOOST = 3.0
                                for j_idx, orig_idx in enumerate(neighbor_indices):
                                    if float(nb_vols[orig_idx]) < flat_th:
                                        weights[j_idx] *= FLAT_AFFINITY_BOOST
                                weight_sum = sum(weights)
                                weights = [w / weight_sum for w in weights]

                # 유사 상품들의 가중 일평균 변동률
                predicted_daily_rate = sum(float(nb_rates[j]) * w for j, w in enumerate(weights))

                # 편향 보정 적용
                bias = TREND_DATA.get('bias_corrections', {}).get(price_cat, 0)
                predicted_daily_rate -= bias

                # 10일 궤적 (히스토리 기간)
                predicted_pattern = np.zeros(pattern_matrix.shape[1])
                for idx, w in zip(neighbor_indices, weights):
                    predicted_pattern += pattern_matrix[idx] * w

                predicted_trajectory = []
                for i, pct in enumerate(predicted_pattern):
                    pred_price = int(db_price * (1 + pct / 100))
                    predicted_trajectory.append({
                        'date': dates[i] if i < len(dates) else f'Day{i+1}',
                        'price': pred_price,
                        'change_pct': round(pct, 2),
                    })

                similar_count = len(neighbor_indices)

    # 유사 상품 상세 정보 수집
    similar_products = []
    if TREND_DATA and neighbor_indices:
        product_codes = TREND_DATA['product_codes']
        for idx in neighbor_indices[:10]:
            nb_code = str(product_codes[idx])
            nb_rate = float(daily_rates[idx])
            nb_hist = HISTORY_CACHE.get(nb_code, {})
            nb_price = nb_hist.get('prices', [None])[-1] if nb_hist else None
            # DATA_CACHE에서 상품명 조회
            nb_name = None
            if DATA_CACHE.get('merged') is not None:
                match = DATA_CACHE['merged'][DATA_CACHE['merged']['product_code'] == nb_code]
                if len(match) > 0:
                    nb_name = match.iloc[0].get('name', '')
                    if nb_price is None:
                        nb_price = int(match.iloc[0].get('price', 0))
            similar_products.append({
                'product_code': nb_code,
                'name': nb_name or nb_code,
                'price': int(nb_price) if nb_price else None,
                'daily_rate': round(nb_rate, 4),
            })

    # --- 변동률 0 불확실성 감지 ---
    is_flat = False
    confidence = 'high'
    confidence_score = 1.0  # 1.0 = 최고 신뢰, 0.0 = 최저 신뢰
    uncertainty_range = None  # (lower_price, upper_price)
    uncertainty_multiplier = 1.0  # 불확실성 범위 배율

    if TREND_DATA and has_real and actual_history:
        # 실제 히스토리의 변동성으로 횡보 판정
        hist_prices = actual_history['prices']
        if len(hist_prices) >= 2:
            hist_mean = np.mean(hist_prices)
            hist_cv = (np.std(hist_prices) / hist_mean * 100) if hist_mean > 0 else 0
            flat_threshold = TREND_DATA.get('flat_threshold', 0.05)
            is_flat = hist_cv < flat_threshold
    elif TREND_DATA and similar_count > 0:
        # 히스토리 없는 상품: KNN 이웃들의 변동성으로 간접 판정
        volatilities = TREND_DATA.get('volatilities')
        if volatilities is not None and neighbor_indices:
            avg_neighbor_vol = np.mean([volatilities[idx] for idx in neighbor_indices])
            flat_threshold = TREND_DATA.get('flat_threshold', 0.05)
            is_flat = avg_neighbor_vol < flat_threshold

    if is_flat and TREND_DATA:
        price_cat = _price_cat(db_price)
        cat_ref = TREND_DATA.get('cat_uncertainty_ref', {}).get(price_cat, {})
        cat_avg_rate = cat_ref.get('avg_abs_daily_rate', 0.5)
        cat_p75_rate = cat_ref.get('p75_abs_daily_rate', 0.7)

        # 횡보 상품 전략:
        # 1) 이웃 윈저화가 이상치를 제거한 뒤의 rate 기준
        # 2) 이웃 구성에 따라 소폭 블렌딩 + 불확실성 범위 확대
        volatilities = TREND_DATA.get('volatilities')
        flat_threshold = TREND_DATA.get('flat_threshold', 0.05)
        uncertainty_multiplier = 1.0

        if volatilities is not None and neighbor_indices:
            nb_vols = [float(volatilities[idx]) for idx in neighbor_indices]
            flat_neighbor_ratio = sum(1 for v in nb_vols if v < flat_threshold) / len(nb_vols)

            if flat_neighbor_ratio > 0.7:
                # 이웃 대부분 횡보 → 횡보 유지 가능성 높음
                blend_alpha = 0.0  # 블렌딩 없음
                uncertainty_multiplier = 1.0
                confidence_score = 0.6
                confidence = 'medium'
            elif flat_neighbor_ratio > 0.4:
                # 이웃 혼재 → 소폭 블렌딩 + 불확실성 확대
                blend_alpha = 0.15
                uncertainty_multiplier = 1.5
                confidence_score = 0.4
                confidence = 'low'
            else:
                # 이웃 대부분 변동 → 적당한 블렌딩 + 불확실성 최대
                blend_alpha = 0.25
                uncertainty_multiplier = 2.0
                confidence_score = 0.3
                confidence = 'low'
        else:
            blend_alpha = 0.15
            confidence_score = 0.4
            confidence = 'low'

        if blend_alpha > 0:
            blended = predicted_daily_rate * (1 - blend_alpha) + cat_avg_rate * blend_alpha
            if predicted_daily_rate < 0:
                blended = -abs(blended)
            predicted_daily_rate = blended

    # --- 오늘 가격 외삽 ---
    today = date.today()
    last_hist_date_str = TREND_DATA.get('last_history_date', '2026-01-11') if TREND_DATA else '2026-01-11'
    last_hist_date = datetime.strptime(last_hist_date_str, '%Y-%m-%d').date()
    days_since = (today - last_hist_date).days  # 히스토리 마지막 날 이후 경과일

    # DB 가격 기준으로 오늘 예측 가격 계산
    # 히스토리 10일 동안의 변동 + 이후 경과일 × 감쇠된 일평균 변동률
    # 외삽 감쇠: 경과일이 길수록 daily_rate 신뢰도 하락 → 지수 감쇠 적용
    DECAY_RATE = 0.95  # 하루당 5% 감쇠
    if days_since > 0:
        # 감쇠된 누적 변동률 = rate * (0.95^1 + 0.95^2 + ... + 0.95^days)
        # = rate * 0.95 * (1 - 0.95^days) / (1 - 0.95)
        damped_sum = predicted_daily_rate * DECAY_RATE * (1 - DECAY_RATE ** days_since) / (1 - DECAY_RATE)
    else:
        damped_sum = 0

    if predicted_trajectory:
        hist_end_change = predicted_trajectory[-1]['change_pct']
        extrapolated_change = hist_end_change + damped_sum
    else:
        hist_end_change = 0
        extrapolated_change = damped_sum

    today_predicted_price = int(db_price * (1 + extrapolated_change / 100))

    # --- 횡보 상품 AI 블렌딩 ---
    # 횡보 상품의 KNN은 이웃 변동률 평균 → 시장 급등 반영 못함
    # AI 모델(스펙 기반)이 급등을 더 잘 포착하므로, 괴리가 클 때 AI 쪽으로 보정
    # 안전장치: AI 예측이 DB가격 대비 1.5배 이내일 때만 (과대예측 차단)
    if is_flat and predicted_price and predicted_price > 0 and today_predicted_price > 0 and db_price > 0:
        ai_div = abs(predicted_price - today_predicted_price) / today_predicted_price * 100
        ai_ratio = predicted_price / db_price
        AI_BLEND_DIV_TH = 15   # 15% 이상 괴리 시 블렌딩 시작
        AI_BLEND_MAX = 0.6     # 최대 60% AI 반영
        AI_RATIO_LIMIT = 1.5   # AI 예측이 DB가격의 1.5배 이내만 허용
        if ai_div > AI_BLEND_DIV_TH and 0.5 < ai_ratio < AI_RATIO_LIMIT:
            blend_r = min(AI_BLEND_MAX, (ai_div - AI_BLEND_DIV_TH) / 30)
            today_predicted_price = int(
                today_predicted_price * (1 - blend_r) + predicted_price * blend_r
            )
            # 블렌딩 후 extrapolated_change 재계산 (방향 판단에 반영)
            extrapolated_change = (today_predicted_price - db_price) / db_price * 100

    # 불확실성 범위 계산
    if is_flat and TREND_DATA:
        price_cat = _price_cat(db_price)
        cat_ref = TREND_DATA.get('cat_uncertainty_ref', {}).get(price_cat, {})
        cat_p75_rate = cat_ref.get('p75_abs_daily_rate', 0.7)
        unc_mult = uncertainty_multiplier
        # 횡보 상품의 불확실성: 카테고리 p75 daily rate × 경과일 (감쇠) × 배율
        if days_since > 0:
            unc_sum = cat_p75_rate * unc_mult * DECAY_RATE * (1 - DECAY_RATE ** days_since) / (1 - DECAY_RATE)
        else:
            unc_sum = cat_p75_rate * unc_mult * 10  # 히스토리 10일 기준
        lower_price = int(db_price * (1 - unc_sum / 100))
        upper_price = int(db_price * (1 + unc_sum / 100))
        uncertainty_range = (lower_price, upper_price)
    elif days_since > 14:
        # 비횡보도 외삽 거리 길면 신뢰도 하락
        confidence_score = min(confidence_score, max(0.5, 1.0 - (days_since - 14) * 0.03))
        if confidence_score < 0.7:
            confidence = 'medium'

    # 방향 판단
    if extrapolated_change > 2:
        direction = 'up'
    elif extrapolated_change < -2:
        direction = 'down'
    else:
        direction = 'stable'

    # 변동성
    if predicted_trajectory:
        pred_prices = [t['price'] for t in predicted_trajectory]
        mean_p = np.mean(pred_prices)
        volatility = round((np.std(pred_prices) / mean_p * 100) if mean_p > 0 else 0, 2)
    else:
        volatility = 0

    # 편향 보정 정보
    bias_applied = 0
    if TREND_DATA:
        bias_applied = round(TREND_DATA.get('bias_corrections', {}).get(_price_cat(db_price), 0), 4)

    trend = {
        'direction': direction,
        'has_real_data': has_real,
        'predicted_trajectory': predicted_trajectory,
        'similar_count': similar_count,
        'similar_products': similar_products,
        'daily_rate': round(predicted_daily_rate, 4),
        'days_since_history': days_since,
        'db_price': db_price,
        'today_predicted_price': today_predicted_price,
        'total_predicted_change_pct': round(extrapolated_change, 2),
        'volatility': volatility,
        'price_category': _price_cat(db_price),
        'bias_correction': bias_applied,
        # 불확실성 정보
        'is_flat_history': bool(is_flat),
        'confidence': confidence,
        'confidence_score': round(float(confidence_score), 2),
    }

    # 불확실성 범위
    if uncertainty_range:
        trend['uncertainty_range'] = {
            'lower': uncertainty_range[0],
            'upper': uncertainty_range[1],
            'note': '횡보 이력으로 예측 불확실성 높음 — 실제 가격이 이 범위 내에서 변동 가능',
        }

    # 실제 히스토리가 있으면 같이 반환
    if has_real and actual_history:
        trend['actual_history'] = [
            {'date': d, 'price': p}
            for d, p in zip(actual_history['dates'], actual_history['prices'])
        ]
        trend['actual_change_pct'] = actual_history['total_change_pct']

    # 크롤링 가격과 비교
    if crawled_price and crawled_price > 0:
        trend['crawled_price'] = crawled_price
        price_diff = crawled_price - today_predicted_price
        trend['trend_error'] = round(abs(price_diff) / crawled_price * 100, 1)
        trend['trend_diff'] = price_diff
        actual_change_from_db = round((crawled_price - db_price) / db_price * 100, 2)
        trend['actual_change_from_db'] = actual_change_from_db

    # 구매 추천 로직 (±5% 이내는 적정 수준으로 판단)
    if predicted_price and db_price > 0:
        actual_p = crawled_price if crawled_price else db_price
        diff_pct = (actual_p - predicted_price) / predicted_price * 100  # 양수=비쌈, 음수=저렴
        if direction == 'down':
            trend['recommendation'] = '가격 하락 중, 대기 추천'
            trend['rec_type'] = 'wait'
        elif direction == 'up' and diff_pct < -5:
            trend['recommendation'] = '가격 상승 중, 빠른 구매 추천'
            trend['rec_type'] = 'buy'
        elif direction == 'up' and diff_pct <= 5:
            trend['recommendation'] = '가격 상승 중, 적정 수준'
            trend['rec_type'] = 'neutral'
        elif diff_pct < -5:
            trend['recommendation'] = '적정가 대비 저렴, 구매 적기'
            trend['rec_type'] = 'buy'
        elif diff_pct > 5:
            trend['recommendation'] = '적정가 대비 비쌈, 대기 추천'
            trend['rec_type'] = 'wait'
        else:
            trend['recommendation'] = '적정 수준의 가격입니다'
            trend['rec_type'] = 'neutral'
    else:
        trend['recommendation'] = '추세 분석 완료'
        trend['rec_type'] = 'neutral'

    return trend


# 추세 모델 로드
print("추세 모델 로딩 중...")
load_trend_data()


def _load_from_json_fallback():
    """DB 연결 실패 시 기존 JSON 파일에서 데이터 로드"""
    print("JSON 폴백 데이터 로딩 중...")

    with open('data/db_export/danawa_new_db_products.json', 'r', encoding='utf-8') as f:
        products_df = pd.DataFrame(json.load(f))
    with open('data/db_export/danawa_new_db_price_history.json', 'r', encoding='utf-8') as f:
        price_df = pd.DataFrame(json.load(f))
    with open('data/db_export/danawa_new_db_product_benchmarks.json', 'r', encoding='utf-8') as f:
        benchmark_df = pd.DataFrame(json.load(f))

    products_df = products_df[products_df['category_id'] == 112756].copy()
    price_df = price_df.drop_duplicates(subset=['product_id'], keep='first')
    df = products_df.merge(price_df[['product_id', 'price']], left_on='id', right_on='product_id', how='left')
    df = df[df['price'] > 0]
    df = df.merge(benchmark_df[['product_id', 'cpu_score', 'gpu_score']],
                  left_on='id', right_on='product_id', how='left', suffixes=('', '_bench'))
    df['cpu_score'] = df['cpu_score'].fillna(0)
    df['gpu_score'] = df['gpu_score'].fillna(0)
    df = df[(df['price'] >= 500000) & (df['price'] < 10000000)]
    return df


def load_data_from_db():
    """PostgreSQL DB에서 데이터 로드 (실패 시 JSON 폴백)"""
    global DATA_CACHE

    if DATA_CACHE['merged'] is not None:
        return DATA_CACHE['merged']

    df = None

    # 1차: DB에서 로드 시도
    try:
        print("DB 데이터 로딩 중...")
        query = text("""
            SELECT DISTINCT ON (p.id)
                p.id, p.product_code, p.name, p.specifications,
                p.manufacturer, p.category_id, p.registered_date,
                ph.price,
                COALESCE(pb.cpu_score, 0) AS cpu_score,
                COALESCE(pb.gpu_score, 0) AS gpu_score
            FROM products p
            INNER JOIN price_history ph ON p.id = ph.product_id
            LEFT JOIN product_benchmarks pb ON p.id = pb.product_id
            WHERE p.category_id = 112756
              AND ph.price BETWEEN 500000 AND 9999999
            ORDER BY p.id, ph.crawled_date DESC
        """)
        df = pd.read_sql(query, engine)

        if len(df) > 0 and isinstance(df['specifications'].iloc[0], str):
            df['specifications'] = df['specifications'].apply(
                lambda x: json.loads(x) if isinstance(x, str) else x
            )
        print(f"  DB에서 {len(df)}건 로드 성공")
    except Exception as e:
        print(f"  DB 로드 실패: {e}")
        df = None

    # 2차: DB 실패 시 JSON 폴백
    if df is None or len(df) == 0:
        try:
            df = _load_from_json_fallback()
            print(f"  JSON 폴백에서 {len(df)}건 로드 성공")
        except Exception as e2:
            print(f"  JSON 폴백도 실패: {e2}")
            return pd.DataFrame()

    # 공통 후처리
    df['has_image'] = df['product_code'].apply(
        lambda x: os.path.exists(os.path.join(IMAGE_DIR, str(x) + '.jpg'))
    )
    df['is_overseas'] = df['name'].str.contains('해외|직구|글로벌', na=False, case=False)
    df = df[~df['is_overseas']]
    df['extracted_manufacturer'] = df['name'].apply(extract_manufacturer)

    print(f"총 {len(df)}개 상품 로드됨 (이미지 있는 상품: {df['has_image'].sum()}개)")

    DATA_CACHE['merged'] = df
    return df


def extract_numeric(value):
    if pd.isna(value) or value is None:
        return None
    value = str(value).replace(',', '')
    if 'TB' in value.upper():
        numbers = re.findall(r'[\d.]+', value)
        if numbers:
            return float(numbers[0]) * 1024
    numbers = re.findall(r'[\d.]+', value)
    if numbers:
        try:
            return float(numbers[0])
        except:
            return None
    return None


def extract_manufacturer(name):
    if not name:
        return 'OTHER'
    for mfr, pattern in MANUFACTURER_PATTERNS:
        if re.search(pattern, name, re.IGNORECASE):
            return mfr
    return 'OTHER'


def load_models():
    """모델 및 설정 로드"""
    from core.price_ai_model import MultiModalPriceModel

    models = {}
    configs = {}

    model_files = {
        'base': ('models/price_model_efn2_base_config.pkl', 'models/price_model_efn2_base.pth'),
        'v1': ('models/price_model_efn2_v1_config.pkl', 'models/price_model_efn2_v1.pth'),
        'v2': ('models/price_model_efn2_v2_config.pkl', 'models/price_model_efn2_v2.pth'),
        'v3': ('models/price_model_efn2_v3_config.pkl', 'models/price_model_efn2_v3.pth'),
    }

    for version, (config_path, model_path) in model_files.items():
        if os.path.exists(config_path) and os.path.exists(model_path):
            try:
                with open(config_path, 'rb') as f:
                    configs[version] = pickle.load(f)

                model = MultiModalPriceModel(spec_input_dim=len(configs[version]['feature_names']))
                model.load_state_dict(torch.load(model_path, map_location=DEVICE, weights_only=False))
                model.to(DEVICE)
                model.eval()
                models[version] = model
                print(f"  - {version} 모델 로드 완료")
            except Exception as e:
                print(f"  - {version} 모델 로드 실패: {e}")

    return models, configs


def prepare_features(row, config, use_extracted_mfr=False):
    """특성 준비"""
    feature_names = config['feature_names']
    features = []

    for fname in feature_names:
        if fname == 'cpu_score':
            features.append(row.get('cpu_score', 0) or 0)
        elif fname == 'gpu_score':
            features.append(row.get('gpu_score', 0) or 0)
        elif fname == 'avg_rating':
            features.append(row.get('avg_rating', 0) or 0)
        elif fname == 'review_count':
            features.append(row.get('review_count', 0) or 0)
        elif fname == 'manufacturer':
            if use_extracted_mfr:
                mfr = row.get('extracted_manufacturer', 'OTHER') or 'OTHER'
            else:
                mfr = row.get('manufacturer', '_UNKNOWN_') or '_UNKNOWN_'
            le = config.get('le_mfr')
            if le and mfr in le.classes_:
                features.append(le.transform([mfr])[0])
            else:
                features.append(0)
        elif fname == 'reg_year':
            if row.get('registered_date'):
                features.append(pd.to_datetime(row['registered_date']).year)
            else:
                features.append(2020)
        elif fname == 'reg_month':
            if row.get('registered_date'):
                features.append(pd.to_datetime(row['registered_date']).month)
            else:
                features.append(1)
        elif fname.startswith('review_tfidf_'):
            features.append(0)
        elif fname.startswith('spec_'):
            key = fname[5:]
            specs = row.get('specifications', {}) or {}
            value = specs.get(key, None)
            if config['key_types'].get(key) == 'numeric':
                num_val = extract_numeric(str(value)) if value else 0
                features.append(num_val if num_val else 0)
            else:
                encoder = config['encoders'].get(key)
                if encoder:
                    str_val = str(value) if value else '_MISSING_'
                    if str_val in encoder.classes_:
                        features.append(encoder.transform([str_val])[0])
                    else:
                        features.append(0)
                else:
                    features.append(0)
        else:
            features.append(0)

    features = np.array(features, dtype=np.float32).reshape(1, -1)
    features = config['scaler'].transform(features)
    return torch.tensor(features, dtype=torch.float32)


def predict_price(row, models, configs):
    """단일 상품 가격 예측 (앙상블)"""
    predictions = {}

    # 이미지 로드
    img_path = os.path.join(IMAGE_DIR, f"{row['product_code']}.jpg")
    try:
        image = Image.open(img_path).convert('RGB')
        image = transform(image).unsqueeze(0).to(DEVICE)
    except:
        image = torch.zeros(1, 3, 224, 224).to(DEVICE)

    # 각 모델 예측
    for version in ['base', 'v1', 'v2', 'v3']:
        if version not in models:
            continue

        use_extracted_mfr = (version == 'v3')
        spec = prepare_features(row, configs[version], use_extracted_mfr).to(DEVICE)

        with torch.no_grad():
            pred, _ = models[version](image, spec)

        if version in ['v1', 'v2']:
            predictions[version] = np.expm1(pred.item()) * 10000
        else:
            predictions[version] = pred.item() * 10000

    # 앙상블 (가격대별 최적화 가중치)
    actual_price = row.get('price', 1000000)

    if actual_price < 1000000:
        weights = {'base': 0.469, 'v1': 0.000, 'v2': 0.531, 'v3': 0.000}
    elif actual_price < 1500000:
        weights = {'base': 0.509, 'v1': 0.214, 'v2': 0.276, 'v3': 0.000}
    elif actual_price < 2000000:
        weights = {'base': 0.165, 'v1': 0.548, 'v2': 0.020, 'v3': 0.266}
    elif actual_price < 3000000:
        weights = {'base': 0.105, 'v1': 0.000, 'v2': 0.205, 'v3': 0.691}
    else:
        weights = {'base': 0.072, 'v1': 0.000, 'v2': 0.000, 'v3': 0.928}

    ensemble_pred = sum(predictions.get(k, 0) * w for k, w in weights.items())

    return {
        'ensemble': ensemble_pred,
        'base': predictions.get('base', 0),
        'v1': predictions.get('v1', 0),
        'v2': predictions.get('v2', 0),
        'v3': predictions.get('v3', 0),
    }


# 모델 로드 (서버 시작시)
print("=" * 50)
print("모델 로딩 중...")
try:
    MODELS, CONFIGS = load_models()
    print(f"로드된 모델: {list(MODELS.keys())}")
except Exception as e:
    print(f"모델 로드 실패: {e}")
    MODELS, CONFIGS = {}, {}

# 데이터 로드
try:
    DF = load_data_from_db()
except Exception as e:
    print(f"DB 데이터 로드 실패: {e}")
    DF = pd.DataFrame()

print("=" * 50)

# ── Weaviate 초기화 ──
def init_weaviate():
    """WeaviateManager를 port=WEAVIATE_PORT로 연결 시도"""
    global WEAVIATE_MANAGER
    try:
        from core.weaviate_manager import WeaviateManager
        WEAVIATE_MANAGER = WeaviateManager(port=WEAVIATE_PORT)
        cnt = WEAVIATE_MANAGER.count_objects()
        print(f"  Weaviate 연결 성공 (이미지 {cnt}건 인덱싱됨)")
    except Exception as e:
        print(f"  Weaviate 연결 실패: {e}")
        print(f"  → 이미지 유사도 검색 비활성화 (나머지 기능 정상)")
        WEAVIATE_MANAGER = None

print("Weaviate 초기화 중...")
init_weaviate()
print("=" * 50)


# ── Weaviate 헬퍼 함수 ──
def product_code_to_weaviate_id(code):
    """product_code → Weaviate product_id 후보 목록 생성
    Weaviate에는 '20798351.jpg', '20798351_1.jpg' 등으로 저장되어 있음
    """
    code = str(code)
    return [f"{code}.jpg", f"{code}_1.jpg"]


def weaviate_id_to_product_code(weaviate_id):
    """Weaviate product_id(파일명) → product_code 추출
    '20798351.jpg' → '20798351'
    '20798351_1.jpg' → '20798351'
    """
    name = str(weaviate_id)
    # 확장자 제거
    for ext in ('.jpg', '.jpeg', '.png', '.webp'):
        if name.lower().endswith(ext):
            name = name[:-len(ext)]
            break
    # _1, _2 등 suffix 제거
    if '_' in name:
        name = name.split('_')[0]
    return name


@app.route('/')
def index():
    return render_template('index.html')


# ── Vue에서 사용하는 flask-api 경로 지원 ──
@app.route('/flask-api/<path:subpath>', methods=['GET', 'POST'])
def flask_api_proxy(subpath):
    """Vue 앱에서 /flask-api/* 호출 시 /api/*로 라우팅"""
    from flask import redirect, url_for
    # 내부적으로 /api/* 엔드포인트 호출
    if request.method == 'POST':
        # POST 요청은 직접 처리
        if subpath == 'crawl':
            return crawl_and_predict()
    # GET 요청은 리다이렉트
    return redirect(f'/api/{subpath}?{request.query_string.decode()}')


@app.route('/dataset')
def dataset_page():
    return render_template('dataset.html')


@app.route('/api/dataset')
def get_dataset():
    """DB 데이터셋 열람 (가벼운 버전 — 예측 없음)"""
    try:
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 30, type=int)
        search = request.args.get('search', '', type=str).strip()
        sort = request.args.get('sort', 'price_desc', type=str)
        history = request.args.get('history', 'all', type=str)  # all / tracked / single

        df = DF.copy()

        # 히스토리 분류: tracked(10일 추적) vs single(1일)
        if history in ('tracked', 'single'):
            tracked_codes = set(HISTORY_CACHE.keys())
            if history == 'tracked':
                df = df[df['product_code'].astype(str).isin(tracked_codes)]
            else:
                df = df[~df['product_code'].astype(str).isin(tracked_codes)]

        if search:
            mask = df['name'].str.contains(search, na=False, case=False)
            df = df[mask]

        # 정렬
        if sort == 'price_asc':
            df = df.sort_values('price', ascending=True)
        elif sort == 'price_desc':
            df = df.sort_values('price', ascending=False)
        elif sort == 'name':
            df = df.sort_values('name', ascending=True)
        elif sort == 'cpu':
            df = df.sort_values('cpu_score', ascending=False)
        elif sort == 'gpu':
            df = df.sort_values('gpu_score', ascending=False)

        total = len(df)
        total_pages = max(1, (total + per_page - 1) // per_page)
        page = max(1, min(page, total_pages))
        start = (page - 1) * per_page
        page_df = df.iloc[start:start + per_page]

        rows = []
        for _, row in page_df.iterrows():
            specs = row.get('specifications') or {}
            if isinstance(specs, str):
                specs = json.loads(specs)
            pcode = str(row['product_code'])
            hist = HISTORY_CACHE.get(pcode)
            hist_days = len(hist['prices']) if hist else 1
            rows.append({
                'product_code': pcode,
                'name': row['name'],
                'manufacturer': row.get('extracted_manufacturer') or row.get('manufacturer', ''),
                'price': int(row['price']),
                'cpu_score': int(row.get('cpu_score', 0) or 0),
                'gpu_score': int(row.get('gpu_score', 0) or 0),
                'cpu': specs.get('CPU 넘버', ''),
                'gpu': specs.get('그래픽 카드', ''),
                'ram': specs.get('메모리 용량', ''),
                'ssd': specs.get('SSD 용량', ''),
                'history_days': hist_days,
            })

        return jsonify({
            'success': True,
            'rows': rows,
            'total': total,
            'page': page,
            'per_page': per_page,
            'total_pages': total_pages,
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/products')
def get_products():
    """상품 목록 조회 및 예측"""
    try:
        limit = request.args.get('limit', 50, type=int)
        offset = request.args.get('offset', 0, type=int)

        df = DF.copy()
        total = len(df)

        # 페이징
        page_df = df.iloc[offset:offset + limit]

        results = []
        for idx, row in page_df.iterrows():
            product = {
                'id': int(row['id']),
                'product_code': str(row['product_code']),
                'name': row['name'],
                'manufacturer': row.get('manufacturer', ''),
                'price': int(row['price']),
                'has_image': bool(row['has_image']),
                'cpu_score': float(row.get('cpu_score', 0) or 0),
                'gpu_score': float(row.get('gpu_score', 0) or 0),
            }

            # 예측
            if row['has_image'] and MODELS:
                row_dict = row.to_dict()
                predictions = predict_price(row_dict, MODELS, CONFIGS)
                product['predicted_price'] = int(predictions['ensemble'])
                product['error_percent'] = round(
                    abs(product['predicted_price'] - product['price']) / product['price'] * 100, 1
                )
                product['predictions'] = {
                    'base': int(predictions['base']),
                    'v1': int(predictions['v1']),
                    'v2': int(predictions['v2']),
                    'v3': int(predictions['v3']),
                }
                # 추세 예측 추가
                product['trend'] = predict_trend(row_dict, product['predicted_price'])
            else:
                product['predicted_price'] = None
                product['error_percent'] = None
                product['predictions'] = None
                # 추세만이라도 예측 시도
                row_dict = row.to_dict()
                product['trend'] = predict_trend(row_dict, None)

            results.append(product)

        return jsonify({
            'success': True,
            'products': results,
            'total': total,
            'limit': limit,
            'offset': offset
        })

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/stats')
def get_stats():
    """통계 조회"""
    try:
        df = DF.copy()

        # 가격대별 분포
        def get_price_range(price):
            if price < 1000000:
                return '50~100만'
            elif price < 1500000:
                return '100~150만'
            elif price < 2000000:
                return '150~200만'
            elif price < 3000000:
                return '200~300만'
            else:
                return '300만+'

        df['price_range'] = df['price'].apply(get_price_range)
        price_dist = df.groupby('price_range').size().reset_index(name='count')

        # 순서 정렬
        order = ['50~100만', '100~150만', '150~200만', '200~300만', '300만+']
        price_dist['order'] = price_dist['price_range'].apply(lambda x: order.index(x))
        price_dist = price_dist.sort_values('order').drop('order', axis=1)

        return jsonify({
            'success': True,
            'total_products': len(df),
            'with_image': int(df['has_image'].sum()),
            'price_distribution': price_dist.to_dict('records'),
            'model_accuracy': 78.4,
            'target_accuracy': 80.0
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/accuracy')
def get_accuracy():
    """예측 정확도 계산"""
    try:
        limit = request.args.get('limit', 100, type=int)

        df = DF[DF['has_image'] == True].copy()

        if len(df) > limit:
            df = df.sample(n=limit, random_state=42)

        errors = []
        within_10 = 0
        within_20 = 0

        for idx, row in df.iterrows():
            if not MODELS:
                continue

            row_dict = row.to_dict()
            predictions = predict_price(row_dict, MODELS, CONFIGS)
            error = abs(predictions['ensemble'] - row['price']) / row['price'] * 100
            errors.append(error)

            if error <= 10:
                within_10 += 1
            if error <= 20:
                within_20 += 1

        if errors:
            return jsonify({
                'success': True,
                'total_tested': len(errors),
                'within_10_percent': within_10,
                'within_20_percent': within_20,
                'accuracy_10': round(within_10 / len(errors) * 100, 1),
                'accuracy_20': round(within_20 / len(errors) * 100, 1),
                'mape': round(np.mean(errors), 2),
                'median_error': round(np.median(errors), 2)
            })
        else:
            return jsonify({'success': False, 'error': '테스트할 데이터 없음'})

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)})


def get_chrome_driver():
    """Chrome WebDriver 생성"""
    chrome_options = Options()
    chrome_options.add_argument('--headless')  # 화면 없이 실행
    chrome_options.add_argument('--no-sandbox')
    chrome_options.add_argument('--disable-dev-shm-usage')
    chrome_options.add_argument('--disable-gpu')
    chrome_options.add_argument('--window-size=1920,1080')
    chrome_options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=chrome_options)
    return driver


def crawl_danawa_product(url):
    """다나와 상품 페이지 크롤링 (Selenium 사용)"""
    driver = None
    try:
        driver = get_chrome_driver()
        driver.get(url)

        # 페이지 로딩 대기
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, '.prod_tit'))
        )

        # 추가 대기 (JavaScript 렌더링)
        import time
        time.sleep(2)

        soup = BeautifulSoup(driver.page_source, 'html.parser')

        # 상품명
        name = ''
        name_tag = soup.select_one('.prod_tit .title')
        if name_tag:
            name = name_tag.get_text(strip=True)
        else:
            name_tag = soup.select_one('.prod_tit')
            if name_tag:
                name = name_tag.get_text(strip=True).split('VS검색')[0].strip()

        # 상품코드 (URL에서 추출)
        product_code = ''
        if 'pcode=' in url:
            product_code = url.split('pcode=')[-1].split('&')[0]

        # 가격
        price = 0
        price_tag = soup.select_one('.lowest_price .lwst_prc .prc')
        if price_tag:
            price_text = price_tag.get_text(strip=True).replace(',', '').replace('원', '')
            try:
                price = int(price_text)
            except:
                pass

        if price == 0:
            og_desc = soup.select_one('meta[property="og:description"]')
            if og_desc:
                content = og_desc.get('content', '')
                price_match = re.search(r'[\d,]+원', content)
                if price_match:
                    price_text = price_match.group().replace(',', '').replace('원', '')
                    try:
                        price = int(price_text)
                    except:
                        pass

        # 제조사
        manufacturer = extract_manufacturer(name)

        # 스펙 정보 (핵심!)
        specifications = {}

        # 방법1: spec_tbl 테이블에서 추출
        spec_rows = soup.select('.spec_tbl tbody tr')
        for row in spec_rows:
            ths = row.select('th')
            tds = row.select('td')
            for th, td in zip(ths, tds):
                key = th.get_text(strip=True)
                value = td.get_text(strip=True)
                if key and value and key != '비교하기':
                    specifications[key] = value

        # 방법2: prod_spec_set에서 추출
        spec_items = soup.select('.prod_spec_set li')
        for item in spec_items:
            text = item.get_text(strip=True)
            if ':' in text:
                parts = text.split(':', 1)
                key = parts[0].strip()
                value = parts[1].strip()
                if key and value:
                    specifications[key] = value

        # 방법3: view_dic (상세 스펙)
        spec_dts = soup.select('.view_dic dt')
        spec_dds = soup.select('.view_dic dd')
        for dt, dd in zip(spec_dts, spec_dds):
            key = dt.get_text(strip=True)
            value = dd.get_text(strip=True)
            if key and value:
                specifications[key] = value

        # 이미지 URL
        image_url = ''
        img_tag = soup.select_one('#baseImage')
        if img_tag:
            image_url = img_tag.get('src', '')

        if not image_url:
            og_img = soup.select_one('meta[property="og:image"]')
            if og_img:
                image_url = og_img.get('content', '')

        if image_url and not image_url.startswith('http'):
            image_url = 'https:' + image_url

        return {
            'success': True,
            'product_code': product_code,
            'name': name,
            'manufacturer': manufacturer,
            'price': price,
            'specifications': specifications,
            'image_url': image_url,
            'url': url
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        return {'success': False, 'error': str(e)}

    finally:
        if driver:
            driver.quit()


def predict_from_crawled(product_data, image_url):
    """크롤링한 데이터로 가격 예측"""
    if not MODELS:
        return None

    # 이미지 로드
    try:
        if image_url:
            headers = {'User-Agent': 'Mozilla/5.0'}
            response = requests.get(image_url, headers=headers, timeout=10)
            image = Image.open(BytesIO(response.content)).convert('RGB')
            image = transform(image).unsqueeze(0).to(DEVICE)
        else:
            image = torch.zeros(1, 3, 224, 224).to(DEVICE)
    except:
        image = torch.zeros(1, 3, 224, 224).to(DEVICE)

    predictions = {}

    # 스펙 키 매핑 적용
    raw_specs = product_data.get('specifications', {})
    mapped_specs = map_spec_keys(raw_specs)

    # 벤치마크 점수 추출
    name = product_data.get('name', '')
    cpu_score = get_cpu_score(name, mapped_specs)
    gpu_score = get_gpu_score(name, mapped_specs)

    print(f"  [예측] CPU: {cpu_score}, GPU: {gpu_score}, 스펙: {len(mapped_specs)}개")

    # 크롤링 데이터를 row 형태로 변환
    row = {
        'name': name,
        'manufacturer': product_data.get('manufacturer', ''),
        'specifications': mapped_specs,
        'cpu_score': cpu_score,
        'gpu_score': gpu_score,
        'avg_rating': 0,
        'review_count': 0,
        'registered_date': None,
        'extracted_manufacturer': extract_manufacturer(name)
    }

    # 각 모델로 예측
    for version in ['base', 'v1', 'v2', 'v3']:
        if version not in MODELS:
            continue

        use_extracted_mfr = (version == 'v3')
        spec = prepare_features(row, CONFIGS[version], use_extracted_mfr).to(DEVICE)

        with torch.no_grad():
            pred, _ = MODELS[version](image, spec)

        if version in ['v1', 'v2']:
            predictions[version] = np.expm1(pred.item()) * 10000
        else:
            predictions[version] = pred.item() * 10000

    # 앙상블 (가격대별 최적화 가중치)
    actual_price = product_data.get('price', 1500000)

    if actual_price < 1000000:
        weights = {'base': 0.469, 'v1': 0.000, 'v2': 0.531, 'v3': 0.000}
    elif actual_price < 1500000:
        weights = {'base': 0.509, 'v1': 0.214, 'v2': 0.276, 'v3': 0.000}
    elif actual_price < 2000000:
        weights = {'base': 0.165, 'v1': 0.548, 'v2': 0.020, 'v3': 0.266}
    elif actual_price < 3000000:
        weights = {'base': 0.105, 'v1': 0.000, 'v2': 0.205, 'v3': 0.691}
    else:
        weights = {'base': 0.072, 'v1': 0.000, 'v2': 0.000, 'v3': 0.928}

    ensemble_pred = sum(predictions.get(k, 0) * w for k, w in weights.items())

    # 앙상블 계산 상세
    calculation = {}
    for k, w in weights.items():
        p = predictions.get(k, 0)
        calculation[k] = {'price': int(p), 'weight': w, 'contribution': int(p * w)}

    return {
        'ensemble': ensemble_pred,
        'base': predictions.get('base', 0),
        'v1': predictions.get('v1', 0),
        'v2': predictions.get('v2', 0),
        'v3': predictions.get('v3', 0),
        'calculation': calculation,
        'weights': weights,
        'price_range': '100만 미만' if actual_price < 1000000 else ('100~150만' if actual_price < 1500000 else ('150~200만' if actual_price < 2000000 else ('200~300만' if actual_price < 3000000 else '300만 이상')))
    }


@app.route('/api/crawl', methods=['POST'])
def crawl_and_predict():
    """URL 크롤링 후 가격 예측"""
    try:
        data = request.get_json()
        url = data.get('url', '')

        if not url:
            return jsonify({'success': False, 'error': 'URL을 입력해주세요'})

        if 'danawa.com' not in url:
            return jsonify({'success': False, 'error': '다나와 상품 URL만 지원합니다'})

        # 크롤링
        product_data = crawl_danawa_product(url)

        if not product_data['success']:
            return jsonify(product_data)

        # 스펙 키 매핑 적용
        raw_specs = product_data.get('specifications', {})
        mapped_specs = map_spec_keys(raw_specs)
        product_data['specifications'] = mapped_specs

        # 벤치마크 점수 추출
        name = product_data.get('name', '')
        cpu_score = get_cpu_score(name, mapped_specs)
        gpu_score = get_gpu_score(name, mapped_specs)

        # CPU/GPU 모델명 추출
        cpu_model = mapped_specs.get('CPU 넘버', '') or ''
        if not cpu_model:
            # 상품명에서 CPU 추출 시도
            for cpu_name in CPU_BENCHMARK_MAP.keys():
                if cpu_name in name.upper():
                    cpu_model = cpu_name
                    break

        gpu_model = ''
        gpu_spec_val = mapped_specs.get('그래픽 카드', '') or ''
        gpu_search = f"{name} {gpu_spec_val}".upper()
        for kr_prefix in ['지포스 ', '지포스', '라데온 ', '라데온', '인텔 ', '인텔']:
            gpu_search = gpu_search.replace(kr_prefix.upper(), '')
        gpu_search_ns = gpu_search.replace(' ', '')
        # 데스크탑 GPU 우선
        desktop_keys = [k for k in sorted(GPU_BENCHMARK_MAP.keys(), key=lambda x: -len(x)) if 'LAPTOP' not in k]
        laptop_keys = [k for k in sorted(GPU_BENCHMARK_MAP.keys(), key=lambda x: -len(x)) if 'LAPTOP' in k]
        for gpu_name in desktop_keys + laptop_keys:
            if gpu_name in gpu_search or gpu_name.replace(' ', '') in gpu_search_ns:
                gpu_model = gpu_name
                break

        product_data['benchmark_info'] = {
            'cpu_model': cpu_model,
            'cpu_score': cpu_score,
            'gpu_model': gpu_model,
            'gpu_score': gpu_score
        }

        # 주요 스펙 정보 추출
        key_specs = {}
        important_keys = ['CPU 넘버', 'CPU 시리즈', '그래픽 카드', '메모리 용량', 'SSD 용량', 'HDD 용량', '파워 용량', '메모리 타입', '코어 개수']
        for key in important_keys:
            if key in mapped_specs:
                key_specs[key] = mapped_specs[key]
        product_data['key_specs'] = key_specs

        # 가격 예측
        predictions = predict_from_crawled(product_data, product_data.get('image_url'))

        if predictions:
            predicted = int(predictions['ensemble'])
            actual = product_data['price']
            product_data['predicted_price'] = predicted
            product_data['predictions'] = {
                'base': int(predictions['base']),
                'v1': int(predictions['v1']),
                'v2': int(predictions['v2']),
                'v3': int(predictions['v3']),
            }
            product_data['calculation'] = predictions.get('calculation')
            product_data['price_range'] = predictions.get('price_range')

            # 추세 예측 추가 (DB에 있는 상품이면 DB가격 기준, 아니면 크롤링가격 기준)
            pcode = product_data.get('product_code', '')
            # DB에서 이 상품의 기존 가격 찾기
            db_match = DF[DF['product_code'] == pcode] if len(DF) > 0 else pd.DataFrame()
            if len(db_match) > 0:
                db_row = db_match.iloc[0].to_dict()
                product_data['trend'] = predict_trend(db_row, predicted, crawled_price=actual)
            else:
                trend_row = {
                    'product_code': pcode,
                    'price': actual,
                    'specifications': mapped_specs,
                    'cpu_score': cpu_score,
                    'gpu_score': gpu_score,
                }
                product_data['trend'] = predict_trend(trend_row, predicted)

            if actual > 0:
                error = abs(predicted - actual) / actual * 100
                product_data['error_percent'] = round(error, 1)

                # 가격 차이 분석
                diff = predicted - actual
                analysis = []

                if diff > 0:
                    direction = "높게"
                    diff_abs = diff
                else:
                    direction = "낮게"
                    diff_abs = -diff

                # 주요 원인 분석
                reasons = []

                # 벤치마크 점수 기반 분석
                if cpu_score == 0:
                    reasons.append("CPU 벤치마크 점수를 찾지 못함 (정확도 감소)")
                if gpu_score == 0:
                    reasons.append("GPU 벤치마크 점수를 찾지 못함 (정확도 감소)")

                # 스펙 기반 분석
                spec_count = len(mapped_specs)
                if spec_count < 10:
                    reasons.append(f"크롤링된 스펙 정보 부족 ({spec_count}개)")

                # 가격대 분석
                if actual < 1000000:
                    reasons.append("100만원 미만 저가형 - 학습 데이터 다양성 높음")
                elif actual > 3000000:
                    reasons.append("300만원 이상 고가형 - 학습 데이터 적음")

                # 모델 편차 분석
                model_prices = [predictions['base'], predictions['v1'], predictions['v2'], predictions['v3']]
                model_std = np.std(model_prices)
                if model_std > 200000:
                    reasons.append(f"모델 간 예측 편차 큼 (표준편차: {int(model_std):,}원)")

                product_data['price_analysis'] = {
                    'direction': direction,
                    'difference': int(diff_abs),
                    'reasons': reasons,
                    'confidence': 'high' if error < 10 else ('medium' if error < 20 else 'low'),
                    'model_std': int(model_std)
                }
            else:
                product_data['error_percent'] = None
                product_data['price_analysis'] = None
        else:
            product_data['predicted_price'] = None
            product_data['predictions'] = None
            product_data['error_percent'] = None
            product_data['price_analysis'] = None
            # 추세만이라도 시도
            pcode = product_data.get('product_code', '')
            db_match = DF[DF['product_code'] == pcode] if len(DF) > 0 else pd.DataFrame()
            if len(db_match) > 0:
                db_row = db_match.iloc[0].to_dict()
                product_data['trend'] = predict_trend(db_row, None, crawled_price=product_data.get('price', 0))
            else:
                trend_row = {
                    'product_code': pcode,
                    'price': product_data.get('price', 0),
                    'specifications': mapped_specs,
                    'cpu_score': cpu_score,
                    'gpu_score': gpu_score,
                }
                product_data['trend'] = predict_trend(trend_row, None)

        # 분석 결과를 crawl_results 테이블에 저장
        try:
            db = get_db()
            crawl_record = CrawlResult(
                product_code=product_data.get('product_code'),
                url=url,
                name=product_data.get('name'),
                price=product_data.get('price'),
                predicted_price=product_data.get('predicted_price'),
                rec_type=product_data.get('trend', {}).get('rec_type') if product_data.get('trend') else None,
                specifications=product_data.get('specifications'),
                trend_direction=product_data.get('trend', {}).get('direction') if product_data.get('trend') else None,
            )
            db.add(crawl_record)
            db.commit()
            db.close()
        except Exception as db_err:
            print(f"  크롤링 결과 DB 저장 실패: {db_err}")

        return jsonify(product_data)

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/collect/start', methods=['POST'])
def collect_start():
    """데이터 수집 시작 (이미 JSON 데이터 사용 중이므로 불필요)"""
    return jsonify({
        'success': True,
        'message': '이미 JSON 데이터가 로드되어 있습니다. 추가 수집이 필요하지 않습니다.'
    })


@app.route('/api/collect/status')
def collect_status():
    """데이터 수집 상태 확인"""
    return jsonify({
        'running': False,
        'progress': 100,
        'message': 'JSON 데이터 로드 완료'
    })


@app.route('/api/predict/<product_code>')
def predict_single(product_code):
    """단일 상품 예측"""
    try:
        df = DF[DF['product_code'] == product_code]

        if len(df) == 0:
            return jsonify({'success': False, 'error': '상품을 찾을 수 없습니다'})

        row = df.iloc[0]
        row_dict = row.to_dict()

        if not row['has_image']:
            return jsonify({'success': False, 'error': '이미지가 없습니다'})

        if MODELS:
            predictions = predict_price(row_dict, MODELS, CONFIGS)
            return jsonify({
                'success': True,
                'product_code': product_code,
                'name': row['name'],
                'actual_price': int(row['price']),
                'predicted_price': int(predictions['ensemble']),
                'predictions': {
                    'base': int(predictions['base']),
                    'v1': int(predictions['v1']),
                    'v2': int(predictions['v2']),
                    'v3': int(predictions['v3']),
                },
                'error_percent': round(
                    abs(predictions['ensemble'] - row['price']) / row['price'] * 100, 1
                )
            })
        else:
            return jsonify({'success': False, 'error': '모델이 로드되지 않았습니다'})

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/trend/<product_code>')
def get_trend(product_code):
    """개별 상품 추세 상세"""
    try:
        # DB에서 상품 찾기
        df = DF[DF['product_code'] == product_code]
        if len(df) == 0:
            return jsonify({'success': False, 'error': '상품을 찾을 수 없습니다'})

        row = df.iloc[0].to_dict()
        trend = predict_trend(row, None)
        if trend:
            return jsonify({
                'success': True,
                'product_code': product_code,
                **trend,
            })
        else:
            return jsonify({'success': False, 'error': '추세 모델이 로드되지 않았습니다'})

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/trend-summary')
def get_trend_summary():
    """추세 요약 통계 (실제 히스토리 기반)"""
    try:
        if not HISTORY_CACHE:
            return jsonify({'success': False, 'error': '추세 데이터 없음'})

        price_ranges = {
            '50~100만': {'changes': [], 'up': 0, 'stable': 0, 'down': 0},
            '100~150만': {'changes': [], 'up': 0, 'stable': 0, 'down': 0},
            '150~200만': {'changes': [], 'up': 0, 'stable': 0, 'down': 0},
            '200~300만': {'changes': [], 'up': 0, 'stable': 0, 'down': 0},
            '300만+': {'changes': [], 'up': 0, 'stable': 0, 'down': 0},
        }

        total_up = total_stable = total_down = 0

        for code, hist in HISTORY_CACHE.items():
            fp = hist['first_price']
            change = hist['total_change_pct']

            if fp < 1000000:
                rng = '50~100만'
            elif fp < 1500000:
                rng = '100~150만'
            elif fp < 2000000:
                rng = '150~200만'
            elif fp < 3000000:
                rng = '200~300만'
            else:
                rng = '300만+'

            if rng in price_ranges:
                price_ranges[rng]['changes'].append(change)
                if change > 2:
                    price_ranges[rng]['up'] += 1
                    total_up += 1
                elif change < -2:
                    price_ranges[rng]['down'] += 1
                    total_down += 1
                else:
                    price_ranges[rng]['stable'] += 1
                    total_stable += 1

        summary = []
        for rng_name, rng_data in price_ranges.items():
            if rng_data['changes']:
                summary.append({
                    'range': rng_name,
                    'avg_change': round(np.mean(rng_data['changes']), 2),
                    'up': rng_data['up'],
                    'stable': rng_data['stable'],
                    'down': rng_data['down'],
                    'total': len(rng_data['changes']),
                })

        # 검증 결과도 포함
        validation = TREND_DATA.get('validation', {}) if TREND_DATA else {}

        return jsonify({
            'success': True,
            'total_products': len(HISTORY_CACHE),
            'total_up': total_up,
            'total_stable': total_stable,
            'total_down': total_down,
            'by_price_range': summary,
            'validation': validation,
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


# ── Weaviate 유사 이미지 검색 API ──

@app.route('/api/similar/<product_code>')
def get_similar_images(product_code):
    """Weaviate에서 이미지 유사도 검색 후 상품 정보 보강"""
    try:
        if WEAVIATE_MANAGER is None:
            return jsonify({'success': False, 'error': 'Weaviate 미연결'})

        limit = request.args.get('limit', 6, type=int)

        # product_code → Weaviate ID 후보로 벡터 조회
        query_vector = None
        used_id = None
        for candidate in product_code_to_weaviate_id(product_code):
            query_vector = WEAVIATE_MANAGER.get_vector_by_id(candidate)
            if query_vector is not None:
                used_id = candidate
                break

        if query_vector is None:
            return jsonify({'success': False,
                            'error': f'이미지 벡터를 찾을 수 없음 (code={product_code})'})

        # 유사도 검색 (자기 자신 포함 +1)
        raw = WEAVIATE_MANAGER.search_similar(query_vector, limit=limit + 1)

        # 자기 자신 제외
        results = [r for r in raw if r['product_id'] != used_id][:limit]

        # DATA_CACHE로 상품 정보 보강
        enriched = []
        for r in results:
            pcode = weaviate_id_to_product_code(r['product_id'])
            item = {
                'product_code': pcode,
                'image_file': r['product_id'],
                'similarity': round(r['similarity'], 4),
            }
            # DB 매칭
            if DATA_CACHE.get('merged') is not None and len(DATA_CACHE['merged']) > 0:
                match = DATA_CACHE['merged'][
                    DATA_CACHE['merged']['product_code'].astype(str) == pcode]
                if len(match) > 0:
                    row = match.iloc[0]
                    item['name'] = row.get('name', '')
                    item['price'] = int(row.get('price', 0))
                    item['manufacturer'] = (row.get('extracted_manufacturer')
                                            or row.get('manufacturer', ''))
            enriched.append(item)

        return jsonify({
            'success': True,
            'query_product_code': product_code,
            'total': len(enriched),
            'similar': enriched,
        })

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)})


@app.route('/images/<filename>')
def serve_image(filename):
    """IMAGE_DIR에서 이미지 정적 서빙"""
    abs_image_dir = os.path.abspath(IMAGE_DIR)
    return send_from_directory(abs_image_dir, filename)


# ── Vue 앱 (용도별 추천) 서빙 ──
VUE_DIST_DIR = os.path.join(os.path.dirname(__file__),
                            'danawa_crawl_dataAnalysis-main', 'vue-main', 'dist')

@app.route('/recommend')
def recommend_page():
    """Vue 앱 메인 페이지 서빙"""
    return send_from_directory(VUE_DIST_DIR, 'index.html')

@app.route('/recommend/<path:filename>')
def recommend_static(filename):
    """Vue 앱 정적 파일 서빙"""
    return send_from_directory(VUE_DIST_DIR, filename)

@app.route('/js/<path:filename>')
def vue_js(filename):
    """Vue JS 파일 서빙"""
    return send_from_directory(os.path.join(VUE_DIST_DIR, 'js'), filename)

@app.route('/css/<path:filename>')
def vue_css(filename):
    """Vue CSS 파일 서빙"""
    return send_from_directory(os.path.join(VUE_DIST_DIR, 'css'), filename)


if __name__ == '__main__':
    print("\n서버 시작: http://localhost:5000")
    app.run(debug=True, host='0.0.0.0', port=5000)