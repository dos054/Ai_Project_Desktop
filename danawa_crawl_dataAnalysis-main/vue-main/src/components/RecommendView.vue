<template>
  <div class="container">
    <h1>PC 성능 기반 추천</h1>

    <!-- 사용 목적 선택 -->
    <div class="usage-box">
      <label>사용 목적</label>
      <select v-model="usage">
        <option value="OFFICE">사무</option>
        <option value="DEV">개발</option>
        <option value="GAME">게이밍</option>
        <option value="DESIGN">디자인</option>
        <option value="AI">AI</option>
      </select>

      <button @click="fetchRecommendations">추천 받기</button>
    </div>

    <!-- 결과 -->
    <div v-if="loading">⏳ 추천 계산 중...</div>

    <div v-if="results.length">
      <h2>🔎 추천 결과</h2>

      <div
          v-for="item in results"
          :key="item.desktopId"
          class="card"
      >
        <h3>{{ item.name }}</h3>

        <p class="spec">
          CPU: {{ item.cpuId }} ({{ item.cpuScore }})<br />
          GPU: {{ item.gpuId ?? '없음' }} ({{ item.gpuScore ?? 0 }})
        </p>

        <p class="score">
          ⭐ 종합 점수: {{ item.totalScore.toFixed(1) }}
        </p>

        <p class="reason">
          🤖 {{ item.reason }}
        </p>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import axios from 'axios'

const usage = ref('OFFICE')
const results = ref([])
const loading = ref(false)

const fetchRecommendations = async () => {
  loading.value = true
  results.value = []

  try {
    const res = await axios.get('http://localhost:8083/recommend', {
      params: { usage: usage.value }
    })
    results.value = res.data
  } catch (e) {
    alert('추천 실패')
    console.error(e)
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.container {
  max-width: 900px;
  margin: 40px auto;
  font-family: sans-serif;
}

.usage-box {
  display: flex;
  gap: 12px;
  align-items: center;
  margin-bottom: 24px;
}

select, button {
  padding: 8px 12px;
  font-size: 14px;
}

button {
  cursor: pointer;
}

.card {
  border: 1px solid #ddd;
  padding: 16px;
  margin-bottom: 16px;
  border-radius: 8px;
}

.spec {
  color: #555;
}

.score {
  font-weight: bold;
  margin-top: 8px;
}

.reason {
  margin-top: 8px;
  background: #f7f7f7;
  padding: 10px;
  border-radius: 6px;
}
</style>
