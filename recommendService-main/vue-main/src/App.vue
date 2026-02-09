<template>
  <div class="app">
    <nav class="integrated-nav">
      <a href="http://localhost:5000">AI 가격 예측</a>
      <a href="http://localhost:5000/dataset">학습 데이터셋</a>
      <a href="http://localhost:8083">상품 비교</a>
      <a href="#" class="active" @click.prevent="view = 'recommend'">용도별 추천</a>
    </nav>

    <ProductList
        v-if="view === 'list'"
        :initialCategory="currentCategory"
        @view-detail="loadDetail"
        @update-category="currentCategory = $event"
    />

    <ProductDetail
        v-else-if="view === 'detail' && detailData"
        :data="detailData"
        @go-back="view = 'list'"
    />

    <RecommendView v-else-if="view === 'recommend'" />
  </div>
</template>

<script setup>
import { ref } from 'vue';
import axios from 'axios';
import ProductList from './components/ProductList.vue';
import ProductDetail from './components/ProductDetail.vue';
import RecommendView from './components/RecommendView.vue';

const view = ref('recommend');
const detailData = ref(null);
const currentCategory = ref('데스크탑');

const loadDetail = async (code, isNew) => {
  const apiPath = isNew ? '/api/new/product' : '/api/product';
  const res = await axios.get(`http://localhost:8083${apiPath}/${code}`);
  detailData.value = res.data;
  view.value = 'detail';
};
</script>

<style>
* { margin: 0; padding: 0; box-sizing: border-box; }

.integrated-nav {
    position: sticky; top: 0; z-index: 999;
    background: #1d1d1f;
    padding: 0 16px;
    display: flex; align-items: center;
    gap: 0;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
}
.integrated-nav a {
    display: flex; align-items: center; gap: 6px;
    padding: 14px 18px;
    color: #a1a1a6;
    text-decoration: none;
    font-size: 0.82rem;
    font-weight: 600;
    white-space: nowrap;
    border-bottom: 2px solid transparent;
    transition: color .2s, border-color .2s;
}
.integrated-nav a:hover { color: #f5f5f7; }
.integrated-nav a.active {
    color: #f5f5f7;
    border-bottom-color: #0071e3;
}
</style>
