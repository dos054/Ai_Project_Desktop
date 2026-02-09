package com.du.script1.repository.desktopDb;

import com.du.script1.domain.desktopDb.GpuBenchmark;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

@Repository
public interface GpuBenchmarkRepository extends JpaRepository<GpuBenchmark, String> {
}
