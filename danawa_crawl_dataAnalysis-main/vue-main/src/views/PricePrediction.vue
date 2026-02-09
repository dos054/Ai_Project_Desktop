<template>
  <div class="prediction-page">
    <div class="wrap">
      <header>
        <h1>PC 지금 살까?</h1>
        <p>AI가 분석하는 데스크탑 PC 구매 타이밍</p>
      </header>

      <div class="input-bar">
        <input type="text" v-model="productUrl" placeholder="궁금한 PC의 다나와 URL을 붙여넣으세요" @keypress.enter="run">
        <button class="btn-go" :disabled="loading" @click="run">분석하기</button>
      </div>
      <div v-if="loading" class="loading-msg">{{ loadingMsg }}</div>

      <!-- ============ 결과 ============ -->
      <div v-if="result">

        <!-- 1. 판정 -->
        <div :class="['verdict-card', recType]">
          <div class="sig-light">{{ recIcon }}</div>
          <div class="v-title">{{ recTitle }}</div>
          <div class="v-reason">{{ recReason }}</div>
          <span :class="['conf-pill', confidence]">{{ confLabel }}</span>
          <div class="prod-strip">
            <img :src="result.image_url || ''" alt="">
            <div class="ps-text">
              <div class="ps-name">{{ result.name || '상품명 없음' }}</div>
              <div class="ps-mfr">{{ result.manufacturer || '' }}</div>
            </div>
          </div>
        </div>

        <!-- 2. 가격 비교 -->
        <div class="price-card">
          <div class="sec-title">적정가 비교</div>
          <div class="price-gauge">
            <div class="gauge-track">
              <div class="gauge-marker" :style="gaugeMarkerStyle"></div>
            </div>
            <div class="gauge-labels">
              <span>저렴</span><span>적정</span><span>비쌈</span>
            </div>
          </div>
          <div class="price-nums">
            <div class="pn-block">
              <div class="pn-label">현재 판매가</div>
              <div class="pn-value cur">{{ formatPrice(result.price) }}</div>
            </div>
            <div class="pn-vs">vs</div>
            <div class="pn-block">
              <div class="pn-label">AI 적정가</div>
              <div class="pn-value ai">{{ formatPrice(result.predicted_price) }}</div>
            </div>
          </div>
          <div :class="['diff-badge', diffClass]">{{ diffText }}</div>
          <div class="how-toggle">
            <button class="how-btn" :class="{ open: showHowPrice }" @click="showHowPrice = !showHowPrice">
              <span class="how-icon">&#9654;</span> 이 가격은 어떻게 예측했나요?
            </button>
            <div class="how-body" :class="{ show: showHowPrice }">
              <div class="how-step">
                <div class="how-num">1</div>
                <div class="how-step-text">이 PC의 <b>상품 이미지</b>와 <b>스펙(CPU, GPU, RAM, 저장장치 등)</b>을 AI가 동시에 분석합니다.</div>
              </div>
              <div class="how-step">
                <div class="how-num">2</div>
                <div class="how-step-text">각기 다른 방식으로 학습된 <b>4개 AI 모델</b>이 각각 가격을 예측합니다.</div>
              </div>
              <div class="how-step">
                <div class="how-num">3</div>
                <div class="how-step-text">가격대별로 가장 잘 맞는 모델에 <b>더 높은 가중치</b>를 줘서 최종 적정가를 산출합니다.</div>
              </div>
              <div class="how-stat-row">
                <div class="how-stat">학습 데이터 <span>3,600+</span>건</div>
                <div class="how-stat">앙상블 모델 <span>4</span>개</div>
                <div class="how-stat">평균 오차 <span>6.4%</span></div>
              </div>
              <div class="how-biz">이미지만 보고 비슷해 보이는 PC도, 내부 스펙 차이로 가격이 크게 다릅니다. AI가 눈에 보이지 않는 성능 차이까지 반영해 적정가를 알려드립니다.</div>
            </div>
          </div>
        </div>

        <!-- 3. 시세 추세 + 차트 -->
        <div v-if="trend" class="trend-card">
          <div class="sec-title">시세 추세</div>
          <div class="trend-header">
            <span :class="['trend-dir', trend.direction || 'stable']">{{ trendDirLabel }}</span>
            <div class="trend-nums">
              <span class="tn-item"><span class="tn-label">1월 대비</span> <span :style="{ color: changeColor }">{{ changeText }}</span></span>
              <span class="tn-item"><span class="tn-label">일평균</span> <span :style="{ color: dailyColor }">{{ dailyText }}</span></span>
            </div>
          </div>
          <div class="trend-insight" v-html="trendInsight"></div>
          <div class="chart-wrap"><canvas ref="trendChartCanvas"></canvas></div>
          <div class="chart-legend" v-html="chartLegendHtml"></div>
          <div class="today-compare" v-if="todayCompareHtml" v-html="todayCompareHtml"></div>
          <div class="how-toggle">
            <button class="how-btn" :class="{ open: showHowTrend }" @click="showHowTrend = !showHowTrend">
              <span class="how-icon">&#9654;</span> 시세는 어떻게 예측하나요?
            </button>
            <div class="how-body" :class="{ show: showHowTrend }">
              <div class="how-step">
                <div class="how-num">1</div>
                <div class="how-step-text">이 PC와 <b>비슷한 스펙·가격대</b>의 상품을 데이터베이스에서 찾습니다.</div>
              </div>
              <div class="how-step">
                <div class="how-num">2</div>
                <div class="how-step-text">유사 상품들의 <b>실제 가격 변동 히스토리</b>를 분석합니다. (최근 10일간)</div>
              </div>
              <div class="how-step">
                <div class="how-num">3</div>
                <div class="how-step-text">유사도가 높은 상품일수록 더 큰 비중을 두어 <b>향후 가격 방향</b>을 예측합니다.</div>
              </div>
              <div class="how-stat-row">
                <div class="how-stat">비교 상품 <span>1,200+</span>개</div>
                <div class="how-stat">분석 피처 <span>14</span>개</div>
                <div class="how-stat">방향 적중률 <span>63%</span></div>
              </div>
              <div class="how-biz">같은 가격대의 비슷한 PC가 최근 올랐다면, 이 PC도 오를 가능성이 높습니다. 시장 흐름을 파악해 구매 타이밍을 잡을 수 있도록 도와드립니다.</div>
            </div>
          </div>
        </div>

        <!-- 3.5 유사 외형 제품 -->
        <div v-if="similarItems.length" class="similar-card">
          <div class="sec-title">외형이 비슷한 제품</div>
          <div class="similar-grid">
            <a v-for="item in similarItems" :key="item.product_code"
               :href="'https://prod.danawa.com/info/?pcode=' + item.product_code"
               target="_blank" class="sim-item">
              <img :src="'/flask-api/images/' + item.image_file" :alt="item.name || item.product_code"
                   @error="$event.target.style.display='none'">
              <div class="si-name" :title="item.name || item.product_code">{{ item.name || item.product_code }}</div>
              <div class="si-price">{{ item.price ? item.price.toLocaleString() + '원' : '-' }}</div>
              <div class="si-sim">유사도 {{ (item.similarity * 100).toFixed(1) }}%</div>
            </a>
          </div>
        </div>

        <!-- 4. 데이터셋 보기 -->
        <div style="text-align:center; margin-bottom:20px;">
          <router-link to="/dataset" style="
              display:inline-block; padding:14px 32px; background:#6d28d9; color:#fff;
              border-radius:14px; text-decoration:none; font-weight:700; font-size:0.9rem;
              box-shadow:0 2px 8px rgba(109,40,217,0.25);
          ">학습 데이터셋 보기 (3,600+ 상품)</router-link>
        </div>

        <!-- 5. 상세 (접기) -->
        <div class="detail-section">
          <div class="detail-card">
            <div class="collapse-btn" @click="showDetail = !showDetail">
              <span>{{ showDetail ? '&#9660;' : '&#9654;' }}</span> 상세 정보 (벤치마크 · 스펙 · 앙상블 계산식)
            </div>
            <div class="collapse-body" :class="{ show: showDetail }">
              <div class="info-box">
                <div class="info-box-title">벤치마크</div>
                <div class="info-grid">
                  <div class="info-item"><span class="key">CPU</span><span class="val">{{ cpuBenchText }}</span></div>
                  <div class="info-item"><span class="key">GPU</span><span class="val">{{ gpuBenchText }}</span></div>
                </div>
              </div>
              <div class="info-box">
                <div class="info-box-title">주요 스펙</div>
                <div class="spec-tags">
                  <template v-if="result.key_specs && Object.keys(result.key_specs).length">
                    <span v-for="(v, k) in result.key_specs" :key="k" class="spec-tag">
                      <span class="key">{{ k }}:</span><span class="val">{{ v }}</span>
                    </span>
                  </template>
                  <span v-else style="color:#64748b;">스펙 정보 없음</span>
                </div>
              </div>
              <div class="info-box">
                <div class="info-box-title">앙상블 계산식 <span style="color:#fcd34d;margin-left:6px;">{{ result.price_range ? '(' + result.price_range + ')' : '' }}</span></div>
                <div v-if="result.calculation" class="calc-box" v-html="calcHtml"></div>
              </div>
              <div v-if="trend" class="info-box">
                <div class="info-box-title">추세 상세</div>
                <div class="info-grid">
                  <div class="info-item"><span class="key">DB 가격 (1월)</span><span class="val">{{ trend.db_price ? trend.db_price.toLocaleString() + '원' : '-' }}</span></div>
                  <div class="info-item"><span class="key">경과일</span><span class="val">{{ trend.days_since_history !== undefined ? trend.days_since_history + '일' : '-' }}</span></div>
                  <div class="info-item"><span class="key">시세 예측 오차</span><span class="val" :style="{ color: trendErrorColor }">{{ trend.trend_error != null ? trend.trend_error + '%' : '-' }}</span></div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- 시장 동향 -->
      <div v-if="market" class="market-card">
        <h2>PC 시장 동향</h2>
        <div class="mkt-desc" style="font-size:0.84rem; color:#6b7280; margin-bottom:18px; line-height:1.6; font-weight:500;">
          AI 적정가 학습에 <b style="color:#1d1d1f;">3,600+</b>개 상품 데이터를 사용하고, 그 중 실시간 가격 추적 중인 <b style="color:#1d1d1f;">{{ market.total_products }}</b>개 상품의 시세 변동을 분석합니다.
        </div>
        <div class="mkt-grid">
          <div class="mkt-stat"><div class="big" style="color:#2563eb;">{{ market.total_products }}</div><div class="sub">시세 추적 중</div></div>
          <div class="mkt-stat"><div class="big" style="color:#dc2626;">{{ market.total_up }}</div><div class="sub">상승 (>2%)</div></div>
          <div class="mkt-stat"><div class="big" style="color:#ca8a04;">{{ market.total_stable }}</div><div class="sub">보합</div></div>
          <div class="mkt-stat"><div class="big" style="color:#16a34a;">{{ market.total_down }}</div><div class="sub">하락 (&lt;-2%)</div></div>
        </div>
        <table class="t-table">
          <thead><tr><th>가격대</th><th>평균 변동률</th><th>상품 수</th><th class="bar-cell">상승 / 보합 / 하락</th></tr></thead>
          <tbody>
            <tr v-for="r in market.by_price_range" :key="r.range">
              <td>{{ r.range }}</td>
              <td :style="{ color: r.avg_change > 0 ? '#dc2626' : (r.avg_change < 0 ? '#16a34a' : '#ca8a04') }">{{ r.avg_change > 0 ? '+' : '' }}{{ r.avg_change }}%</td>
              <td>{{ r.total }}</td>
              <td class="bar-cell">
                <div class="t-bar">
                  <div class="up-b" :style="{ width: ((r.up / (r.total || 1)) * 100).toFixed(0) + '%' }"></div>
                  <div class="st-b" :style="{ width: ((r.stable / (r.total || 1)) * 100).toFixed(0) + '%' }"></div>
                  <div class="dn-b" :style="{ width: ((r.down / (r.total || 1)) * 100).toFixed(0) + '%' }"></div>
                </div>
                <div style="font-size:0.7rem;color:#64748b;margin-top:3px;">{{ r.up }} / {{ r.stable }} / {{ r.down }}</div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="footer"><a @click="showModal = true">AI 모델 설명 보기</a></div>

    <!-- 모달 -->
    <div class="modal-bg" :class="{ show: showModal }" @click.self="showModal = false">
      <div class="modal" @click.stop>
        <div class="modal-head">
          <h2>AI 모델 설명</h2>
          <button class="modal-x" @click="showModal = false">&times;</button>
        </div>
        <div class="msec">
          <h3>멀티모달 가격 예측</h3>
          <p>이미지와 스펙 데이터를 동시에 분석하는 멀티모달 AI로 가격을 예측합니다.</p>
          <div class="tlist">
            <span class="titem">ResNet18 (이미지)</span><span class="titem">Cross-Attention</span>
            <span class="titem">Gated Fusion</span><span class="titem">PyTorch</span>
          </div>
        </div>
        <div class="msec">
          <h3>4개 앙상블 모델</h3>
          <p>각기 다른 방식으로 학습된 4개 모델의 예측을 가격대별 최적 가중치로 결합합니다.</p>
          <div class="mcards">
            <div class="mcard"><h4>Base</h4><p>기본 멀티모달. 이미지+스펙 균형</p></div>
            <div class="mcard"><h4>V1</h4><p>로그 스케일. 고가 제품 특화</p></div>
            <div class="mcard"><h4>V2</h4><p>로그 스케일 + 정규화 강화</p></div>
            <div class="mcard"><h4>V3</h4><p>제조사 정보 강화</p></div>
          </div>
        </div>
        <div class="msec">
          <h3>시세 예측 (유사 상품 패턴 매칭)</h3>
          <p>1,200개 상품의 10일간 실제 가격 변동 패턴을 학습합니다.
             새 상품이 들어오면 스펙/가격대가 유사한 K개 상품의 실제 가격 패턴을 가중 평균하여
             향후 10일간의 가격 궤적을 예측합니다.</p>
          <div class="tlist">
            <span class="titem">KNN (유사도 매칭)</span><span class="titem">14개 피처</span>
            <span class="titem">1,200개 학습 데이터</span><span class="titem">거리 가중 평균</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, nextTick } from 'vue';
