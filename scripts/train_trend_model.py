# -*- coding: utf-8 -*-
"""
가격 추세 예측 모델 학습 스크립트 (유사 상품 패턴 매칭 방식)

1,200개 상품의 10일간 가격 히스토리를 기반으로:
- 각 상품의 피처 벡터 생성 (스펙/벤치마크/가격대)
- 정규화된 가격 패턴 저장 (일별 변동률)
- KNN용 스케일러/피처 매트릭스 저장
- Leave-one-out 방식 검증 수행

새 상품이 들어오면 피처가 유사한 K개 상품의 실제 가격 패턴을 평균하여 시세 예측
"""

import json
import os
import pickle
import re
import numpy as np
import pandas as pd
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.neighbors import NearestNeighbors

# 프로젝트 루트로 작업 디렉토리 이동
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(_PROJECT_ROOT)

print("=" * 60)
print("가격 추세 예측 모델 학습 (유사 상품 패턴 매칭)")
print("=" * 60)

# ─── 1. 데이터 로드 ───────────────────────────────────────────

print("\n[1/6] 데이터 로드 중...")

with open('data/db_export/danawa_db_price_history.json', 'r', encoding='utf-8') as f:
    price_history = json.load(f)

with open('data/db_export/danawa_db_products.json', 'r', encoding='utf-8') as f:
    products = json.load(f)

with open('data/db_export/danawa_db_product_benchmarks.json', 'r', encoding='utf-8') as f:
    benchmarks = json.load(f)

# 카테고리 112756(데스크탑PC)만 필터링
TARGET_CATEGORY = 112756
products = [p for p in products if p.get('category_id') == TARGET_CATEGORY]
target_pids = set(p['id'] for p in products)
price_history = [h for h in price_history if h['product_id'] in target_pids]
benchmarks = [b for b in benchmarks if b['product_id'] in target_pids]

print(f"  카테고리 {TARGET_CATEGORY} 필터 적용")
print(f"  상품: {len(products)}개")
print(f"  가격 히스토리: {len(price_history)}개 레코드")
print(f"  벤치마크: {len(benchmarks)}개")

# ─── 2. 가격 패턴 계산 ────────────────────────────────────────

print("\n[2/6] 가격 패턴 계산 중...")

# product_id별 가격 히스토리 정리
hist_by_product = {}
for h in price_history:
    pid = h['product_id']
    if pid not in hist_by_product:
        hist_by_product[pid] = []
    hist_by_product[pid].append({
        'price': h['price'],
        'date': h['crawled_date'][:10]
    })

# 날짜순 정렬
for pid in hist_by_product:
    hist_by_product[pid].sort(key=lambda x: x['date'])

# 전체 날짜 리스트 (정렬됨)
all_dates = sorted(set(h['crawled_date'][:10] for h in price_history))
print(f"  날짜 범위: {all_dates[0]} ~ {all_dates[-1]} ({len(all_dates)}일)")

# 각 상품의 가격 패턴 (일별 변동률 + 절대 가격)
patterns = {}
for pid, hist in hist_by_product.items():
    prices = [h['price'] for h in hist]
    dates = [h['date'] for h in hist]

    if len(prices) < 2 or prices[0] == 0:
        continue

    first_price = prices[0]
    last_price = prices[-1]

    # 일별 변동률 패턴 (Day1 기준 %)
    daily_change_pct = [(p / first_price - 1) * 100 for p in prices]

    # 전체 변동률
    total_change_pct = (last_price - first_price) / first_price * 100

    # 변동성 (CV%)
    mean_price = np.mean(prices)
    volatility = (np.std(prices) / mean_price * 100) if mean_price > 0 else 0

    # 일평균 변동률 (%/일) — 외삽에 사용
    num_days = len(prices) - 1  # 간격 수
    daily_rate = total_change_pct / num_days if num_days > 0 else 0

    patterns[pid] = {
        'prices': prices,
        'dates': dates,
        'daily_change_pct': daily_change_pct,
        'total_change_pct': total_change_pct,
        'daily_rate': daily_rate,
        'volatility': volatility,
        'first_price': first_price,
        'last_price': last_price,
    }

print(f"  패턴 계산 완료: {len(patterns)}개 상품")

