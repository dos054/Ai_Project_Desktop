package com.du.script1.service.ai;

import org.springframework.stereotype.Component;
import org.springframework.web.client.RestTemplate;

import java.util.Map;

@Component
public class OllamaClient {

    private final RestTemplate restTemplate = new RestTemplate();

    private static final String OLLAMA_URL = "http://localhost:11434/api/chat";
    private static final String MODEL = "qwen2.5:7b";

    public String call(String systemPrompt, String userPrompt) {

        Map<String, Object> body = Map.of(
                "model", MODEL,
                "messages", new Object[]{
                        Map.of("role", "system", "content", systemPrompt),
                        Map.of("role", "user", "content", userPrompt)
                },
                "stream", false
        );

        Map response = restTemplate.postForObject(OLLAMA_URL, body, Map.class);

        Map message = (Map) ((Map) ((java.util.List<?>) response.get("choices")).get(0)).get("message");
        return message.get("content").toString();
    }
}
