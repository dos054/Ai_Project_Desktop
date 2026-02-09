package com.du.script1.config;

import com.du.script1.domain.desktopDb.CpuBenchmark;
import com.du.script1.domain.desktopDb.Desktop;
import com.du.script1.domain.desktopDb.GpuBenchmark;
import com.du.script1.repository.desktopDb.CpuBenchmarkRepository;
import com.du.script1.repository.desktopDb.DesktopRepository;
import com.du.script1.repository.desktopDb.GpuBenchmarkRepository;
import com.opencsv.CSVReader;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.CommandLineRunner;
import org.springframework.core.io.ClassPathResource;
import org.springframework.stereotype.Component;

import java.io.InputStreamReader;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;

@Slf4j
@Component
@RequiredArgsConstructor
public class DataLoader implements CommandLineRunner {

    private final CpuBenchmarkRepository cpuBenchmarkRepository;
    private final GpuBenchmarkRepository gpuBenchmarkRepository;
    private final DesktopRepository desktopRepository;

    private static final Charset EUC_KR = Charset.forName("EUC-KR");

    @Override
    public void run(String... args) {
        loadCpuBenchmarks();
        loadGpuBenchmarks();
        loadDesktops();
    }

    private void loadCpuBenchmarks() {
        if (cpuBenchmarkRepository.count() > 0) {
            log.info("cpu_benchmark 데이터 이미 존재 ({}건), 스킵", cpuBenchmarkRepository.count());
            return;
        }
        try (CSVReader reader = new CSVReader(new InputStreamReader(
                new ClassPathResource("data/passmark_cpu_id.csv").getInputStream(), StandardCharsets.UTF_8))) {
            String[] header = reader.readNext(); // skip header
            String[] line;
            int count = 0;
            while ((line = reader.readNext()) != null) {
                if (line.length < 2 || line[0].isBlank()) continue;
                String cpuId = line[0].trim();
                int score;
                try {
                    score = Integer.parseInt(line[1].trim());
                } catch (NumberFormatException e) {
                    continue;
                }
                if (!cpuBenchmarkRepository.existsById(cpuId)) {
                    cpuBenchmarkRepository.save(new CpuBenchmark(cpuId, score));
                    count++;
                }
            }
            log.info("cpu_benchmark {}건 로드 완료", count);
        } catch (Exception e) {
            log.error("cpu_benchmark 로드 실패", e);
        }
    }

    private void loadGpuBenchmarks() {
        if (gpuBenchmarkRepository.count() > 0) {
            log.info("gpu_benchmark 데이터 이미 존재 ({}건), 스킵", gpuBenchmarkRepository.count());
            return;
        }
        try (CSVReader reader = new CSVReader(new InputStreamReader(
                new ClassPathResource("data/passmark_gpu_id.csv").getInputStream(), StandardCharsets.UTF_8))) {
            String[] header = reader.readNext();
            String[] line;
            int count = 0;
            while ((line = reader.readNext()) != null) {
                if (line.length < 2 || line[0].isBlank()) continue;
                String gpuId = line[0].trim();
                int score;
                try {
                    score = Integer.parseInt(line[1].trim());
                } catch (NumberFormatException e) {
                    continue;
                }
                if (!gpuBenchmarkRepository.existsById(gpuId)) {
                    gpuBenchmarkRepository.save(new GpuBenchmark(gpuId, score));
                    count++;
                }
            }
            log.info("gpu_benchmark {}건 로드 완료", count);
        } catch (Exception e) {
            log.error("gpu_benchmark 로드 실패", e);
        }
    }

    private void loadDesktops() {
        if (desktopRepository.count() > 0) {
            desktopRepository.deleteAll();
            log.info("desktop 기존 데이터 삭제 후 재로드");
        }
        try (CSVReader reader = new CSVReader(new InputStreamReader(
                new ClassPathResource("data/products_total_id.csv").getInputStream(), EUC_KR))) {
            String[] header = reader.readNext();
            String[] line;
            int count = 0;
            while ((line = reader.readNext()) != null) {
                if (line.length < 9 || line[1].isBlank()) continue;
                try {
                    Desktop desktop = new Desktop(
                            null,
                            line[1].trim(),                    // product_code
                            line[2].trim(),                    // name
                            line[3].trim(),                    // specifications (JSON string)
                            Long.parseLong(line[4].trim()),    // category_id
                            line[5].trim(),                    // manufacturer
                            null,                              // updated_at
                            line[7].trim(),                    // cpu_id
                            line.length > 8 && !line[8].isBlank() ? line[8].trim() : null  // gpu_id
                    );
                    desktopRepository.save(desktop);
                    count++;
                } catch (Exception e) {
                    // skip malformed rows
                }
            }
            log.info("desktop {}건 로드 완료", count);
        } catch (Exception e) {
            log.error("desktop 로드 실패", e);
        }
    }
}