import axios from 'axios';
import Chart from 'chart.js/auto';

const productUrl = ref('');
const loading = ref(false);
const loadingMsg = ref('');
const result = ref(null);
const trend = ref(null);
const market = ref(null);
const similarItems = ref([]);
const showHowPrice = ref(false);
const showHowTrend = ref(false);
const showDetail = ref(false);
const showModal = ref(false);
const trendChartCanvas = ref(null);
let chartInst = null;

const recType = computed(() => trend.value?.rec_type || 'neutral');
const recIcon = computed(() => {
  const icons = { buy: '\u2714', wait: '\u23F3', neutral: '\u2501' };
  return icons[recType.value] || icons.neutral;
});
const recTitle = computed(() => {
  const titles = { buy: '지금 사세요!', wait: '조금 기다리세요', neutral: '적정 수준입니다' };
  return titles[recType.value] || titles.neutral;
});
const direction = computed(() => trend.value?.direction || 'stable');
const confidence = computed(() => trend.value?.confidence || result.value?.price_analysis?.confidence || 'medium');
const confLabel = computed(() => {
  const labels = { high: '신뢰도 높음', medium: '신뢰도 보통', low: '신뢰도 낮음' };
  return labels[confidence.value] || labels.medium;
});
const recReason = computed(() => {
  const rec = recType.value, dir = direction.value;
  if (rec === 'buy' && dir === 'up') return '가격이 상승 중이고, 적정가보다 저렴합니다';
  if (rec === 'buy' && dir === 'stable') return '적정가보다 저렴한 가격입니다';
  if (rec === 'buy') return '적정가보다 저렴한 가격입니다';
  if (rec === 'wait' && dir === 'down') return '가격이 하락 중입니다. 더 내려갈 수 있어요';
  if (rec === 'wait') return '적정가보다 비싼 가격입니다. 대기를 추천합니다';
  if (rec === 'neutral' && dir === 'up') return '가격이 상승 중이지만, 아직 적정 수준입니다';
  if (rec === 'neutral' && dir === 'down') return '가격이 하락 중이고, 적정 수준입니다';
  return '현재 적정 수준의 가격입니다';
});