# 이상치 캡핑: 가격대별 daily_rate에 IQR 2배 기준 캡핑
print("  이상치 캡핑 (가격대별 IQR x2)...")

def _price_cat_for_capping(price):
    if price < 1000000: return 0
    elif price < 1500000: return 1
    elif price < 2000000: return 2
    elif price < 3000000: return 3
    return 4

cat_daily_rates = {i: [] for i in range(5)}
for pid, pat in patterns.items():
    cat = _price_cat_for_capping(pat['first_price'])
    cat_daily_rates[cat].append(pat['daily_rate'])

capped_count = 0
for cat in range(5):
    rates = cat_daily_rates[cat]
    if len(rates) < 4:
        continue
    q1 = np.percentile(rates, 25)
    q3 = np.percentile(rates, 75)
    iqr = q3 - q1
    lower = q1 - 2 * iqr
    upper = q3 + 2 * iqr
    for pid, pat in patterns.items():
        if _price_cat_for_capping(pat['first_price']) == cat:
            orig = pat['daily_rate']
            pat['daily_rate'] = float(np.clip(orig, lower, upper))
            if pat['daily_rate'] != orig:
                capped_count += 1

print(f"  캡핑된 상품 수: {capped_count}개")

# 변동률 0 상품 불확실성 통계 (카테고리별 비횡보 상품 기준치 계산)
print("  변동률 0 불확실성 통계 계산 중...")

FLAT_THRESHOLD = 0.05  # volatility(CV%) < 0.05% → 횡보 판정

cat_nonflat_rates = {i: [] for i in range(5)}  # 비횡보 상품의 |daily_rate|
cat_flat_counts = {i: 0 for i in range(5)}
cat_all_abs_rates = {i: [] for i in range(5)}  # 전체 상품의 |daily_rate|

for pid, pat in patterns.items():
    cat = _price_cat_for_capping(pat['first_price'])
    cat_all_abs_rates[cat].append(abs(pat['daily_rate']))
    if pat['volatility'] < FLAT_THRESHOLD:
        cat_flat_counts[cat] += 1
    else:
        cat_nonflat_rates[cat].append(abs(pat['daily_rate']))

# 카테고리별 비횡보 상품의 평균 |daily_rate| → 횡보 상품 불확실성 범위 기준
cat_uncertainty_ref = {}
for cat in range(5):
    if cat_nonflat_rates[cat]:
        avg_rate = float(np.mean(cat_nonflat_rates[cat]))
        std_rate = float(np.std(cat_nonflat_rates[cat]))
        p75_rate = float(np.percentile(cat_nonflat_rates[cat], 75))
    elif cat_all_abs_rates[cat]:
        avg_rate = float(np.mean(cat_all_abs_rates[cat]))
        std_rate = float(np.std(cat_all_abs_rates[cat]))
        p75_rate = float(np.percentile(cat_all_abs_rates[cat], 75))
    else:
        avg_rate = 0.5
        std_rate = 0.3
        p75_rate = 0.7
    cat_uncertainty_ref[cat] = {
        'avg_abs_daily_rate': round(avg_rate, 4),
        'std_abs_daily_rate': round(std_rate, 4),
        'p75_abs_daily_rate': round(p75_rate, 4),
        'nonflat_count': len(cat_nonflat_rates[cat]),
        'flat_count': cat_flat_counts[cat],
    }
    total_in_cat = len(cat_nonflat_rates[cat]) + cat_flat_counts[cat]
    flat_pct = cat_flat_counts[cat] / total_in_cat * 100 if total_in_cat > 0 else 0
    print(f"    가격대 {cat}: 횡보 {cat_flat_counts[cat]}개/{total_in_cat}개 ({flat_pct:.0f}%), "
          f"비횡보 avg|rate|={avg_rate:.4f}, p75={p75_rate:.4f}")

# 통계
changes = [p['total_change_pct'] for p in patterns.values()]
print(f"  변동률 - 평균: {np.mean(changes):.2f}%, 중앙값: {np.median(changes):.2f}%")
up = sum(1 for c in changes if c > 2)
down = sum(1 for c in changes if c < -2)
stable = len(changes) - up - down
print(f"  방향 - 상승(>2%): {up}, 보합: {stable}, 하락(<-2%): {down}")

