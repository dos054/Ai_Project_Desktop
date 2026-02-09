package com.du.script1.domain.recommend;

import lombok.Getter;

@Getter
public enum UsageType {

    OFFICE(0.7, 0.3, true),
    DEV(0.6, 0.4, true),
    GAME(0.4, 0.6, false),
    DESIGN(0.2, 0.8, false),
    AI(0.2, 0.8, false);

    private final double cpuWeight;
    private final double gpuWeight;
    private final boolean allowIGpu;

    UsageType(double cpuWeight, double gpuWeight, boolean allowIGpu) {
        this.cpuWeight = cpuWeight;
        this.gpuWeight = gpuWeight;
        this.allowIGpu = allowIGpu;
    }

    public static UsageType from(String input) {
        return switch (input.toUpperCase()) {
            case "OFFICE", "사무", "업무" -> OFFICE;
            case "DEV", "개발", "프로그래밍" -> DEV;
            case "GAME", "게이밍", "게임" -> GAME;
            case "DESIGN", "영상", "편집", "디자인" -> DESIGN;
            case "AI", "딥러닝", "머신러닝" -> AI;
            default -> throw new IllegalArgumentException("지원하지 않는 사용 목적: " + input);
        };
    }
}
