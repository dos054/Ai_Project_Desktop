package com.du.script1.domain.desktopDb;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import lombok.AllArgsConstructor;
import lombok.Getter;
import lombok.NoArgsConstructor;

@Entity
@Table(name = "gpu_benchmark")
@Getter
@NoArgsConstructor
@AllArgsConstructor
public class GpuBenchmark {
    @Id
    @Column(name = "gpu_id")
    private String gpuId;
    private Integer score;
}
