package com.du.script1.dto.desktopDb;

import lombok.AllArgsConstructor;
import lombok.Getter;

@Getter
@AllArgsConstructor
public class DesktopScoreRawDto {

    private Long desktopId;
    private String name;
    private String cpuId;
    private String gpuId;

    private Integer cpuScore;
    private Integer gpuScore;

    private Double totalScore;
}
