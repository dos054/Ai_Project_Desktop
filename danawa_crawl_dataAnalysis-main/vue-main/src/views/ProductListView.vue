<template>
  <div>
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
  </div>
</template>

<script setup>
import { ref } from 'vue';
import axios from 'axios';
import ProductList from '../components/ProductList.vue';
import ProductDetail from '../components/ProductDetail.vue';

const view = ref('list');
const detailData = ref(null);
const currentCategory = ref('데스크탑');

const loadDetail = async (code, isNew) => {
  const apiPath = isNew ? '/api/new/product' : '/api/product';
  const res = await axios.get(`${apiPath}/${code}`);
  detailData.value = res.data;
  view.value = 'detail';
};
</script>
