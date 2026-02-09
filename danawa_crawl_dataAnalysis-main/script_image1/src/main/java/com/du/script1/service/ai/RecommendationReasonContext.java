package com.du.script1.service.ai;

public record RecommendationReasonContext(
        String usage,
        String productName,
        String cpuId,
        Integer cpuScore,
        String gpuId,
        Integer gpuScore,
        double totalScore,
        double cpuWeight,
        double gpuWeight
) {}