# ─── 3. 피처 엔지니어링 ───────────────────────────────────────

print("\n[3/6] 피처 엔지니어링 중...")

prod_by_id = {p['id']: p for p in products}
bench_by_pid = {b['product_id']: b for b in benchmarks}


def extract_numeric(value):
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


def get_price_category(price):
    if price < 1000000:
        return 0
    elif price < 1500000:
        return 1
    elif price < 2000000:
        return 2
    elif price < 3000000:
        return 3
    return 4


# 범주형 피처 인코더
cpu_types = []
gpu_types = []
mem_types = []
form_types = []

for pid in patterns:
    prod = prod_by_id.get(pid, {})
    specs = prod.get('specifications', {}) or {}
    cpu_types.append(str(specs.get('CPU 종류', '_MISSING_') or '_MISSING_'))
    gpu_types.append(str(specs.get('그래픽 카드', '_MISSING_') or '_MISSING_'))
    mem_types.append(str(specs.get('메모리 타입', '_MISSING_') or '_MISSING_'))
    form_types.append(str(specs.get('형태', '_MISSING_') or '_MISSING_'))

le_cpu_type = LabelEncoder().fit(cpu_types)
le_gpu_type = LabelEncoder().fit(gpu_types)
le_mem_type = LabelEncoder().fit(mem_types)
le_form_type = LabelEncoder().fit(form_types)

feature_names = [
    'current_price', 'price_category',
    'cpu_score', 'gpu_score', 'perf_price_ratio',
    'memory_gb', 'ssd_gb', 'hdd_gb', 'power_w',
    'cpu_type_enc', 'gpu_type_enc', 'mem_type_enc', 'form_type_enc',
    'has_external_gpu',
]

# 피처 행렬 + 패턴 행렬 생성
product_ids = []  # 순서 보존
feature_rows = []
pattern_rows = []  # 일별 변동률 (10일)
daily_rate_rows = []  # 일평균 변동률 (%/일)
raw_prices_rows = []  # 원시 가격 리스트
product_codes = []  # product_code 리스트
volatility_rows = []  # 상품별 변동성 (CV%)

for pid, pat in patterns.items():
    prod = prod_by_id.get(pid)
    if not prod:
        continue

    specs = prod.get('specifications', {}) or {}
    bench = bench_by_pid.get(pid, {})

    current_price = pat['first_price']
    price_cat = get_price_category(current_price)

    cpu_score = float(bench.get('cpu_score', 0) or 0)
    gpu_score = float(bench.get('gpu_score', 0) or 0)
    total_score = cpu_score + gpu_score
    perf_price = total_score / (current_price / 10000) if current_price > 0 else 0

    memory_gb = extract_numeric(specs.get('메모리 용량', ''))
    ssd_gb = extract_numeric(specs.get('SSD 용량', ''))
    hdd_gb = extract_numeric(specs.get('HDD 용량', ''))
    power_w = extract_numeric(specs.get('파워 출력', '') or specs.get('파워 용량', ''))

    cpu_type_val = str(specs.get('CPU 종류', '_MISSING_') or '_MISSING_')
    gpu_type_val = str(specs.get('그래픽 카드', '_MISSING_') or '_MISSING_')
    mem_type_val = str(specs.get('메모리 타입', '_MISSING_') or '_MISSING_')
    form_type_val = str(specs.get('형태', '_MISSING_') or '_MISSING_')

    cpu_enc = le_cpu_type.transform([cpu_type_val])[0] if cpu_type_val in le_cpu_type.classes_ else 0
    gpu_enc = le_gpu_type.transform([gpu_type_val])[0] if gpu_type_val in le_gpu_type.classes_ else 0
    mem_enc = le_mem_type.transform([mem_type_val])[0] if mem_type_val in le_mem_type.classes_ else 0
    form_enc = le_form_type.transform([form_type_val])[0] if form_type_val in le_form_type.classes_ else 0

    gpu_kind = str(specs.get('그래픽 종류', '') or '')
    has_ext_gpu = 1 if '외장' in gpu_kind else 0

    row = [
        current_price, price_cat,
        cpu_score, gpu_score, perf_price,
        memory_gb, ssd_gb, hdd_gb, power_w,
        cpu_enc, gpu_enc, mem_enc, form_enc,
        has_ext_gpu,
    ]

    product_ids.append(pid)
    product_codes.append(str(prod.get('product_code', '')))
    feature_rows.append(row)
    pattern_rows.append(pat['daily_change_pct'])
    daily_rate_rows.append(pat['daily_rate'])
    raw_prices_rows.append(pat['prices'])
    volatility_rows.append(pat['volatility'])

