package wifak.bank.backend.Repositories;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import wifak.bank.backend.entities.LoginEvent;

import java.time.LocalDateTime;
import java.util.List;

public interface LoginEventRepository extends JpaRepository<LoginEvent, Long> {

    long countByUserId(Long userId);

    List<LoginEvent> findTop20ByUserIdOrderByCreatedAtDesc(Long userId);

    /** Date de chaque connexion depuis `since` (tous les utilisateurs). */
    @Query("select e.createdAt from LoginEvent e where e.createdAt >= :since")
    List<LocalDateTime> datesSince(@Param("since") LocalDateTime since);

    /** Date de chaque connexion d'un utilisateur depuis `since`. */
    @Query("select e.createdAt from LoginEvent e where e.user.id = :userId and e.createdAt >= :since")
    List<LocalDateTime> datesForUserSince(@Param("userId") Long userId, @Param("since") LocalDateTime since);

    /** Une ligne par utilisateur : [userId, nombre total de connexions]. */
    @Query("select e.user.id, count(e) from LoginEvent e group by e.user.id")
    List<Object[]> countsByUser();

    /** Une ligne par utilisateur : [userId, connexions depuis `since`]. */
    @Query("select e.user.id, count(e) from LoginEvent e where e.createdAt >= :since group by e.user.id")
    List<Object[]> countsByUserSince(@Param("since") LocalDateTime since);
}
