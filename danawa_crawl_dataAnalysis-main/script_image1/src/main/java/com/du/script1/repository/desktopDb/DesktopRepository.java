package com.du.script1.repository.desktopDb;

import com.du.script1.domain.desktopDb.Desktop;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.List;

@Repository
public interface DesktopRepository extends JpaRepository<Desktop, Long> {
    List<Desktop> findByCpuIdIsNotNull();
}
