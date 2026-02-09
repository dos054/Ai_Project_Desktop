package com.du.script1.domain.desktopDb;

import com.du.script1.domain.converter.JsonMapConverter;
import jakarta.persistence.*;
import lombok.AllArgsConstructor;
import lombok.Getter;
import lombok.NoArgsConstructor;

import java.time.LocalDateTime;
import java.util.Map;

@Entity
@Table(name = "desktop")
@Getter
@NoArgsConstructor
@AllArgsConstructor
public class Desktop {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "product_code", nullable = false)
    private String productCode;

    @Column(nullable = false)
    private String name;


    @Column(columnDefinition = "json")
    @Convert(converter = JsonMapConverter.class)
    private Map<String, Object> specifications;

    @Column(name = "category_id")
    private Long categoryId;

    private String manufacturer;

    @Column(name = "updated_at")
    private LocalDateTime updatedAt;

    @Column(name = "cpu_id")
    private String cpuId;

    @Column(name = "gpu_id")
    private String gpuId;
}
