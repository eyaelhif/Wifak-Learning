package wifak.bank.backend.Repositories;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import wifak.bank.backend.entities.PointTransaction;

import java.time.LocalDateTime;
import java.util.List;

public interface PointTransactionRepository extends JpaRepository<PointTransaction, Long> {

    boolean existsByUserIdAndUniqueKey(Long userId, String uniqueKey);

    List<PointTransaction> findByUserIdAndCreatedAtGreaterThanEqual(Long userId, LocalDateTime since);

    List<PointTransaction> findTop15ByUserIdOrderByCreatedAtDesc(Long userId);

    List<PointTransaction> findByUserIdAndTypeOrderByCreatedAtDesc(Long userId, String type);

    @Query("select coalesce(sum(p.points), 0) from PointTransaction p where p.user.id = :userId")
    Long totalForUser(@Param("userId") Long userId);

    @Query("select coalesce(sum(p.points), 0) from PointTransaction p where p.user.id = :userId and p.createdAt >= :since")
    Long totalForUserSince(@Param("userId") Long userId, @Param("since") LocalDateTime since);

    /** Une ligne par utilisateur : [userId, total]. */
    @Query("select p.user.id, sum(p.points) from PointTransaction p group by p.user.id")
    List<Object[]> totalsByUser();

    /** Une ligne par type de gain : [type, total]. */
    @Query("select p.type, sum(p.points) from PointTransaction p where p.user.id = :userId group by p.type")
    List<Object[]> totalsByTypeForUser(@Param("userId") Long userId);
}
