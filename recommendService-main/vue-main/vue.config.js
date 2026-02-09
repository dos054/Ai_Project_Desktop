// vue.config.js
module.exports = {
    devServer: {
        port: 8082, // Vue 개발 서버 포트 (8081은 Weaviate 사용)
        proxy: {
            '/api': {
                target: 'http://localhost:8083', // Spring Boot 서버 주소
                changeOrigin: true
            }
        }
    }
}