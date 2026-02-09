import { createRouter, createWebHistory } from 'vue-router'
import ProductListView from '../views/ProductListView.vue'
import PricePrediction from '../views/PricePrediction.vue'
import DatasetView from '../views/DatasetView.vue'
import RecommendView from '../components/RecommendView.vue'

const routes = [
  {
    path: '/',
    name: 'ProductList',
    component: ProductListView
  },
  {
    path: '/prediction',
    name: 'PricePrediction',
    component: PricePrediction
  },
  {
    path: '/dataset',
    name: 'DatasetView',
    component: DatasetView
  },
  {
    path: '/recommend',
    name: 'Recommend',
    component: RecommendView
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

export default router
