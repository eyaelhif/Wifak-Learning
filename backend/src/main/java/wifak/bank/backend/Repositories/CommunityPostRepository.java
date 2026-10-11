package wifak.bank.backend.Repositories;

import org.springframework.data.jpa.repository.JpaRepository;
import wifak.bank.backend.entities.CommunityPost;

import java.time.LocalDateTime;
import java.util.List;

public interface CommunityPostRepository extends JpaRepository<CommunityPost, Long> {

    /** Sujets de discussion (messages sans parent), du plus récent au plus ancien. */
    List<CommunityPost> findByParentIsNullOrderByCreatedAtDesc();

    long countByCreatedAtGreaterThanEqual(LocalDateTime since);

    long countByAuthorId(Long authorId);
}
