package com.du.script1.service;

import com.du.script1.domain.desktopDb.CpuBenchmark;
import com.du.script1.domain.desktopDb.Desktop;
import com.du.script1.domain.desktopDb.GpuBenchmark;
import com.du.script1.domain.recommend.UsageType;
import com.du.script1.dto.desktopDb.DesktopScoreRawDto;
import com.du.script1.repository.desktopDb.CpuBenchmarkRepository;
import com.du.script1.repository.desktopDb.DesktopRepository;
import com.du.script1.repository.desktopDb.GpuBenchmarkRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

@Service
@RequiredArgsConstructor
public class RecommendationService {

    private final DesktopRepository desktopRepository;
    private final CpuBenchmarkRepository cpuBenchmarkRepository;
    private final GpuBenchmarkRepository gpuBenchmarkRepository;

    public List<DesktopScoreRawDto> calculateScores(UsageType usage) {

        double cpuWeight = usage.getCpuWeight();
        double gpuWeight = usage.getGpuWeight();
        boolean allowIGpu = usage.isAllowIGpu();

        Map<String, Integer> cpuScoreMap =
                cpuBenchmarkRepository.findAll().stream()
                        .collect(Collectors.toMap(
                                CpuBenchmark::getCpuId,
                                CpuBenchmark::getScore
                        ));

        Map<String, Integer> gpuScoreMap =
                gpuBenchmarkRepository.findAll().stream()
                        .collect(Collectors.toMap(
                                GpuBenchmark::getGpuId,
                                GpuBenchmark::getScore
                        ));

        List<Desktop> desktops = desktopRepository.findByCpuIdIsNotNull();
        List<DesktopScoreRawDto> result = new ArrayList<>();

        for (Desktop d : desktops) {

            Integer cpuScore = cpuScoreMap.get(d.getCpuId());
            if (cpuScore == null) continue;

            Integer gpuScore = 0;

            if (d.getGpuId() != null) {
                if (!allowIGpu && d.getGpuId().startsWith("IGPU_")) continue;
                gpuScore = gpuScoreMap.getOrDefault(d.getGpuId(), 0);
            }

            double total = cpuScore * cpuWeight + gpuScore * gpuWeight;

            result.add(new DesktopScoreRawDto(
                    d.getId(),
                    d.getName(),
                    d.getCpuId(),
                    d.getGpuId(),
                    cpuScore,
                    gpuScore,
                    total
            ));
        }

        return result.stream()
                .sorted(Comparator.comparing(DesktopScoreRawDto::getTotalScore).reversed())
                .limit(10)
                .toList();
    }
}