X = np.array(feature_rows, dtype=np.float32)
pattern_matrix = np.array(pattern_rows, dtype=np.float32)  # (N, 10)
daily_rates = np.array(daily_rate_rows, dtype=np.float32)  # (N,)
print(f"  피처 행렬: {X.shape}")
print(f"  패턴 행렬: {pattern_matrix.shape}")
print(f"  일평균 변동률 - 평균: {np.mean(daily_rates):.4f}%/일, 중앙값: {np.median(daily_rates):.4f}%/일")

# ─── Step 2: 카테고리별 피처 마스크 ──────────────────────────────
# price_category(idx 1)는 카테고리 KNN 내에서 상수이므로 제거
print("  피처 마스크 생성 (price_category 제거)...")
price_cat_idx = feature_names.index('price_category')  # idx 1
cat_feature_masks = {}
for cat in range(5):
    mask = [j for j in range(len(feature_names)) if j != price_cat_idx]
    cat_feature_masks[cat] = mask
print(f"  카테고리별 피처: {len(cat_feature_masks[0])}개 (원본 {len(feature_names)}개에서 price_category 제거)")

# ─── Step 3: 카테고리별 스케일러 + 전체 스케일러 ─────────────────

print("  카테고리별 스케일러 학습 중...")

# 카테고리 인덱스 맵 먼저 생성
cat_indices_map = {}  # {price_cat: [원본 인덱스 리스트]}
for cat in range(5):
    mask = [i for i in range(len(X)) if get_price_category(X[i, 0]) == cat]
    cat_indices_map[cat] = mask

# 전체 스케일러 (fallback용)
scaler = StandardScaler()
X_scaled = scaler.fit_transform(X)

# 카테고리별 스케일러 (피처 마스크 적용된 데이터에 대해)
cat_scalers = {}
cat_X_scaled = {}  # 카테고리별 스케일링된 데이터 (마스크 적용)
for cat in range(5):
    indices = cat_indices_map[cat]
    if len(indices) < 4:
        continue
    fmask = cat_feature_masks[cat]
    X_cat_masked = X[np.ix_(indices, fmask)]
    cat_scaler = StandardScaler()
    cat_X_scaled[cat] = cat_scaler.fit_transform(X_cat_masked)
    cat_scalers[cat] = cat_scaler
    print(f"  가격대 {cat}: {len(indices)}개 상품, {len(fmask)}개 피처 → 스케일러 학습 완료")

# ─── Steps 4+5: 카테고리별 K 최적화 + 거리 메트릭 비교 ──────────

print("\n[4/6] 카테고리별 K·메트릭 최적화 (LOO) 중...")

K_CANDIDATES = [5, 7, 10, 15]
METRIC_CANDIDATES = ['euclidean', 'manhattan']

best_K_by_cat = {}
best_metric_by_cat = {}

