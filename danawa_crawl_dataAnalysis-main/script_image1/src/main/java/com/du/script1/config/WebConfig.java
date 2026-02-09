package com.du.script1.config;

import org.springframework.context.annotation.Configuration;
import org.springframework.web.servlet.config.annotation.CorsRegistry;
import org.springframework.web.servlet.config.annotation.ResourceHandlerRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

@Configuration
public class WebConfig implements WebMvcConfigurer {

    // 1. CORS 설정: Vue(8081)에서 오는 모든 요청을 허용합니다.
    @Override
    public void addCorsMappings(CorsRegistry registry) {
        registry.addMapping("/**")
                .allowedOrigins("http://localhost:8082", "http://localhost:8081")
                .allowedMethods("GET", "POST", "PUT", "DELETE", "OPTIONS")
                .allowedHeaders("*")
                .allowCredentials(true);
    }

    @Override
    public void addResourceHandlers(ResourceHandlerRegistry registry) {
        // 1. 기존 DB 이미지 매핑 (기존 방식 유지)
        registry.addResourceHandler("/danawa_db_image/**")
                .addResourceLocations("classpath:/static/danawa_db_image/");

        // 2. 신규 DB 이미지 매핑 (추가)
        registry.addResourceHandler("/danawa_new_db_image/**")
                .addResourceLocations("classpath:/static/danawa_new_db_image/");

        // 3. Vue 빌드 파일 및 기타 매핑
        registry.addResourceHandler("/**")
                .addResourceLocations("classpath:/static/");
    }

//    // 2. 외부 이미지 경로 매핑: 서버 외부 폴더의 이미지를 URL로 노출합니다.
//    @Override
//    public void addResourceHandlers(ResourceHandlerRegistry registry) {
//        registry.addResourceHandler("/danawa_db_image/**")
//                // 1. 경로 맨 앞에 file:/// 확인
//                // 2. 모든 역슬래시(\)를 슬래시(/)로 변경
//                // 3. 마지막 경로 끝에 반드시 / 추가
//                .addResourceLocations("file:///C:/Users/DU/Desktop/clone/script_image_vue_v1/script_image1/src/main/resources/static/danawa_db_image/")
//                .setCachePeriod(0); // 즉시 반영을 위해 캐시 끔
//    }


}