"""
추세 모델 적합도 테스트 스크립트
- 카테고리 112756(데스크탑PC) 상품 대상
- 웹앱 API로 크롤링하여 예측 시세 vs 실제 가격 비교
"""
import json
import os
import pickle
import requests
import time
import numpy as np
import sys
import io
from datetime import datetime

# 프로젝트 루트로 작업 디렉토리 이동
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(_PROJECT_ROOT)

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

API_BASE = "http://localhost:5000"

# 1) 테스트 대상 상품 선정
with open('models/trend_model.pkl', 'rb') as f:
    data = pickle.load(f)

with open('data/db_export/danawa_db_products.json', 'r', encoding='utf-8') as f:
    old_prods = json.load(f)

cat_codes = set()
for p in old_prods:
    if str(p.get('category_id', '')) == '112756' and p.get('product_code'):
        cat_codes.add(str(p['product_code']))

codes = data['product_codes']
daily_rates = data['daily_rates']

# 카테고리 112756 상품만 필터
cat_items = [(codes[i], daily_rates[i]) for i in range(len(codes)) if codes[i] in cat_codes]
cat_items.sort(key=lambda x: x[1])  # 변동률 순 정렬

# 골고루 20개 샘플링
n = len(cat_items)
step = max(1, n // 20)
test_codes = [cat_items[i][0] for i in range(0, n, step)][:20]

print(f"="*60)
print(f"추세 모델 적합도 테스트")
print(f"테스트 대상: 카테고리 112756, {len(test_codes)}개 상품")
print(f"테스트 시각: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
print(f"="*60)

# 2) 크롤링 테스트
results = []
errors_list = []

for i, pcode in enumerate(test_codes):
    url = f"https://prod.danawa.com/info/?pcode={pcode}&cate=112756"
    print(f"\n[{i+1}/{len(test_codes)}] pcode={pcode}")
    print(f"  URL: {url}")

    try:
        resp = requests.post(f"{API_BASE}/api/crawl", json={"url": url}, timeout=120)
        data_resp = resp.json()

        if not data_resp.get('success', True):
            print(f"  ❌ 크롤링 실패: {data_resp.get('error', 'unknown')}")
            continue

        crawled_price = data_resp.get('price', 0)
        predicted_price = data_resp.get('predicted_price', 0)
        trend = data_resp.get('trend')

        if not trend:
            print(f"  ⚠ 추세 데이터 없음 (크롤링가: {crawled_price:,}원)")
            continue

        db_price = trend.get('db_price', 0)
        today_predicted = trend.get('today_predicted_price', 0)
        trend_error = trend.get('trend_error')
        daily_rate = trend.get('daily_rate', 0)
        direction = trend.get('direction', '?')
        has_real = trend.get('has_real_data', False)
        total_change = trend.get('total_predicted_change_pct', 0)

        result = {
            'pcode': pcode,
            'db_price': db_price,
            'today_predicted': today_predicted,
            'crawled_price': crawled_price,
            'trend_error': trend_error,
            'daily_rate': daily_rate,
            'direction': direction,
            'has_real': has_real,
            'total_change': total_change,
            'ai_predicted': predicted_price,
        }
        results.append(result)

        dir_symbol = {'up': '↑', 'down': '↓', 'stable': '→'}.get(direction, '?')
        print(f"  DB가격: {db_price:,}원 → 예측시세: {today_predicted:,}원 → 실제: {crawled_price:,}원")
        print(f"  추세: {dir_symbol} ({total_change:+.2f}%), 일변동: {daily_rate:+.4f}%/일")
        if trend_error is not None:
            print(f"  시세예측오차: {trend_error:.1f}%")
            errors_list.append(trend_error)

    except Exception as e:
        print(f"  ❌ 에러: {e}")

    # 크롤링 간격
    time.sleep(2)

# 3) 결과 분석
print(f"\n{'='*60}")
print(f"테스트 결과 요약")
print(f"{'='*60}")
print(f"테스트 상품: {len(test_codes)}개")
print(f"성공: {len(results)}개")

if errors_list:
    errors_arr = np.array(errors_list)
    abs_errors = np.abs(errors_arr)

    print(f"\n--- 시세 예측 정확도 ---")
    print(f"평균 오차 (MAE): {np.mean(abs_errors):.2f}%")
    print(f"중앙값 오차: {np.median(abs_errors):.2f}%")
    print(f"표준편차: {np.std(abs_errors):.2f}%")
    print(f"최소 오차: {np.min(abs_errors):.2f}%")
    print(f"최대 오차: {np.max(abs_errors):.2f}%")

    print(f"\n--- 오차 분포 ---")
    print(f"  5% 이내: {np.sum(abs_errors <= 5)}/{len(abs_errors)} ({np.sum(abs_errors <= 5)/len(abs_errors)*100:.0f}%)")
    print(f" 10% 이내: {np.sum(abs_errors <= 10)}/{len(abs_errors)} ({np.sum(abs_errors <= 10)/len(abs_errors)*100:.0f}%)")
    print(f" 15% 이내: {np.sum(abs_errors <= 15)}/{len(abs_errors)} ({np.sum(abs_errors <= 15)/len(abs_errors)*100:.0f}%)")
    print(f" 20% 이내: {np.sum(abs_errors <= 20)}/{len(abs_errors)} ({np.sum(abs_errors <= 20)/len(abs_errors)*100:.0f}%)")
    print(f" 20% 초과: {np.sum(abs_errors > 20)}/{len(abs_errors)} ({np.sum(abs_errors > 20)/len(abs_errors)*100:.0f}%)")

    # 방향 정확도
    direction_correct = 0
    direction_total = 0
    for r in results:
        if r['trend_error'] is None:
            continue
        actual_change = (r['crawled_price'] - r['db_price']) / r['db_price'] * 100
        predicted_change = r['total_change']
        # 방향이 같은지
        if (actual_change > 2 and predicted_change > 2) or \
           (actual_change < -2 and predicted_change < -2) or \
           (abs(actual_change) <= 2 and abs(predicted_change) <= 2):
            direction_correct += 1
        direction_total += 1

    if direction_total > 0:
        print(f"\n--- 방향 예측 ---")
        print(f"방향 정확도: {direction_correct}/{direction_total} ({direction_correct/direction_total*100:.0f}%)")

    # AI 가격 예측 vs 시세 예측 비교
    ai_errors = []
    for r in results:
        if r['ai_predicted'] and r['crawled_price'] > 0:
            ai_err = abs(r['ai_predicted'] - r['crawled_price']) / r['crawled_price'] * 100
            ai_errors.append(ai_err)

    if ai_errors:
        print(f"\n--- AI 가격예측 vs 시세예측 비교 ---")
        print(f"AI 가격예측 MAE: {np.mean(ai_errors):.2f}%")
        print(f"시세예측 MAE:    {np.mean(abs_errors):.2f}%")

    # 상세 결과 테이블
    print(f"\n--- 상세 결과 ---")
    print(f"{'pcode':<12} {'DB가격':>12} {'예측시세':>12} {'실제가격':>12} {'오차':>8} {'방향':>4} {'일변동률':>10}")
    print("-" * 80)
    for r in results:
        err_str = f"{r['trend_error']:.1f}%" if r['trend_error'] is not None else "N/A"
        dir_sym = {'up': '↑', 'down': '↓', 'stable': '→'}.get(r['direction'], '?')
        print(f"{r['pcode']:<12} {r['db_price']:>12,} {r['today_predicted']:>12,} {r['crawled_price']:>12,} {err_str:>8} {dir_sym:>4} {r['daily_rate']:>+10.4f}")

# 결과 저장
with open('trend_test_results.json', 'w', encoding='utf-8') as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
print(f"\n결과 저장: trend_test_results.json")
