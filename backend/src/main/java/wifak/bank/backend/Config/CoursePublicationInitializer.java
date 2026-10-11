package wifak.bank.backend.Config;

import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;
import wifak.bank.backend.Repositories.CourseAiAnalysisRepository;
import wifak.bank.backend.Repositories.CourseRepository;
import wifak.bank.backend.entities.Course;

import java.time.LocalDateTime;

/**
 * Migration au démarrage : les cours créés avant le circuit de validation
 * n'ont pas de statut. Ceux qui avaient déjà une analyse IA (donc visibles
 * dans le frontoffice) deviennent PUBLISHED, les autres DRAFT.
 */
@Component
@Order(20)
public class CoursePublicationInitializer implements ApplicationRunner {

    private final CourseRepository courseRepository;
    private final CourseAiAnalysisRepository analysisRepository;

    public CoursePublicationInitializer(CourseRepository courseRepository, CourseAiAnalysisRepository analysisRepository) {
        this.courseRepository = courseRepository;
        this.analysisRepository = analysisRepository;
    }

    @Override
    @Transactional
    public void run(ApplicationArguments args) {
        for (Course course : courseRepository.findAll()) {
            if (course.getPublicationStatus() == null || course.getPublicationStatus().isBlank()) {
                boolean analysed = analysisRepository.findByCourseId(course.getId()).isPresent();
                course.setPublicationStatus(analysed ? "PUBLISHED" : "DRAFT");
                if (analysed) {
                    course.setPublishedAt(LocalDateTime.now());
                }
                courseRepository.save(course);
            }
        }
    }
}
