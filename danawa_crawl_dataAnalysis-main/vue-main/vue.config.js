// vue.config.js
module.exports = {
    publicPath: '/',  // Flask에서 루트로 서빙
    devServer: {
        port: 8082, // Vue 개발 서버 포트
        proxy: {
            '/flask-api': {
                target: 'http://localhost:5000',
                changeOrigin: true,
                pathRewrite: { '^/flask-api': '/api' }
            },
            '/api': {
                target: 'http://localhost:8083', // Spring Boot 서버
                changeOrigin: true
            }
        }
    }
}
