<template>
  <div class="dataset-page">
    <div class="top-bar">
      <router-link class="back" to="/prediction">&larr; 돌아가기</router-link>
      <h1>학습 데이터셋</h1>
      <span class="count">{{ totalCountText }}</span>
    </div>

    <div class="tabs">
      <div :class="['tab', { active: currentHistory === 'all' }]" @click="switchTab('all')">
        전체 <span class="badge">{{ counts.all }}</span>
      </div>
      <div :class="['tab', { active: currentHistory === 'tracked' }]" @click="switchTab('tracked')">
        시세 추적 (10일) <span class="badge">{{ counts.tracked }}</span>
      </div>
      <div :class="['tab', { active: currentHistory === 'single' }]" @click="switchTab('single')">
        가격만 (1일) <span class="badge">{{ counts.single }}</span>
      </div>
    </div>

    <div class="controls">
      <input type="text" v-model="searchQuery" placeholder="상품명 검색..." @input="onSearchInput">
      <select v-model="sortValue" @change="onSortChange">
        <option value="price_desc">가격 높은순</option>
        <option value="price_asc">가격 낮은순</option>
        <option value="name">이름순</option>
        <option value="cpu">CPU 점수순</option>
        <option value="gpu">GPU 점수순</option>
      </select>
    </div>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>상품명</th>
            <th>제조사</th>
            <th>CPU</th>
            <th>GPU</th>
            <th>RAM</th>
            <th>SSD</th>
            <th style="text-align:right">CPU점수</th>
            <th style="text-align:right">GPU점수</th>
            <th style="text-align:center">히스토리</th>
            <th style="text-align:right">가격</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(r, idx) in rows" :key="idx">
            <td class="col-name" :title="r.name || ''">{{ shortenName(r.name) }}</td>
            <td class="col-mfr">{{ r.manufacturer || '' }}</td>
            <td class="col-spec">{{ r.cpu || '-' }}</td>
            <td class="col-spec">{{ r.gpu || '-' }}</td>
            <td class="col-spec">{{ r.ram || '-' }}</td>
            <td class="col-spec">{{ r.ssd || '-' }}</td>
            <td class="col-score">{{ r.cpu_score ? r.cpu_score.toLocaleString() : '-' }}</td>
            <td class="col-score">{{ r.gpu_score ? r.gpu_score.toLocaleString() : '-' }}</td>
            <td class="col-days">
              <span :class="['days-badge', (r.history_days || 1) > 1 ? 'multi' : 'single']">
                {{ (r.history_days || 1) > 1 ? (r.history_days + '일') : '1일' }}
              </span>
            </td>
            <td class="col-price">{{ r.price.toLocaleString() }}원</td>
          </tr>
        </tbody>
      </table>
      <div v-if="rows.length === 0" class="empty">검색 결과가 없습니다.</div>
    </div>

    <div class="pager">
      <button :disabled="currentPage <= 1" @click="go(-1)">&laquo; 이전</button>
      <span class="page-info">{{ currentPage }} / {{ totalPages }}</span>
      <button :disabled="currentPage >= totalPages" @click="go(1)">다음 &raquo;</button>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue';
import axios from 'axios';

const currentPage = ref(1);
const totalPages = ref(1);
const totalCount = ref(0);
const currentHistory = ref('all');
const searchQuery = ref('');
const sortValue = ref('price_desc');
const rows = ref([]);
const counts = ref({ all: '-', tracked: '-', single: '-' });

let debounceTimer = null;

const totalCountText = ref('-');

function shortenName(name) {
  if (!name) return '';
  return name.length > 45 ? name.substring(0, 45) + '...' : name;
}

function switchTab(history) {
  currentHistory.value = history;
  currentPage.value = 1;
  load();
}

async function loadCounts() {
  try {
    const [rAll, rTracked, rSingle] = await Promise.all([
      axios.get('/flask-api/dataset?per_page=1&history=all'),
      axios.get('/flask-api/dataset?per_page=1&history=tracked'),
      axios.get('/flask-api/dataset?per_page=1&history=single'),
    ]);
    counts.value = {
      all: rAll.data.total?.toLocaleString() || '-',
      tracked: rTracked.data.total?.toLocaleString() || '-',
      single: rSingle.data.total?.toLocaleString() || '-',
    };
  } catch (e) {
    console.error('카운트 로드 실패:', e);
  }
}

async function load() {
  try {
    const res = await axios.get('/flask-api/dataset', {
      params: {
        page: currentPage.value,
        per_page: 30,
        search: searchQuery.value,
        sort: sortValue.value,
        history: currentHistory.value
      }
    });
    const data = res.data;
    if (!data.success) return;

    totalCount.value = data.total;
    totalCountText.value = `총 ${data.total.toLocaleString()}개`;
    totalPages.value = data.total_pages;
    currentPage.value = data.page;
    rows.value = data.rows;
  } catch (e) {
    console.error('데이터 로드 실패:', e);
  }
}

