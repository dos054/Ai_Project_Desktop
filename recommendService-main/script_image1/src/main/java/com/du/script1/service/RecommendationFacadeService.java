package com.du.script1.service;

import com.du.script1.domain.recommend.UsageType;
import com.du.script1.dto.desktopDb.DesktopScoreDto;
import com.du.script1.dto.desktopDb.DesktopScoreRawDto;
import com.du.script1.service.ai.AiReasonService;
import com.du.script1.service.ai.RecommendationReasonContext;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.List;

@Service
@RequiredArgsConstructor
public class RecommendationFacadeService {

    private final RecommendationService recommendationService;
    private final AiReasonService aiReasonService;

    public List<DesktopScoreDto> recommend(String usageInput) {

        UsageType usage = UsageType.from(usageInput);

        List<DesktopScoreRawDto> rawResults =
                recommendationService.calculateScores(usage);

        return rawResults.stream()
                .map(raw -> {
                    RecommendationReasonContext context =
                            new RecommendationReasonContext(
                                    usage.name(),
                                    raw.getName(),
                                    raw.getCpuId(),
                                    raw.getCpuScore(),
                                    raw.getGpuId(),
                                    raw.getGpuScore(),
                                    raw.getTotalScore(),
                                    usage.getCpuWeight(),
                                    usage.getGpuWeight()
                            );

                    String reason = aiReasonService.generateReason(context);

                    return new DesktopScoreDto(
                            raw.getDesktopId(),
                            raw.getName(),
                            raw.getCpuId(),
                            raw.getGpuId(),
                            raw.getCpuScore(),
                            raw.getGpuScore(),
                            raw.getTotalScore(),
                            reason
                    );
                })
                .toList();
    }
}
