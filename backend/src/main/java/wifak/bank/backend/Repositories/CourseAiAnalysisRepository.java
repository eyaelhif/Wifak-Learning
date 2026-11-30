package wifak.bank.backend.Repositories;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import wifak.bank.backend.entities.CourseAiAnalysis;

import java.util.List;
import java.util.Optional;

public interface CourseAiAnalysisRepository extends JpaRepository<CourseAiAnalysis, Long> {
    Optional<CourseAiAnalysis> findByCourseId(Long courseId);

    /**
     * Cours PUBLIÉS qui ont une analyse IA, pour l'assistant du catalogue :
     * [identifiant de l'analyse côté Python, id du cours, titre, type de contenu].
     * Ne charge pas le JSON complet des analyses.
     */
    @Query("select a.pythonCourseId, c.id, c.title, c.contentType from CourseAiAnalysis a join a.course c "
            + "where c.publicationStatus = 'PUBLISHED' and a.pythonCourseId is not null")
    List<Object[]> findPublishedForAssistant();
}
