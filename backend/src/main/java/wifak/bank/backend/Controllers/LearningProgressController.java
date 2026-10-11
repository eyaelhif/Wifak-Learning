package wifak.bank.backend.Controllers;

import org.springframework.web.bind.annotation.*;
import wifak.bank.backend.Services.LearningProgressService;
import wifak.bank.backend.Services.LearningProgressService.CourseProgress;
import wifak.bank.backend.Services.LearningProgressService.ProgressUpdate;
import wifak.bank.backend.Services.LearningProgressService.QuizUpdate;

import java.util.List;

/**
 * Progression de lecture de l'apprenant connecté (frontoffice).
 *
 * GET /api/progress/me                   -> progression dans tous les cours ouverts
 * GET /api/progress/courses/{courseId}   -> progression dans un cours (null si jamais ouvert)
 * PUT /api/progress/courses/{courseId}   -> enregistre la page consultée
 */
@RestController
@RequestMapping("/api/progress")
public class LearningProgressController {

    private final LearningProgressService progressService;

    public LearningProgressController(LearningProgressService progressService) {
        this.progressService = progressService;
    }

    @GetMapping("/me")
    public List<CourseProgress> getMyProgress() {
        return progressService.getMyProgress();
    }

    @GetMapping("/courses/{courseId}")
    public CourseProgress getMyCourseProgress(@PathVariable Long courseId) {
        return progressService.getMyCourseProgress(courseId);
    }

    @PutMapping("/courses/{courseId}")
    public CourseProgress updateMyCourseProgress(@PathVariable Long courseId, @RequestBody ProgressUpdate update) {
        return progressService.updateMyCourseProgress(courseId, update);
    }

    /** Réponses de l'apprenant au quiz IA du cours (score calculé côté serveur). */
    @PutMapping("/courses/{courseId}/quiz")
    public CourseProgress updateMyQuiz(@PathVariable Long courseId, @RequestBody QuizUpdate update) {
        return progressService.updateMyQuiz(courseId, update);
    }
}
