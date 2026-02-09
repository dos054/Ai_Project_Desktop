package com.du.script1.service.ai;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.web.reactive.function.client.WebClient;

import java.time.Duration;
import java.util.Map;

@Service
public class AiReasonService {

    private final WebClient webClient;

    public AiReasonService(
            @Value("${ollama.base-url}") String baseUrl
    ) {
        this.webClient = WebClient.builder()
                .baseUrl(baseUrl)
                .build();
    }

    @Value("${ollama.model}")
    private String model;

    public String generateReason(RecommendationReasonContext ctx) {

        String prompt = """
                너는 PC 추천 시스템이다.
                아래 수치만 근거로 2문장으로 추천 이유를 한국어로 작성해라.
                과장 금지, 추측 금지, 수치 기반으로만 말해라.

                사용 목적: %s
                제품명: %s
                CPU 점수: %d
                GPU 점수: %d
                CPU 비중: %.0f%%
                GPU 비중: %.0f%%
                """.formatted(
                ctx.usage(),
                ctx.productName(),
                ctx.cpuScore(),
                ctx.gpuScore(),
                ctx.cpuWeight() * 100,
                ctx.gpuWeight() * 100
        );

        Map<String, Object> body = Map.of(
                "model", model,
                "prompt", prompt,
                "stream", false
        );

        try {
            return webClient.post()
                    .uri("/api/generate")
                    .bodyValue(body)
                    .retrieve()
                    .bodyToMono(Map.class)
                    .timeout(Duration.ofSeconds(30))
                    .map(res -> (String) res.getOrDefault("response", ""))
                    .block();
        } catch (Exception e) {
            return "CPU %d점, GPU %d점 기반 추천 (CPU 비중 %.0f%%, GPU 비중 %.0f%%)".formatted(
                    ctx.cpuScore(), ctx.gpuScore(),
                    ctx.cpuWeight() * 100, ctx.gpuWeight() * 100
            );
        }
    }
}
