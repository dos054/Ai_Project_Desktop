<template>
  <div class="app">
    <nav class="integrated-nav">
      <a href="http://localhost:5000/">AI 가격 예측</a>
      <a href="http://localhost:5000/dataset">학습 데이터셋</a>
      <a href="http://localhost:8083">상품 비교</a>
      <router-link to="/recommend" class="active">용도별 추천</router-link>
    </nav>
    <router-view />
  </div>
</template>

<script setup>
</script>

<style scoped>
.integrated-nav {
  position: sticky;
  top: 0;
  z-index: 999;
  background: #1d1d1f;
  padding: 0 16px;
  display: flex;
  align-items: center;
  gap: 0;
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
}
.integrated-nav a {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 14px 18px;
  color: #a1a1a6;
  text-decoration: none;
  font-size: 0.82rem;
  font-weight: 600;
  white-space: nowrap;
  border-bottom: 2px solid transparent;
  transition: color 0.2s, border-color 0.2s;
}
.integrated-nav a:hover {
  color: #f5f5f7;
}
.integrated-nav a.active,
.integrated-nav a.router-link-active {
  color: #f5f5f7;
  border-bottom-color: #0071e3;
}
</style>