const gaugeMarkerStyle = computed(() => {
  const ap = result.value?.price || 0, pp = result.value?.predicted_price || 0;
  if (!ap || !pp) return {};
  const ratio = ap / pp;
  let pct = ((ratio - 0.85) / 0.30) * 100;
  pct = Math.max(2, Math.min(98, pct));
  let bg;
  if (ratio < 0.97) bg = '#22c55e';
  else if (ratio > 1.03) bg = '#ef4444';
  else bg = '#eab308';
  return { left: pct + '%', background: bg };
});

const diffClass = computed(() => {
  const ap = result.value?.price || 0, pp = result.value?.predicted_price || 0;
  if (!ap || !pp) return 'fair';
  const diff = ap - pp, th = pp * 0.03;
  if (diff < -th) return 'cheap';
  if (diff > th) return 'expensive';
  return 'fair';
});
const diffText = computed(() => {
  const ap = result.value?.price || 0, pp = result.value?.predicted_price || 0;
  if (!ap || !pp) return '-';
  const diff = ap - pp, abs = Math.abs(diff), th = pp * 0.03;
  const txt = abs >= 10000 ? Math.round(abs / 10000) + '만원' : abs.toLocaleString() + '원';
  if (diff < -th) return txt + ' 저렴해요';
  if (diff > th) return txt + ' 비싸요';
  return '적정 수준';
});