for cat in range(5):
    indices = cat_indices_map[cat]
    if cat not in cat_scalers or len(indices) < max(K_CANDIDATES) + 2:
        # 샘플 부족 → 기본값
        best_K_by_cat[cat] = 10
        best_metric_by_cat[cat] = 'euclidean'
        print(f"  가격대 {cat}: 샘플 부족 ({len(indices)}개) → 기본 K=10, euclidean")
        continue

    X_cat = cat_X_scaled[cat]
    cat_daily = daily_rates[indices]
    best_mae = float('inf')
    best_k = 10
    best_met = 'euclidean'

    for metric in METRIC_CANDIDATES:
        for k_val in K_CANDIDATES:
            if k_val + 1 > len(indices):
                continue
            knn_temp = NearestNeighbors(n_neighbors=k_val + 1, metric=metric)
            knn_temp.fit(X_cat)

            # LOO 검증
            errors = []
            for li in range(len(indices)):
                distances, nn_indices = knn_temp.kneighbors(X_cat[li:li+1])
                # 자기 자신 제외
                nb_idx = []
                nb_dists = []
                for j, idx_in_cat in enumerate(nn_indices[0]):
                    if idx_in_cat != li:
                        nb_idx.append(idx_in_cat)
                        nb_dists.append(max(distances[0][j], 1e-6))
                    if len(nb_idx) >= k_val:
                        break

                if not nb_idx:
                    continue

                weights = [1.0 / d for d in nb_dists]
                wsum = sum(weights)
                weights = [w / wsum for w in weights]

                pred_daily = sum(cat_daily[idx] * w for idx, w in zip(nb_idx, weights))
                actual_daily = cat_daily[li]
                errors.append(abs(pred_daily - actual_daily))

            if errors:
                mae = np.mean(errors)
                if mae < best_mae:
                    best_mae = mae
                    best_k = k_val
                    best_met = metric

    best_K_by_cat[cat] = best_k
    best_metric_by_cat[cat] = best_met
    print(f"  가격대 {cat}: 최적 K={best_k}, metric={best_met}, LOO MAE={best_mae:.4f}%/일")

# 전체 기본 K (fallback)
K_global = 10

# ─── KNN 모델 학습 (최적 설정으로) ───────────────────────────────

print("  KNN 모델 학습 (최적 K·메트릭 적용)...")

# 전체 KNN (fallback용)
knn_global = NearestNeighbors(n_neighbors=K_global + 1, metric='euclidean')
knn_global.fit(X_scaled)
print(f"  전체 KNN 학습 완료 (K={K_global}, 상품 {len(X_scaled)}개)")

# 가격대별 KNN (최적 K·메트릭으로)
knn_by_cat = {}
for cat in range(5):
    indices = cat_indices_map[cat]
    k_val = best_K_by_cat[cat]
    met = best_metric_by_cat[cat]
    if cat in cat_X_scaled and len(indices) >= k_val + 1:
        knn_by_cat[cat] = NearestNeighbors(n_neighbors=k_val + 1, metric=met)
        knn_by_cat[cat].fit(cat_X_scaled[cat])
        print(f"  가격대 {cat} KNN 학습: {len(indices)}개 상품, K={k_val}, {met}")
    else:
        print(f"  가격대 {cat} KNN 미생성 (상품 {len(indices)}개) → 전체 KNN fallback")

print(f"  가격대별 KNN: {len(knn_by_cat)}개 생성")

# ─── 5. Leave-one-out 검증 (가격대별 KNN + 편향 보정) ─────────

print("\n[5/6] Leave-one-out 검증 중...")

total_change_errors = []
daily_errors = []  # 일별 오차
direction_correct = 0
total_tested = 0

# 가격대별 오차 수집
cat_change_errors = {i: [] for i in range(5)}

# 가격대별 편향 수집
cat_biases = {i: [] for i in range(5)}

