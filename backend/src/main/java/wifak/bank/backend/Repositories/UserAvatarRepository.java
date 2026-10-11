package wifak.bank.backend.Repositories;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import wifak.bank.backend.entities.UserAvatar;

import java.time.LocalDateTime;

public interface UserAvatarRepository extends JpaRepository<UserAvatar, Long> {

    /** Date de mise à jour de la photo, sans charger l'image elle-même. */
    @Query("select a.updatedAt from UserAvatar a where a.userId = :userId")
    LocalDateTime findUpdatedAt(@Param("userId") Long userId);

    /** Une ligne par photo : [userId, date de mise à jour] (sans charger les images). */
    @Query("select a.userId, a.updatedAt from UserAvatar a")
    java.util.List<Object[]> allUpdatedAt();

    @Modifying
    @Query("delete from UserAvatar a where a.userId = :userId")
    void deleteById(@Param("userId") Long userId);
}