const trendDirLabel = computed(() => {
  const labels = { up: '가격 상승 중 \u2197', down: '가격 하락 중 \u2198', stable: '가격 유지 중 \u2192' };
  return labels[trend.value?.direction] || labels.stable;
});
const totalChange = computed(() => trend.value?.total_predicted_change_pct || 0);
const changeText = computed(() => (totalChange.value > 0 ? '+' : '') + totalChange.value + '%');
const changeColor = computed(() => totalChange.value > 2 ? '#dc2626' : (totalChange.value < -2 ? '#16a34a' : '#ca8a04'));
const dailyRate = computed(() => trend.value?.daily_rate || 0);
const dailyText = computed(() => (dailyRate.value > 0 ? '+' : '') + dailyRate.value + '%/일');
const dailyColor = computed(() => dailyRate.value > 0 ? '#dc2626' : (dailyRate.value < 0 ? '#16a34a' : '#64748b'));

const trendInsight = computed(() => {
  if (!trend.value) return '';
  const dir = trend.value.direction || 'stable';
  const cv = totalChange.value;
  const absCv = Math.abs(cv);
  const days = trend.value.days_since_history || 0;
  let insight = '', actionClass = 'neutral-hint', actionText = '';
  if (dir === 'up') {
    if (absCv > 5) {
      insight = `유사 상품들의 가격이 <b>${days}일간 ${absCv}%</b> 올랐습니다. 상승폭이 큰 편이에요.`;
      actionText = '더 오르기 전에 구매를 고려해보세요'; actionClass = 'buy-hint';
    } else {
      insight = `유사 상품들의 가격이 소폭 상승 중입니다. (<b>${days}일간 ${absCv}%</b>)`;
      actionText = '급등 신호는 아니지만, 가격이 올라가는 추세입니다'; actionClass = 'buy-hint';
    }
  } else if (dir === 'down') {
    if (absCv > 5) {
      insight = `유사 상품들의 가격이 <b>${days}일간 ${absCv}%</b> 떨어졌습니다. 하락폭이 큰 편이에요.`;
      actionText = '조금 더 기다리면 더 저렴하게 살 수 있어요'; actionClass = 'wait-hint';
    } else {
      insight = `유사 상품들의 가격이 소폭 하락 중입니다. (<b>${days}일간 ${absCv}%</b>)`;
      actionText = '아직 내려가는 중이니 서두를 필요 없어요'; actionClass = 'wait-hint';
    }
  } else {
    insight = `유사 상품들의 가격이 <b>${days}일간 거의 변동 없이</b> 유지되고 있습니다.`;
    actionText = '급한 변동이 없으니 가격 비교 후 판단하세요'; actionClass = 'neutral-hint';
  }
  return insight + `<br><span class="ti-action ${actionClass}">\u2192 ${actionText}</span>`;
});

const chartLegendHtml = computed(() => {
  if (!trend.value) return '';
  let h = '';
  if (trend.value.actual_history?.length) h += '<span><span class="legend-dot" style="background:#0071e3;"></span>실제 히스토리</span>';
  if (trend.value.predicted_trajectory?.length) h += '<span><span class="legend-dot" style="background:#7c3aed;"></span>유사 상품 예측</span>';
  return h;
});

const todayCompareHtml = computed(() => {
  if (!trend.value) return '';
  let boxes = '';
  if (trend.value.today_predicted_price) {
    boxes += `<div class="today-box pred"><div class="tb-dot"></div><span>오늘 예측 <b>${trend.value.today_predicted_price.toLocaleString()}원</b></span></div>`;
  }
  if (trend.value.crawled_price) {
    boxes += `<div class="today-box actual"><div class="tb-dot"></div><span>오늘 실제 <b>${trend.value.crawled_price.toLocaleString()}원</b></span></div>`;
  }
  if (trend.value.today_predicted_price && trend.value.crawled_price) {
    const diff = trend.value.crawled_price - trend.value.today_predicted_price;
    const abs = Math.abs(diff);
    const sign = diff > 0 ? '+' : '-';
    const txt = abs >= 10000 ? sign + Math.round(abs / 10000) + '만원' : sign + abs.toLocaleString() + '원';
    boxes += `<div class="today-box diff-b">차이 <b>${txt}</b></div>`;
  }
  return boxes;
});

const cpuBenchText = computed(() => {
  const bi = result.value?.benchmark_info;
  if (!bi?.cpu_model) return '-';
  return `${bi.cpu_model} (${bi.cpu_score.toLocaleString()}점)`;
});
const gpuBenchText = computed(() => {
  const bi = result.value?.benchmark_info;
  if (!bi?.gpu_model) return '-';
  return `${bi.gpu_model} (${bi.gpu_score.toLocaleString()}점)`;
});

const calcHtml = computed(() => {
  const c = result.value?.calculation;
  if (!c) return '';
  return `
    <div class="calc-line"><span class="model">Base</span><span class="formula">${c.base.price.toLocaleString()} &times; ${c.base.weight} =</span><span class="result">${c.base.contribution.toLocaleString()}원</span></div>
    <div class="calc-line"><span class="model">+ V1</span><span class="formula">${c.v1.price.toLocaleString()} &times; ${c.v1.weight} =</span><span class="result">${c.v1.contribution.toLocaleString()}원</span></div>
    <div class="calc-line"><span class="model">+ V2</span><span class="formula">${c.v2.price.toLocaleString()} &times; ${c.v2.weight} =</span><span class="result">${c.v2.contribution.toLocaleString()}원</span></div>
    <div class="calc-line"><span class="model">+ V3</span><span class="formula">${c.v3.price.toLocaleString()} &times; ${c.v3.weight} =</span><span class="result">${c.v3.contribution.toLocaleString()}원</span></div>
    <div class="calc-line calc-total"><span class="model">합계</span><span class="formula"></span><span class="result" style="color:#2563eb;">${result.value.predicted_price.toLocaleString()}원</span></div>`;
});

const trendErrorColor = computed(() => {
  const te = trend.value?.trend_error;
  if (te == null) return '';
  return te < 5 ? '#16a34a' : (te < 10 ? '#ca8a04' : '#dc2626');
});