for i in range(len(X)):
    cat = get_price_category(X[i, 0])
    K = best_K_by_cat.get(cat, K_global)

    # 가격대별 KNN 사용 (가능하면)
    if cat in knn_by_cat:
        cat_idx = cat_indices_map[cat]
        # 자기 자신의 cat 내 인덱스 찾기
        local_idx = cat_idx.index(i)
        knn_cat = knn_by_cat[cat]
        # 카테고리 스케일링된 데이터 사용
        query = cat_X_scaled[cat][local_idx:local_idx+1]
        distances, indices = knn_cat.kneighbors(query)
        # cat 내 인덱스 → 원본 인덱스 매핑, 자기 자신 제외
        neighbor_indices = []
        neighbor_dists = []
        for j, idx_in_cat in enumerate(indices[0]):
            orig_idx = cat_idx[idx_in_cat]
            if orig_idx != i:
                neighbor_indices.append(orig_idx)
                neighbor_dists.append(max(distances[0][j], 1e-6))
            if len(neighbor_indices) >= K:
                break
    else:
        # 전체 KNN fallback
        distances, indices = knn_global.kneighbors(X_scaled[i:i+1])
        neighbor_indices = []
        neighbor_dists = []
        for j, idx in enumerate(indices[0]):
            if idx != i:
                neighbor_indices.append(idx)
                neighbor_dists.append(max(distances[0][j], 1e-6))
            if len(neighbor_indices) >= K:
                break

    if len(neighbor_indices) == 0:
        continue

    # 거리 가중 평균
    weights = [1.0 / d for d in neighbor_dists]
    weight_sum = sum(weights)
    weights = [w / weight_sum for w in weights]

    # 유사 상품들의 가중 일평균 변동률
    predicted_daily = sum(daily_rates[idx] * w for idx, w in zip(neighbor_indices, weights))
    actual_daily = daily_rates[i]
    cat_biases[cat].append(predicted_daily - actual_daily)

    # 예측 패턴 (가중 평균)
    predicted_pattern = np.zeros(pattern_matrix.shape[1])
    for idx, w in zip(neighbor_indices, weights):
        predicted_pattern += pattern_matrix[idx] * w

    # 실제 패턴
    actual_pattern = pattern_matrix[i]

    # 전체 변동률 오차
    pred_total = predicted_pattern[-1]
    actual_total = actual_pattern[-1]
    err = abs(pred_total - actual_total)
    total_change_errors.append(err)
    cat_change_errors[cat].append(err)

    # 일별 오차
    daily_err = np.mean(np.abs(predicted_pattern - actual_pattern))
    daily_errors.append(daily_err)

    # 방향 정확도
    pred_dir = 'up' if pred_total > 2 else ('down' if pred_total < -2 else 'stable')
    actual_dir = 'up' if actual_total > 2 else ('down' if actual_total < -2 else 'stable')
    if pred_dir == actual_dir:
        direction_correct += 1

    total_tested += 1

# 가격대별 편향 보정값 계산
bias_corrections = {}
for cat in range(5):
    if cat_biases[cat]:
        bias_corrections[cat] = float(np.mean(cat_biases[cat]))
    else:
        bias_corrections[cat] = 0.0

print(f"  테스트 상품: {total_tested}개")
print(f"  전체 변동률 MAE: {np.mean(total_change_errors):.2f}%p")
print(f"  일별 변동률 MAE: {np.mean(daily_errors):.2f}%p")
print(f"  방향 정확도: {direction_correct}/{total_tested} ({direction_correct/total_tested*100:.1f}%)")

# 가격대별 편향 보정값 및 MAE 출력
print(f"\n  가격대별 결과:")
cat_labels = ['<100만', '100-150만', '150-200만', '200-300만', '300만+']
for cat in range(5):
    cnt = len(cat_biases[cat])
    bias = bias_corrections[cat]
    cat_mae = np.mean(cat_change_errors[cat]) if cat_change_errors[cat] else 0
    k_val = best_K_by_cat.get(cat, K_global)
    met = best_metric_by_cat.get(cat, 'euclidean')
    print(f"    가격대 {cat} ({cat_labels[cat]}): MAE={cat_mae:.2f}%p, bias={bias:+.4f}%/일, K={k_val}, {met}, 상품 {cnt}개")

# 오차 분포
print(f"\n  변동률 오차 분포:")
print(f"    1%p 이내: {sum(1 for e in total_change_errors if e <= 1)}/{total_tested} ({sum(1 for e in total_change_errors if e <= 1)/total_tested*100:.1f}%)")
print(f"    2%p 이내: {sum(1 for e in total_change_errors if e <= 2)}/{total_tested} ({sum(1 for e in total_change_errors if e <= 2)/total_tested*100:.1f}%)")
print(f"    5%p 이내: {sum(1 for e in total_change_errors if e <= 5)}/{total_tested} ({sum(1 for e in total_change_errors if e <= 5)/total_tested*100:.1f}%)")

# ─── 6. 모델 저장 ─────────────────────────────────────────────

print("\n[6/6] 모델 저장 중...")

