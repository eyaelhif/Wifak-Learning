package wifak.bank.backend.Services;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import wifak.bank.backend.Repositories.CourseRepository;
import wifak.bank.backend.Repositories.EnrollmentRepository;
import wifak.bank.backend.entities.Course;
import wifak.bank.backend.entities.Enrollment;
import wifak.bank.backend.entities.User;

import java.time.LocalDateTime;
import java.util.Comparator;
import java.util.List;
import java.util.Map;

/**
 * Progression de lecture de l'apprenant connecté dans chaque cours.
 *
 * Le frontoffice signale la page consultée à chaque changement de page ;
 * l'inscription (Enrollment) est créée automatiquement à la première visite.
 * La progression = page la plus avancée atteinte / nombre de pages ; le cours
 * est terminé quand la dernière page (avis de fin de cours) a été atteinte.
 */
@Service
@Transactional
public class LearningProgressService {

    /** Progression d'un cours, telle qu'affichée dans la page « Progress ». */
    public record CourseProgress(Long courseId, String courseTitle, String courseCategory, String courseImage,
                                 int progress, boolean completed, Integer lastSlideIndex, Integer maxSlideIndex,
                                 Integer totalSlides, long timeSpentSeconds, LocalDateTime enrolledAt,
                                 LocalDateTime lastAccessedAt, LocalDateTime completedAt, Integer myRating,
                                 Integer quizTotal, Integer quizAnswered, Integer quizCorrect,
                                 Map<String, String> quizAnswers, int pointsEarned,
                                 LocalDateTime quizStartedAt, LocalDateTime quizFinishedAt, String quizEndReason) {}

    /** Corps de la requête PUT envoyée par le frontoffice. */
    public record ProgressUpdate(Integer slideIndex, Integer totalSlides, Integer secondsSpent) {}

    /** Réponses au quiz IA : {"indexQuestion": "option choisie"}. */
    public record QuizUpdate(Map<String, String> answers) {}

    /** Fin du quiz : raison (TERMINE, QUITTE, ONGLET) et dernières réponses pas encore envoyées. */
    public record QuizFinish(String reason, Map<String, String> answers) {}

    private static final java.util.Set<String> END_REASONS = java.util.Set.of("TERMINE", "QUITTE", "ONGLET");

    // Un envoi ne peut pas compter plus de 10 minutes : évite qu'un onglet
    // oublié ouvert gonfle le temps d'étude.
    private static final int MAX_SECONDS_PER_UPDATE = 600;

    private final EnrollmentRepository enrollmentRepository;
    private final CourseRepository courseRepository;
    private final CurrentUserService currentUserService;
    private final CourseReviewService courseReviewService;
    private final AiQuizReader aiQuizReader;
    private final PointsService pointsService;

    public LearningProgressService(EnrollmentRepository enrollmentRepository,
                                   CourseRepository courseRepository,
                                   CurrentUserService currentUserService,
                                   CourseReviewService courseReviewService,
                                   AiQuizReader aiQuizReader,
                                   PointsService pointsService) {
        this.enrollmentRepository = enrollmentRepository;
        this.courseRepository = courseRepository;
        this.currentUserService = currentUserService;
        this.courseReviewService = courseReviewService;
        this.aiQuizReader = aiQuizReader;
        this.pointsService = pointsService;
    }

