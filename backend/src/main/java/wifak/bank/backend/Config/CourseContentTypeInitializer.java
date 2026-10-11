package wifak.bank.backend.Config;

import jakarta.persistence.EntityManager;
import jakarta.persistence.PersistenceContext;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;
import wifak.bank.backend.Repositories.ChapterRepository;
import wifak.bank.backend.Repositories.CourseAiAnalysisRepository;
import wifak.bank.backend.Repositories.CourseRepository;
import wifak.bank.backend.entities.Course;

/**
 * Le type de cours (vide, importé, vidéo) n'existait pas pour les anciens cours :
 * au démarrage, chaque cours sans type reçoit le type qui correspond à son contenu.
 *   - une vidéo           : VIDEO
 *   - une analyse IA (PDF) : DOCUMENT
 *   - des chapitres        : EMPTY (cours rédigé dans le studio)
 *   - rien                 : DOCUMENT (le parcours habituel était l'import d'un PDF)
 * Ne fait rien pour les cours qui ont déjà un type.
 */
@Component
public class CourseContentTypeInitializer implements ApplicationRunner {

    private final CourseRepository courseRepository;
    private final CourseAiAnalysisRepository analysisRepository;
    private final ChapterRepository chapterRepository;

    @PersistenceContext
    private EntityManager entityManager;

    public CourseContentTypeInitializer(CourseRepository courseRepository, CourseAiAnalysisRepository analysisRepository,
                                        ChapterRepository chapterRepository) {
        this.courseRepository = courseRepository;
        this.analysisRepository = analysisRepository;
        this.chapterRepository = chapterRepository;
    }

    @Override
    @Transactional
    public void run(ApplicationArguments args) {
        for (Course course : courseRepository.findAll()) {
            if (course.hasStoredContentType()) {
                continue;
            }
            String type;
            if (course.hasVideo()) {
                type = "VIDEO";
            } else if (analysisRepository.findByCourseId(course.getId()).isPresent()) {
                type = "DOCUMENT";
            } else if (!chapterRepository.findByCourseIdOrderByChapterOrderAsc(course.getId()).isEmpty()) {
                type = "EMPTY";
            } else {
                type = "DOCUMENT";
            }
            // Mise à jour ciblée de la seule colonne (sans revalider tout le cours).
            entityManager.createQuery("update Course c set c.contentType = :type where c.id = :id")
                    .setParameter("type", type)
                    .setParameter("id", course.getId())
                    .executeUpdate();
        }
    }
}
