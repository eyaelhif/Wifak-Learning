package wifak.bank.backend.Repositories;

import org.springframework.data.jpa.repository.JpaRepository;
import wifak.bank.backend.entities.LearningEvent;

public interface LearningEventRepository extends JpaRepository<LearningEvent, Long> {

    long countByUserId(Long userId);
}