function formatPrice(val) {
  return val ? val.toLocaleString() + '원' : '-';
}

async function run() {
  const url = productUrl.value.trim();
  if (!url) { alert('URL을 입력해주세요'); return; }
  loading.value = true;
  loadingMsg.value = 'AI가 가격을 분석하고 있습니다';
  result.value = null;
  trend.value = null;
  similarItems.value = [];
  try {
    const res = await axios.post('/flask-api/crawl', { url });
    const data = res.data;
    if (data.success) {
      result.value = data;
      trend.value = data.trend || null;
      loading.value = false;
      await nextTick();
      if (trend.value) drawChart(trend.value);
      if (data.product_code) loadSimilarImages(data.product_code);
    } else {
      loadingMsg.value = '오류: ' + data.error;
    }
  } catch (e) {
    loadingMsg.value = '오류: ' + e.message;
  } finally {
    if (result.value) loading.value = false;
  }
}

async function loadSimilarImages(productCode) {
  try {
    const res = await axios.get(`/flask-api/similar/${productCode}?limit=6`);
    const d = res.data;
    if (d.success && d.similar?.length) {
      similarItems.value = d.similar;
    }
  } catch (e) {
    console.error('유사 이미지 로드 실패:', e);
  }
}

function drawChart(trendData) {
  if (!trendChartCanvas.value) return;
  const ctx = trendChartCanvas.value.getContext('2d');
  if (chartInst) chartInst.destroy();
  const ds = [];
  let labels = [];
  const pred = trendData.predicted_trajectory, act = trendData.actual_history, hasReal = trendData.has_real_data;

  if (pred?.length) labels = pred.map(p => p.date.substring(5));
  else if (act?.length) labels = act.map(a => a.date.substring(5));

  if (pred?.length) {
    ds.push({
      label: '예측 시세', data: pred.map(p => p.price), borderColor: '#7c3aed', fill: false, tension: 0.35,
      pointRadius: 3, pointBackgroundColor: '#7c3aed', borderWidth: 2, borderDash: hasReal ? [6, 4] : []
    });
  }
  if (act?.length) {
    ds.push({
      label: '실제 가격', data: act.map(a => a.price), borderColor: '#0071e3', fill: false, tension: 0.35,
      pointRadius: 3, pointBackgroundColor: '#0071e3', borderWidth: 2, spanGaps: false
    });
  }

  chartInst = new Chart(ctx, {
    type: 'line', data: { labels, datasets: ds }, options: {
      responsive: true, maintainAspectRatio: false,
      plugins: {
        legend: { display: false }, tooltip: {
          backgroundColor: '#1d1d1f', titleColor: '#fff', bodyColor: '#fff',
          cornerRadius: 10, padding: 10, bodyFont: { weight: '500' },
          callbacks: { label: c => c.parsed.y === null ? '' : c.dataset.label + ': ' + c.parsed.y.toLocaleString() + '원' }
        }
      },
      scales: {
        x: { ticks: { color: '#9ca3af', font: { size: 10, family: 'Inter' } }, grid: { color: 'rgba(0,0,0,0.04)' } },
        y: { ticks: { color: '#9ca3af', font: { size: 10, family: 'Inter' }, callback: v => (v / 10000).toFixed(0) + '만' }, grid: { color: 'rgba(0,0,0,0.04)' } }
      }
    }
  });
}

async function loadMarket() {
  try {
    const r = await axios.get('/flask-api/trend-summary');
    const d = r.data;
    if (d.success) market.value = d;
  } catch (e) { console.error(e); }
}

onMounted(() => { loadMarket(); });
</script>