    /**
     * Enregistre les réponses de l'apprenant au quiz IA du cours. Le score est
     * calculé ICI, à partir des bonnes réponses de l'analyse IA (et non pas
     * envoyé par le navigateur).
     */
    public CourseProgress updateMyQuiz(Long courseId, QuizUpdate update) {
        User me = currentUserService.getCurrentUser();
        Course course = courseRepository.findById(courseId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Cours introuvable."));
        List<AiQuizReader.AiQuizQuestion> questions = aiQuizReader.questions(courseId);
        if (questions.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Ce cours n'a pas de quiz IA.");
        }

        Enrollment e = enrollmentRepository.findByUserIdAndCourseId(me.getId(), courseId)
                .orElseGet(() -> {
                    Enrollment created = new Enrollment();
                    created.setUser(me);
                    created.setCourse(course);
                    return created;
                });

        // Quiz déjà terminé (fini, page quittée ou onglet changé) : plus aucune réponse acceptée.
        if (e.getQuizFinishedAt() != null) {
            return toView(e, courseReviewService.getMyRatings().get(courseId), 0);
        }
        if (e.getQuizStartedAt() == null) {
            e.setQuizStartedAt(LocalDateTime.now());
        }

        // Une réponse donnée est DÉFINITIVE : on part des réponses déjà
        // enregistrées et on n'accepte que les questions encore sans réponse.
        Map<String, String> answers = new java.util.LinkedHashMap<>();
        Map<String, String> previous = aiQuizReader.readAnswers(e.getQuizAnswersJson());
        if (previous != null) {
            previous.forEach((key, value) -> {
                try {
                    int index = Integer.parseInt(key);
                    if (index >= 0 && index < questions.size() && value != null) {
                        answers.put(String.valueOf(index), value);
                    }
                } catch (NumberFormatException ignored) {
                    // clé invalide : ignorée
                }
            });
        }
        int earned = 0;
        if (update != null && update.answers() != null) {
            for (Map.Entry<String, String> entry : update.answers().entrySet()) {
                int index;
                try {
                    index = Integer.parseInt(entry.getKey());
                } catch (NumberFormatException ex) {
                    continue;
                }
                if (index < 0 || index >= questions.size() || entry.getValue() == null
                        || answers.containsKey(String.valueOf(index))) {
                    continue; // hors limites, vide ou déjà répondue (non modifiable)
                }
                String choice = entry.getValue().length() > 500 ? entry.getValue().substring(0, 500) : entry.getValue();
                answers.put(String.valueOf(index), choice);
                if (choice.equals(questions.get(index).correctAnswer())) {
                    // +10 points par question réussie (une seule fois par question)
                    earned += pointsService.award(me, "QUIZ_CORRECT", PointsService.QUIZ_CORRECT,
                            "Bonne réponse au quiz de « " + course.getTitle() + " »", courseId,
                            "QUIZ_CORRECT:" + courseId + ":" + index);
                }
            }
        }
        int correct = 0;
        for (Map.Entry<String, String> entry : answers.entrySet()) {
            if (entry.getValue().equals(questions.get(Integer.parseInt(entry.getKey())).correctAnswer())) {
                correct++;
            }
        }
        e.setQuizAnswersJson(aiQuizReader.writeAnswers(answers));
        e.setQuizTotal(questions.size());
        e.setQuizAnswered(answers.size());
        e.setQuizCorrect(correct);
        e.setQuizUpdatedAt(LocalDateTime.now());
        e.setLastAccessedAt(LocalDateTime.now());
        enrollmentRepository.save(e);
        if (correct == questions.size()) {
            earned += pointsService.award(me, "QUIZ_PERFECT", PointsService.QUIZ_PERFECT,
                    "Quiz réussi à 100 % : « " + course.getTitle() + " »", courseId, "QUIZ_PERFECT:" + courseId);
        }
        return toView(e, courseReviewService.getMyRatings().get(courseId), earned);
    }

    /**
     * Début du quiz : l'apprenant a confirmé dans la fenêtre « Commencer le quiz ».
     * Sans effet si le quiz est déjà commencé ou terminé.
     */
    public CourseProgress startMyQuiz(Long courseId) {
        User me = currentUserService.getCurrentUser();
        Course course = courseRepository.findById(courseId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Cours introuvable."));
        Enrollment e = enrollmentRepository.findByUserIdAndCourseId(me.getId(), courseId)
                .orElseGet(() -> {
                    Enrollment created = new Enrollment();
                    created.setUser(me);
                    created.setCourse(course);
                    return created;
                });
        if (e.getQuizStartedAt() == null && e.getQuizFinishedAt() == null) {
            e.setQuizStartedAt(LocalDateTime.now());
            List<AiQuizReader.AiQuizQuestion> questions = aiQuizReader.questions(courseId);
            e.setQuizTotal(questions.size());
            e.setLastAccessedAt(LocalDateTime.now());
            enrollmentRepository.save(e);
        }
        return toView(e, courseReviewService.getMyRatings().get(courseId), 0);
    }

    /**
     * Fin du quiz (définitive). La note est celle obtenue à ce moment-là :
     * les questions sans réponse comptent comme fausses (score = bonnes réponses / total).
     */
    public CourseProgress finishMyQuiz(Long courseId, QuizFinish finish) {
        if (finish != null && finish.answers() != null && !finish.answers().isEmpty()) {
            updateMyQuiz(courseId, new QuizUpdate(finish.answers()));
        }
        User me = currentUserService.getCurrentUser();
        Enrollment e = enrollmentRepository.findByUserIdAndCourseId(me.getId(), courseId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Quiz jamais commencé."));
        if (e.getQuizFinishedAt() == null) {
            String reason = finish == null || finish.reason() == null ? "TERMINE" : finish.reason().toUpperCase();
            e.setQuizEndReason(END_REASONS.contains(reason) ? reason : "TERMINE");
            if (e.getQuizStartedAt() == null) {
                e.setQuizStartedAt(LocalDateTime.now());
            }
            if (e.getQuizTotal() == null) {
                e.setQuizTotal(aiQuizReader.questions(courseId).size());
            }
            if (e.getQuizCorrect() == null) {
                e.setQuizCorrect(0);
            }
            if (e.getQuizAnswered() == null) {
                e.setQuizAnswered(0);
            }
            e.setQuizFinishedAt(LocalDateTime.now());
            e.setLastAccessedAt(LocalDateTime.now());
            enrollmentRepository.save(e);
        }
        return toView(e, courseReviewService.getMyRatings().get(courseId), 0);
    }

    @Transactional(readOnly = true)
    public List<CourseProgress> getMyProgress() {
        User me = currentUserService.getCurrentUser();
        Map<Long, Integer> myRatings = courseReviewService.getMyRatings();
        return enrollmentRepository.findByUserId(me.getId()).stream()
                .sorted(Comparator.comparing(
                        (Enrollment e) -> e.getLastAccessedAt() != null ? e.getLastAccessedAt() : e.getEnrolledAt(),
                        Comparator.nullsLast(Comparator.reverseOrder())))
                .map(e -> toView(e, myRatings.get(e.getCourse().getId())))
                .toList();
    }

    /** Progression dans un cours, ou null si l'apprenant ne l'a jamais ouvert. */
    @Transactional(readOnly = true)
    public CourseProgress getMyCourseProgress(Long courseId) {
        User me = currentUserService.getCurrentUser();
        return enrollmentRepository.findByUserIdAndCourseId(me.getId(), courseId)
                .map(e -> toView(e, courseReviewService.getMyRatings().get(courseId)))
                .orElse(null);
    }

    public CourseProgress updateMyCourseProgress(Long courseId, ProgressUpdate update) {
        if (update == null || update.slideIndex() == null || update.totalSlides() == null
                || update.totalSlides() < 1 || update.slideIndex() < 0 || update.slideIndex() >= update.totalSlides()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Progression invalide.");
        }
        User me = currentUserService.getCurrentUser();
        Course course = courseRepository.findById(courseId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Cours introuvable."));

        Enrollment e = enrollmentRepository.findByUserIdAndCourseId(me.getId(), courseId)
                .orElseGet(() -> {
                    Enrollment created = new Enrollment();
                    created.setUser(me);
                    created.setCourse(course);
                    return created;
                });
        int earned = 0;
        if (e.getId() == null) {
            earned += pointsService.award(me, "COURSE_STARTED", PointsService.COURSE_STARTED,
                    "Nouveau cours commencé : « " + course.getTitle() + " »", courseId, "COURSE_STARTED:" + courseId);
        }

        int total = update.totalSlides();
        int slide = update.slideIndex();
        int previousMax = e.getMaxSlideIndex() == null ? -1 : e.getMaxSlideIndex();
        // Si le cours a été ré-analysé et compte moins de pages, on recadre.
        int max = Math.min(Math.max(previousMax, slide), total - 1);

        e.setTotalSlides(total);
        e.setLastSlideIndex(slide);
        e.setMaxSlideIndex(max);
        e.setLastAccessedAt(LocalDateTime.now());

        int seconds = update.secondsSpent() == null ? 0
                : Math.max(0, Math.min(update.secondsSpent(), MAX_SECONDS_PER_UPDATE));
        long totalSeconds = (e.getTimeSpentSeconds() == null ? 0L : e.getTimeSpentSeconds()) + seconds;
        e.setTimeSpentSeconds(totalSeconds);
        e.setTimeSpentMinutes((int) (totalSeconds / 60));

        boolean completed = max >= total - 1;
        int progress = completed ? 100 : (int) Math.round((max + 1) * 100.0 / total);
        // La progression enregistrée ne recule jamais.
        e.setProgress(Math.max(e.getProgress() == null ? 0 : e.getProgress(), progress));
        if ((completed || e.getProgress() >= 100) && e.getCompletedAt() == null) {
            e.setCompletedAt(LocalDateTime.now());
            earned += pointsService.award(me, "COURSE_COMPLETED", PointsService.COURSE_COMPLETED,
                    "Cours terminé : « " + course.getTitle() + " »", courseId, "COURSE_COMPLETED:" + courseId);
        }

        enrollmentRepository.save(e);
        return toView(e, courseReviewService.getMyRatings().get(courseId), earned);
    }

    private CourseProgress toView(Enrollment e, Integer myRating) {
        return toView(e, myRating, 0);
    }

    private CourseProgress toView(Enrollment e, Integer myRating, int pointsEarned) {
        Course c = e.getCourse();
        int progress = e.getProgress() == null ? 0 : e.getProgress();
        return new CourseProgress(
                c.getId(), c.getTitle(), c.getCategoryLabel(), c.getImage(),
                progress, e.getCompletedAt() != null || progress >= 100,
                e.getLastSlideIndex(), e.getMaxSlideIndex(), e.getTotalSlides(),
                e.getTimeSpentSeconds() != null ? e.getTimeSpentSeconds()
                        : (e.getTimeSpentMinutes() == null ? 0L : e.getTimeSpentMinutes() * 60L),
                e.getEnrolledAt(), e.getLastAccessedAt(), e.getCompletedAt(), myRating,
                e.getQuizTotal(), e.getQuizAnswered(), e.getQuizCorrect(),
                aiQuizReader.readAnswers(e.getQuizAnswersJson()), pointsEarned,
                e.getQuizStartedAt(), e.getQuizFinishedAt(), e.getQuizEndReason());
    }
}