trend_data = {
    'knn_global': knn_global,  # 전체 KNN (fallback)
    'knn_by_cat': knn_by_cat,  # 가격대별 KNN {0: knn0, 1: knn1, ...}
    'cat_indices_map': cat_indices_map,  # 가격대별 원본 인덱스 {0: [...], 1: [...], ...}
    'bias_corrections': bias_corrections,  # 가격대별 편향 보정값
    'scaler': scaler,  # 전체 스케일러 (fallback)
    'cat_scalers': cat_scalers,  # 카테고리별 스케일러
    'cat_feature_masks': cat_feature_masks,  # 카테고리별 피처 마스크 (price_category 제거)
    'best_K_by_cat': best_K_by_cat,  # 카테고리별 최적 K
    'best_metric_by_cat': best_metric_by_cat,  # 카테고리별 최적 거리 메트릭
    'feature_names': feature_names,
    'le_cpu_type': le_cpu_type,
    'le_gpu_type': le_gpu_type,
    'le_mem_type': le_mem_type,
    'le_form_type': le_form_type,
    'X_scaled': X_scaled,
    'X_raw': X,  # 원본 피처 행렬 (스케일링 전)
    'pattern_matrix': pattern_matrix,
    'daily_rates': daily_rates,
    'volatilities': np.array(volatility_rows, dtype=np.float32),  # 상품별 변동성 (CV%)
    'cat_uncertainty_ref': cat_uncertainty_ref,  # 카테고리별 불확실성 기준치
    'flat_threshold': FLAT_THRESHOLD,  # 횡보 판정 임계값
    'raw_prices': raw_prices_rows,
    'product_ids': product_ids,
    'product_codes': product_codes,
    'dates': all_dates,
    'last_history_date': all_dates[-1],  # 히스토리 마지막 날짜 (1/11)
    'K': K_global,  # 기본 K (fallback)
    # 검증 결과
    'validation': {
        'total_tested': total_tested,
        'change_mae': round(np.mean(total_change_errors), 2),
        'daily_mae': round(np.mean(daily_errors), 2),
        'direction_accuracy': round(direction_correct / total_tested * 100, 1),
        'within_1pct': sum(1 for e in total_change_errors if e <= 1),
        'within_2pct': sum(1 for e in total_change_errors if e <= 2),
        'within_5pct': sum(1 for e in total_change_errors if e <= 5),
        'bias_corrections': bias_corrections,
        'cat_mae': {cat: round(np.mean(errs), 2) if errs else 0 for cat, errs in cat_change_errors.items()},
        'best_K_by_cat': best_K_by_cat,
        'best_metric_by_cat': best_metric_by_cat,
    }
}

with open('models/trend_model.pkl', 'wb') as f:
    pickle.dump(trend_data, f)
print("  models/trend_model.pkl 저장 완료")

# 히스토리 원본도 저장 (웹앱에서 실제 데이터 표시용)
history_cache = {}
for pid, pat in patterns.items():
    prod = prod_by_id.get(pid)
    if not prod:
        continue
    code = str(prod.get('product_code', ''))
    history_cache[code] = {
        'prices': pat['prices'],
        'dates': pat['dates'],
        'daily_rate': round(pat['daily_rate'], 4),
        'total_change_pct': round(pat['total_change_pct'], 2),
        'volatility': round(pat['volatility'], 2),
        'first_price': pat['first_price'],
        'last_price': pat['last_price'],
    }

with open('models/trend_history_cache.pkl', 'wb') as f:
    pickle.dump(history_cache, f)
print(f"  models/trend_history_cache.pkl 저장 완료 ({len(history_cache)}개 상품)")

print("\n" + "=" * 60)
print("학습 완료!")
print(f"  학습 상품: {len(X)}개")
print(f"  피처 수: {len(feature_names)}개 (카테고리 KNN: {len(cat_feature_masks[0])}개)")
print(f"  기본 K: {K_global}, 카테고리별: {best_K_by_cat}")
print(f"  카테고리별 메트릭: {best_metric_by_cat}")
print(f"  가격대별 KNN: {len(knn_by_cat)}개")
print(f"  방향 정확도: {direction_correct/total_tested*100:.1f}%")
print(f"  변동률 MAE: {np.mean(total_change_errors):.2f}%p")
for cat in range(5):
    cat_mae = np.mean(cat_change_errors[cat]) if cat_change_errors[cat] else 0
    print(f"    가격대 {cat} ({cat_labels[cat]}): MAE={cat_mae:.2f}%p")
print(f"  편향 보정: {bias_corrections}")
print("=" * 60)