function go(delta) {
  currentPage.value += delta;
  load();
  window.scrollTo(0, 0);
}

function onSearchInput() {
  clearTimeout(debounceTimer);
  debounceTimer = setTimeout(() => {
    currentPage.value = 1;
    load();
  }, 300);
}

function onSortChange() {
  currentPage.value = 1;
  load();
}

onMounted(() => {
  load();
  loadCounts();
});
</script>

<style scoped>
.dataset-page {
  font-family: -apple-system, 'Pretendard', sans-serif;
  background: #f5f5f7;
  color: #1d1d1f;
  min-height: 100vh;
}

.top-bar {
  background: #fff; padding: 16px 24px; display: flex; align-items: center; gap: 16px;
  border-bottom: 1px solid #e5e7eb; position: sticky; top: 46px; z-index: 100;
}
.top-bar .back { text-decoration: none; color: #6d28d9; font-weight: 600; font-size: 0.9rem; }
.top-bar h1 { font-size: 1.1rem; font-weight: 700; }
.top-bar .count { margin-left: auto; color: #6b7280; font-size: 0.85rem; }

.tabs {
  display: flex; gap: 0; background: #fff; padding: 0 24px;
  border-bottom: 2px solid #f3f4f6;
}
.tab {
  padding: 14px 20px; font-size: 0.88rem; font-weight: 600; color: #9ca3af;
  cursor: pointer; border-bottom: 3px solid transparent; margin-bottom: -2px;
  transition: all 0.15s;
}
.tab:hover { color: #6d28d9; }
.tab.active { color: #6d28d9; border-bottom-color: #6d28d9; }
.tab .badge {
  display: inline-block; background: #f3f4f6; color: #6b7280;
  font-size: 0.72rem; padding: 2px 8px; border-radius: 10px; margin-left: 6px; font-weight: 700;
}
.tab.active .badge { background: #ede9fe; color: #6d28d9; }

.controls {
  background: #fff; padding: 14px 24px; display: flex; gap: 12px; align-items: center;
  border-bottom: 1px solid #f3f4f6; flex-wrap: wrap;
}
.controls input[type="text"] {
  flex: 1; min-width: 200px; padding: 10px 14px; border: 1px solid #e5e7eb;
  border-radius: 10px; font-size: 0.9rem; outline: none;
}
.controls input[type="text"]:focus { border-color: #7c3aed; box-shadow: 0 0 0 3px rgba(124,58,237,0.1); }
.controls select {
  padding: 10px 14px; border: 1px solid #e5e7eb; border-radius: 10px;
  font-size: 0.85rem; background: #fff; cursor: pointer;
}

.table-wrap { padding: 0 16px 80px; overflow-x: auto; }
table { width: 100%; border-collapse: collapse; background: #fff; border-radius: 16px; overflow: hidden; margin-top: 16px; box-shadow: 0 1px 3px rgba(0,0,0,0.06); }
thead { background: #f9fafb; }
th { padding: 12px 14px; text-align: left; font-size: 0.75rem; font-weight: 700; color: #6b7280; text-transform: uppercase; letter-spacing: 0.5px; white-space: nowrap; }
td { padding: 14px 14px; font-size: 0.85rem; border-top: 1px solid #f3f4f6; }
tr:hover { background: #faf5ff; }
.col-name { max-width: 300px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 500; }
.col-price { text-align: right; font-weight: 700; font-variant-numeric: tabular-nums; color: #1d1d1f; }
.col-score { text-align: right; font-variant-numeric: tabular-nums; color: #6b7280; }
.col-spec { color: #6b7280; font-size: 0.8rem; }
.col-mfr { font-size: 0.8rem; color: #6b7280; }
.col-days { text-align: center; }
.days-badge {
  display: inline-block; padding: 2px 10px; border-radius: 10px;
  font-size: 0.75rem; font-weight: 700;
}
.days-badge.multi { background: #ecfdf5; color: #047857; }
.days-badge.single { background: #f3f4f6; color: #9ca3af; }

.pager {
  display: flex; justify-content: center; align-items: center; gap: 8px;
  padding: 20px; position: sticky; bottom: 0; background: #f5f5f7;
}
.pager button {
  padding: 8px 16px; border: 1px solid #e5e7eb; border-radius: 8px;
  background: #fff; cursor: pointer; font-size: 0.85rem; font-weight: 500;
}
.pager button:hover { border-color: #7c3aed; color: #7c3aed; }
.pager button:disabled { opacity: 0.4; cursor: default; }
.pager .page-info { font-size: 0.85rem; color: #6b7280; min-width: 100px; text-align: center; }

.empty { text-align: center; padding: 60px 20px; color: #9ca3af; font-size: 0.95rem; }
</style>
