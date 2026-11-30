package wifak.bank.backend.Controllers;

import org.springframework.web.bind.annotation.*;
import wifak.bank.backend.Services.ConceptMasteryService;
import wifak.bank.backend.Services.ConceptMasteryService.MyMastery;
import wifak.bank.backend.Services.LearningProgressService;
import wifak.bank.backend.Services.LearningProgressService.CourseProgress;
import wifak.bank.backend.Services.LearningProgressService.ProgressUpdate;
import wifak.bank.backend.Services.LearningProgressService.QuizFinish;
import wifak.bank.backend.Services.LearningProgressService.QuizUpdate;

import java.util.List;

/**
 * Progression de lecture de l'apprenant connecté (frontoffice).
 *
 * GET /api/progress/me                   -> progression dans tous les cours ouverts
 * GET /api/progress/me/mastery           -> maîtrise par notion (réponses aux quiz IA)
 * GET /api/progress/courses/{courseId}   -> progression dans un cours (null si jamais ouvert)
 * PUT /api/progress/courses/{courseId}   -> enregistre la page consultée
 * POST /api/progress/courses/{courseId}/quiz/start  -> début du quiz (après confirmation)
 * POST /api/progress/courses/{courseId}/quiz/finish -> fin définitive du quiz (note figée)
 */
@RestController
@RequestMapping("/api/progress")
public class LearningProgressController {

    private final LearningProgressService progressService;
    private final ConceptMasteryService masteryService;

    public LearningProgressController(LearningProgressService progressService,
                                      ConceptMasteryService masteryService) {
        this.progressService = progressService;
        this.masteryService = masteryService;
    }

    /** Maîtrise de chaque notion vue dans les quiz, et notions à revoir. */
    @GetMapping("/me/mastery")
    public MyMastery getMyMastery() {
        return masteryService.getMyMastery();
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

    /** Début du quiz : l'apprenant a confirmé vouloir le commencer. */
    @PostMapping("/courses/{courseId}/quiz/start")
    public CourseProgress startMyQuiz(@PathVariable Long courseId) {
        return progressService.startMyQuiz(courseId);
    }

    /** Fin du quiz (terminé, page quittée ou onglet changé) : la note est figée. */
    @PostMapping("/courses/{courseId}/quiz/finish")
    public CourseProgress finishMyQuiz(@PathVariable Long courseId, @RequestBody(required = false) QuizFinish finish) {
        return progressService.finishMyQuiz(courseId, finish);
    }
}
