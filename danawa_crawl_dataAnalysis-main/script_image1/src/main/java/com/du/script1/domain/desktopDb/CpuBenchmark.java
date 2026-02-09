package com.du.script1.domain.desktopDb;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import lombok.AllArgsConstructor;
import lombok.Getter;
import lombok.NoArgsConstructor;

@Entity
@Table(name = "cpu_benchmark")
@Getter
@NoArgsConstructor
@AllArgsConstructor
public class CpuBenchmark {
    @Id
    @Column(name = "cpu_id")
    private String cpuId;
    private Integer score;
}
