package com.du.script1.controller;


import com.du.script1.dto.desktopDb.DesktopScoreDto;
import com.du.script1.service.RecommendationFacadeService;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping("/recommend")
@RequiredArgsConstructor
@CrossOrigin(origins = {"http://localhost:8081", "http://localhost:8082"})
public class RecommendationController {

    private final RecommendationFacadeService facadeService;

    @GetMapping
    public List<DesktopScoreDto> recommend(@RequestParam String usage) {
        return facadeService.recommend(usage);
    }
}