<style scoped>
.prediction-page {
  font-family: 'Inter', 'Segoe UI', sans-serif;
  background: #f5f5f7;
  min-height: 100vh;
  color: #1d1d1f;
}
.wrap { max-width: 680px; margin: 0 auto; padding: 24px 16px; }
header { text-align: center; padding: 36px 0 24px; }
header h1 { font-size: 1.9rem; font-weight: 900; letter-spacing: -0.5px; color: #1d1d1f; }
header p { color: #86868b; font-size: 0.9rem; margin-top: 6px; font-weight: 500; }

.input-bar { display: flex; gap: 10px; margin-bottom: 32px; }
.input-bar input {
  flex: 1; padding: 15px 20px; border: 1px solid #d2d2d7; border-radius: 12px;
  background: #ffffff; color: #1d1d1f; font-size: 0.92rem;
  transition: border-color .2s, box-shadow .2s; font-family: inherit;
}
.input-bar input:focus { outline: none; border-color: #0071e3; box-shadow: 0 0 0 4px rgba(0,113,227,0.12); }
.input-bar input::placeholder { color: #86868b; }
.btn-go {
  padding: 15px 28px; border: none; border-radius: 12px; background: #0071e3;
  color: #fff; font-size: 0.92rem; font-weight: 600; cursor: pointer; white-space: nowrap;
  transition: all .2s; font-family: inherit;
}
.btn-go:hover { background: #0077ed; box-shadow: 0 4px 16px rgba(0,113,227,0.3); }
.btn-go:disabled { opacity: .4; cursor: not-allowed; box-shadow: none; }

.loading-msg { color: #0071e3; text-align: center; padding: 14px; font-size: 0.92rem; font-weight: 500; }
.loading-msg::after { content: ''; animation: dots 1.5s infinite; }
@keyframes dots { 0%,20%{content:'.'} 40%{content:'..'} 60%,100%{content:'...'} }

.verdict-card {
  border-radius: 24px; padding: 44px 32px 36px; text-align: center;
  margin-bottom: 20px; position: relative; overflow: hidden; border: none;
}
.verdict-card::before {
  content: ''; position: absolute; top: -50%; left: -30%; width: 160%; height: 200%;
  border-radius: 50%; pointer-events: none;
}
.verdict-card.buy { background: linear-gradient(160deg, #ecfdf5, #d1fae5, #a7f3d0); box-shadow: 0 1px 2px rgba(0,0,0,0.04), 0 8px 32px rgba(34,197,94,0.15); }
.verdict-card.buy::before { background: radial-gradient(circle, rgba(34,197,94,0.08), transparent 60%); }
.verdict-card.wait { background: linear-gradient(160deg, #fff7ed, #ffedd5, #fed7aa); box-shadow: 0 1px 2px rgba(0,0,0,0.04), 0 8px 32px rgba(249,115,22,0.15); }
.verdict-card.wait::before { background: radial-gradient(circle, rgba(249,115,22,0.06), transparent 60%); }
.verdict-card.neutral { background: linear-gradient(160deg, #f8fafc, #f1f5f9, #e2e8f0); box-shadow: 0 1px 2px rgba(0,0,0,0.04), 0 8px 24px rgba(0,0,0,0.06); }
.verdict-card.neutral::before { background: radial-gradient(circle, rgba(100,116,139,0.05), transparent 60%); }

.sig-light {
  width: 76px; height: 76px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
  font-size: 2.2rem; margin: 0 auto 18px; animation: pulse 2.5s ease-in-out infinite;
}
@keyframes pulse { 0%,100% { transform: scale(1); } 50% { transform: scale(1.05); } }
.verdict-card.buy .sig-light { background: linear-gradient(135deg, #34d399, #059669); box-shadow: 0 4px 20px rgba(5,150,105,0.35); color: #fff; }
.verdict-card.wait .sig-light { background: linear-gradient(135deg, #fb923c, #ea580c); box-shadow: 0 4px 20px rgba(234,88,12,0.35); color: #fff; }
.verdict-card.neutral .sig-light { background: linear-gradient(135deg, #94a3b8, #64748b); box-shadow: 0 4px 16px rgba(100,116,139,0.25); color: #fff; }
.v-title { font-size: 2rem; font-weight: 900; margin-bottom: 8px; letter-spacing: -0.5px; }
.verdict-card.buy .v-title { color: #047857; }
.verdict-card.wait .v-title { color: #c2410c; }
.verdict-card.neutral .v-title { color: #374151; }
.v-reason { color: #6b7280; font-size: 0.95rem; margin-bottom: 16px; line-height: 1.5; font-weight: 500; }
.verdict-card.buy .v-reason { color: #065f46; }
.verdict-card.wait .v-reason { color: #9a3412; }

.conf-pill { display: inline-block; padding: 5px 16px; border-radius: 20px; font-size: 0.75rem; font-weight: 600; letter-spacing: 0.2px; }
.conf-pill.high { background: rgba(5,150,105,0.1); color: #047857; }
.conf-pill.medium { background: rgba(202,138,4,0.1); color: #a16207; }
.conf-pill.low { background: rgba(220,38,38,0.1); color: #b91c1c; }

.prod-strip { display: flex; align-items: center; gap: 12px; margin-top: 20px; padding-top: 18px; border-top: 1px solid rgba(0,0,0,0.06); justify-content: center; }
.prod-strip img { width: 44px; height: 44px; object-fit: contain; background: #fff; border-radius: 10px; box-shadow: 0 1px 4px rgba(0,0,0,0.08); }
.prod-strip .ps-text { text-align: left; }
.prod-strip .ps-name { font-size: 0.82rem; color: #374151; max-width: 340px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 500; }
.prod-strip .ps-mfr { font-size: 0.72rem; color: #9ca3af; }

.price-card { background: #ffffff; border: none; border-radius: 20px; padding: 28px; margin-bottom: 20px; box-shadow: 0 1px 2px rgba(0,0,0,0.04), 0 4px 16px rgba(0,0,0,0.06); }
.price-card .sec-title { color: #0071e3; font-size: 0.7rem; font-weight: 700; text-transform: uppercase; letter-spacing: 1.5px; margin-bottom: 20px; }

.price-gauge { position: relative; margin-bottom: 24px; }
.gauge-track { height: 10px; border-radius: 5px; background: linear-gradient(90deg, #34d399 0%, #fbbf24 50%, #f87171 100%); position: relative; }
.gauge-marker {
  position: absolute; top: -9px; width: 28px; height: 28px; border-radius: 50%;
  border: 3px solid #fff; transform: translateX(-50%); z-index: 2;
  transition: left 0.6s cubic-bezier(0.34,1.56,0.64,1);
  box-shadow: 0 2px 8px rgba(0,0,0,0.2), 0 0 0 1px rgba(0,0,0,0.05);
}
.gauge-labels { display: flex; justify-content: space-between; margin-top: 10px; font-size: 0.72rem; color: #9ca3af; font-weight: 500; }

.price-nums { display: flex; justify-content: center; gap: 36px; align-items: center; flex-wrap: wrap; }
.pn-block { text-align: center; }
.pn-label { font-size: 0.7rem; color: #9ca3af; margin-bottom: 4px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.5px; }
.pn-value { font-size: 1.4rem; font-weight: 800; letter-spacing: -0.3px; }
.pn-value.cur { color: #1d1d1f; }
.pn-value.ai { color: #0071e3; }
.pn-vs { color: #d1d5db; font-size: 1.2rem; font-weight: 300; }

.diff-badge { margin-top: 16px; padding: 11px 20px; border-radius: 14px; text-align: center; font-weight: 700; font-size: 0.95rem; border: none; }
.diff-badge.cheap { background: linear-gradient(135deg, #ecfdf5, #d1fae5); color: #047857; }
.diff-badge.expensive { background: linear-gradient(135deg, #fef2f2, #fee2e2); color: #b91c1c; }
.diff-badge.fair { background: linear-gradient(135deg, #f5f3ff, #ede9fe); color: #6d28d9; }

.trend-card { background: #ffffff; border: none; border-radius: 20px; padding: 28px; margin-bottom: 20px; box-shadow: 0 1px 2px rgba(0,0,0,0.04), 0 4px 16px rgba(0,0,0,0.06); }
.trend-card .sec-title { color: #b45309; font-size: 0.7rem; font-weight: 700; text-transform: uppercase; letter-spacing: 1.5px; margin-bottom: 16px; }
.trend-header { display: flex; align-items: center; gap: 12px; margin-bottom: 18px; flex-wrap: wrap; }
.trend-dir { padding: 6px 16px; border-radius: 20px; font-size: 0.82rem; font-weight: 600; border: none; }
.trend-dir.up { background: linear-gradient(135deg, #fef2f2, #fee2e2); color: #dc2626; }
.trend-dir.down { background: linear-gradient(135deg, #ecfdf5, #d1fae5); color: #059669; }
.trend-dir.stable { background: linear-gradient(135deg, #fefce8, #fef9c3); color: #b45309; }
.trend-nums { display: flex; gap: 16px; }
.tn-item { font-size: 0.85rem; font-weight: 700; }
.tn-label { color: #9ca3af; font-size: 0.7rem; font-weight: 500; }

.trend-insight { background: #f9fafb; border-radius: 12px; padding: 14px 18px; margin-bottom: 18px; font-size: 0.88rem; line-height: 1.6; color: #374151; font-weight: 500; }
.trend-insight :deep(b) { font-weight: 700; }
.trend-insight :deep(.ti-action) { display: inline-block; margin-top: 6px; font-weight: 700; font-size: 0.85rem; }
.trend-insight :deep(.ti-action.buy-hint) { color: #047857; }
.trend-insight :deep(.ti-action.wait-hint) { color: #c2410c; }
.trend-insight :deep(.ti-action.neutral-hint) { color: #6b7280; }

.chart-wrap { position: relative; height: 220px; margin-bottom: 12px; }
.today-compare { display: flex; gap: 10px; justify-content: center; flex-wrap: wrap; margin-top: 16px; padding-top: 16px; border-top: 1px solid #f3f4f6; }
.today-compare :deep(.today-box) { display: flex; align-items: center; gap: 8px; padding: 9px 16px; border-radius: 12px; font-weight: 600; font-size: 0.82rem; border: none; }
.today-compare :deep(.tb-dot) { width: 8px; height: 8px; border-radius: 2px; flex-shrink: 0; }
.today-compare :deep(.today-box.pred) { background: #f5f3ff; color: #6d28d9; }
.today-compare :deep(.today-box.pred .tb-dot) { background: #7c3aed; }
.today-compare :deep(.today-box.actual) { background: #ecfdf5; color: #047857; }
.today-compare :deep(.today-box.actual .tb-dot) { background: #059669; }
.today-compare :deep(.today-box.diff-b) { background: #eff6ff; color: #1d4ed8; }

.chart-legend { display: flex; gap: 16px; justify-content: center; margin-top: 10px; font-size: 0.72rem; color: #9ca3af; font-weight: 500; }
.chart-legend :deep(span) { display: flex; align-items: center; gap: 5px; }
.chart-legend :deep(.legend-dot) { width: 8px; height: 8px; border-radius: 50%; }

.how-toggle { margin-top: 20px; padding-top: 16px; border-top: 1px solid #f3f4f6; }
.how-btn {
  display: flex; align-items: center; gap: 6px; color: #9ca3af; font-size: 0.78rem; font-weight: 600;
  cursor: pointer; transition: color .2s; background: none; border: none; font-family: inherit;
}
.how-btn:hover { color: #6b7280; }
.how-btn .how-icon { transition: transform .2s; display: inline-block; font-size: 0.65rem; }
.how-btn.open .how-icon { transform: rotate(90deg); }
.how-body { display: none; margin-top: 14px; background: #f9fafb; border-radius: 14px; padding: 20px; }
.how-body.show { display: block; }
.how-body .how-step { display: flex; gap: 12px; margin-bottom: 14px; align-items: flex-start; }
.how-body .how-step:last-child { margin-bottom: 0; }
.how-num {
  width: 24px; height: 24px; border-radius: 50%; background: #e0e7ff; color: #4338ca;
  font-size: 0.72rem; font-weight: 800; display: flex; align-items: center; justify-content: center;
  flex-shrink: 0; margin-top: 1px;
}
.how-step-text { font-size: 0.84rem; color: #374151; line-height: 1.6; font-weight: 500; }
.how-step-text b { font-weight: 700; color: #1d1d1f; }
.how-stat-row { display: flex; gap: 10px; margin-top: 14px; flex-wrap: wrap; }
.how-stat { background: #fff; border-radius: 10px; padding: 10px 16px; font-size: 0.78rem; font-weight: 600; color: #374151; box-shadow: 0 1px 3px rgba(0,0,0,0.06); }
.how-stat span { color: #0071e3; font-weight: 800; }
.how-biz { margin-top: 16px; padding: 14px 18px; background: linear-gradient(135deg, #eff6ff, #e0e7ff); border-radius: 12px; font-size: 0.84rem; line-height: 1.6; color: #1e40af; font-weight: 600; }

.similar-card { background: #ffffff; border: none; border-radius: 20px; padding: 28px; margin-bottom: 20px; box-shadow: 0 1px 2px rgba(0,0,0,0.04), 0 4px 16px rgba(0,0,0,0.06); }
.similar-card .sec-title { color: #7c3aed; font-size: 0.7rem; font-weight: 700; text-transform: uppercase; letter-spacing: 1.5px; margin-bottom: 18px; }
.similar-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }
.sim-item { background: #f9fafb; border-radius: 14px; padding: 14px; text-align: center; transition: box-shadow .2s; text-decoration: none; color: inherit; display: block; }
.sim-item:hover { box-shadow: 0 4px 16px rgba(0,0,0,0.08); }
.sim-item img { width: 100%; aspect-ratio: 1; object-fit: contain; background: #fff; border-radius: 10px; margin-bottom: 10px; }
.sim-item .si-name { font-size: 0.78rem; color: #374151; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; margin-bottom: 4px; }
.sim-item .si-price { font-size: 0.85rem; color: #1d1d1f; font-weight: 800; }
.sim-item .si-sim { font-size: 0.7rem; color: #9ca3af; margin-top: 4px; font-weight: 500; }

.detail-section { margin-bottom: 20px; }
.detail-card { background: #ffffff; border: none; border-radius: 20px; padding: 24px; box-shadow: 0 1px 2px rgba(0,0,0,0.04), 0 4px 16px rgba(0,0,0,0.06); }
.collapse-btn { color: #9ca3af; font-size: 0.82rem; cursor: pointer; display: flex; align-items: center; gap: 6px; transition: color .2s; font-weight: 500; }
.collapse-btn:hover { color: #374151; }
.collapse-body { display: none; margin-top: 16px; }
.collapse-body.show { display: block; }

.info-box { background: #f9fafb; border-radius: 12px; padding: 16px; margin-bottom: 10px; border: none; }
.info-box-title { color: #9ca3af; font-size: 0.7rem; margin-bottom: 8px; text-transform: uppercase; letter-spacing: 1px; font-weight: 600; }
.info-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.info-item { display: flex; justify-content: space-between; font-size: 0.82rem; }
.info-item .key { color: #9ca3af; font-weight: 500; }
.info-item .val { color: #1d1d1f; font-weight: 600; }
.spec-tags { display: flex; flex-wrap: wrap; gap: 6px; }
.spec-tag { background: #f3f4f6; padding: 5px 12px; border-radius: 8px; font-size: 0.78rem; border: none; }
.spec-tag .key { color: #6b7280; }
.spec-tag .val { color: #1d1d1f; margin-left: 4px; font-weight: 600; }
.calc-box { font-family: 'SF Mono', Consolas, monospace; font-size: 0.8rem; line-height: 1.8; }
.calc-box :deep(.calc-line) { display: flex; gap: 8px; }
.calc-box :deep(.calc-line .model) { color: #9ca3af; width: 46px; }
.calc-box :deep(.calc-line .formula) { color: #6b7280; }
.calc-box :deep(.calc-line .result) { color: #059669; font-weight: 600; }
.calc-box :deep(.calc-total) { margin-top: 6px; padding-top: 6px; border-top: 1px solid #f3f4f6; font-weight: bold; }

.market-card { background: #ffffff; border: none; border-radius: 20px; padding: 28px; margin-bottom: 20px; box-shadow: 0 1px 2px rgba(0,0,0,0.04), 0 4px 16px rgba(0,0,0,0.06); }
.market-card h2 { font-size: 0.7rem; color: #9ca3af; text-transform: uppercase; letter-spacing: 1.5px; font-weight: 700; margin-bottom: 18px; }
.mkt-grid { display: grid; grid-template-columns: repeat(4,1fr); gap: 10px; margin-bottom: 18px; }
.mkt-stat { text-align: center; padding: 14px 6px; background: #f9fafb; border-radius: 14px; border: none; }
.mkt-stat .big { font-size: 1.4rem; font-weight: 800; }
.mkt-stat .sub { color: #9ca3af; font-size: 0.7rem; margin-top: 3px; font-weight: 500; }
.t-table { width: 100%; border-collapse: collapse; font-size: 0.82rem; }
.t-table th { text-align: left; padding: 10px 12px; color: #9ca3af; border-bottom: 1px solid #f3f4f6; font-weight: 600; font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.5px; }
.t-table td { padding: 10px 12px; border-bottom: 1px solid #f9fafb; color: #374151; font-weight: 500; }
.t-table .bar-cell { width: 160px; }
.t-bar { display: flex; height: 8px; border-radius: 4px; overflow: hidden; }
.t-bar .up-b { background: #f87171; }
.t-bar .st-b { background: #fbbf24; }
.t-bar .dn-b { background: #34d399; }

.footer { text-align: center; padding: 20px 0; }
.footer a { color: #9ca3af; font-size: 0.78rem; text-decoration: none; cursor: pointer; font-weight: 500; }
.footer a:hover { color: #6b7280; }

.modal-bg { display:none; position:fixed; inset:0; background:rgba(0,0,0,0.4); backdrop-filter:blur(8px); -webkit-backdrop-filter:blur(8px); z-index:1000; align-items:center; justify-content:center; }
.modal-bg.show { display: flex; }
.modal { background:#ffffff; border-radius:24px; padding:32px; max-width:680px; width:92%; max-height:80vh; overflow-y:auto; border:none; box-shadow: 0 24px 80px rgba(0,0,0,0.15); }
.modal-head { display:flex; justify-content:space-between; align-items:center; margin-bottom:24px; }
.modal-head h2 { font-size:1.2rem; color:#1d1d1f; font-weight:800; }
.modal-x { background:none; border:none; color:#9ca3af; font-size:1.4rem; cursor:pointer; }
.modal-x:hover { color:#374151; }
.msec { margin-bottom:24px; }
.msec h3 { color:#0071e3; font-size:0.92rem; margin-bottom:8px; font-weight: 700; }
.msec p { color:#6b7280; font-size:0.85rem; line-height:1.7; }
.mcards { display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-top:12px; }
.mcard { background:#f9fafb; border-radius:14px; padding:14px; border:none; }
.mcard h4 { color:#1d1d1f; font-size:0.88rem; margin-bottom:4px; font-weight:700; }
.mcard p { color:#6b7280; font-size:0.78rem; }
.tlist { display:flex; flex-wrap:wrap; gap:6px; margin-top:8px; }
.titem { background:#f3f4f6; color:#374151; padding:5px 12px; border-radius:8px; font-size:0.75rem; font-weight:600; }

@media (max-width: 600px) {
  header h1 { font-size: 1.5rem; }
  .input-bar { flex-direction: column; }
  .price-nums { gap: 16px; }
  .pn-value { font-size: 1.1rem; }
  .v-title { font-size: 1.6rem; }
  .sig-light { width: 64px; height: 64px; font-size: 2rem; }
  .mkt-grid { grid-template-columns: repeat(2,1fr); }
  .info-grid { grid-template-columns: 1fr; }
  .mcards { grid-template-columns: 1fr; }
  .trend-header { flex-direction: column; align-items: flex-start; }
  .similar-grid { grid-template-columns: repeat(2, 1fr); }
}
</style>
