package wifak.bank.backend.Services;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import wifak.bank.backend.Repositories.CourseAiAnalysisRepository;
import wifak.bank.backend.Repositories.CourseRepository;
import wifak.bank.backend.Repositories.CourseReviewRepository;
import wifak.bank.backend.Repositories.EnrollmentRepository;
import wifak.bank.backend.entities.*;

import java.time.LocalDateTime;
import java.util.*;

/**
 * Tableau de bord d'un cours pour le backoffice : qui l'a consulté, où en est
 * chaque apprenant, la note qu'il a donnée, et le détail des quiz (quiz IA du
 * cours et quiz créés manuellement).
 */
@Service
@Transactional(readOnly = true)
public class CourseInsightsService {

    public record CourseInfo(Long id, String title, String category, LocalDateTime createdAt,
                             String creatorFullName, boolean hasAiAnalysis) {}

    public record Summary(int visitors, int completed, int inProgress, int averageProgress,
                          int completionRate, long totalStudySeconds, double ratingAverage, int ratingCount,
                          int[] ratingDistribution, int quizParticipants, Integer quizAverageScore) {}

    public record LearnerRow(Long userId, String fullName, String email, LocalDateTime enrolledAt,
                             LocalDateTime lastAccessedAt, LocalDateTime completedAt, int progress,
                             boolean completed, Integer pagesReached, Integer totalPages, long timeSpentSeconds,
                             Integer rating, String comment, LocalDateTime reviewedAt,
                             Integer quizAnswered, Integer quizCorrect, Integer quizTotal, Integer quizScore) {}

    public record AiQuizQuestionStats(int index, String question, String difficulty, String correctAnswer,
                                      int answeredCount, int correctCount, Integer successRate) {}

    public record AiQuizStats(int questionCount, Map<String, Integer> difficulties, int participants,
                              Integer averageScore, List<AiQuizQuestionStats> questions) {}

    public record QuizAttemptRow(String userFullName, Double score, Boolean passed, String status,
                                 LocalDateTime submittedAt) {}

    public record ManualQuizStats(Long id, String title, Integer passingScore, int questionCount, boolean active,
                                  int attempts, int participants, Integer averageScore, Integer passRate,
                                  List<QuizAttemptRow> recentAttempts) {}

    public record CourseInsights(CourseInfo course, Summary summary, List<LearnerRow> learners,
                                 AiQuizStats aiQuiz, List<ManualQuizStats> quizzes) {}

    private final CourseRepository courseRepository;
    private final EnrollmentRepository enrollmentRepository;
    private final CourseReviewRepository reviewRepository;
    private final CourseAiAnalysisRepository analysisRepository;
    private final AiQuizReader aiQuizReader;

    public CourseInsightsService(CourseRepository courseRepository,
                                 EnrollmentRepository enrollmentRepository,
                                 CourseReviewRepository reviewRepository,
                                 CourseAiAnalysisRepository analysisRepository,
                                 AiQuizReader aiQuizReader) {
        this.courseRepository = courseRepository;
        this.enrollmentRepository = enrollmentRepository;
        this.reviewRepository = reviewRepository;
        this.analysisRepository = analysisRepository;
        this.aiQuizReader = aiQuizReader;
    }

    public CourseInsights getInsights(Long courseId) {
        Course course = courseRepository.findById(courseId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Cours introuvable."));

        List<Enrollment> enrollments = enrollmentRepository.findByCourseId(courseId);
        List<CourseReview> reviews = reviewRepository.findByCourseIdOrderByUpdatedAtDesc(courseId);
        Map<Long, CourseReview> reviewByUser = new HashMap<>();
        reviews.forEach(r -> reviewByUser.put(r.getUser().getId(), r));

        List<AiQuizReader.AiQuizQuestion> aiQuestions = aiQuizReader.questions(courseId);

        // ── Apprenants : une ligne par personne ayant ouvert (ou noté) le cours ──
        List<LearnerRow> learners = new ArrayList<>();
        Set<Long> seen = new HashSet<>();
        int[] answeredPerQuestion = new int[aiQuestions.size()];
        int[] correctPerQuestion = new int[aiQuestions.size()];
        long totalSeconds = 0;
        int progressSum = 0;
        int completed = 0;
        int quizParticipants = 0;
        int quizScoreSum = 0;

        for (Enrollment e : enrollments) {
            User u = e.getUser();
            seen.add(u.getId());
            int progress = e.getProgress() == null ? 0 : e.getProgress();
            boolean done = e.getCompletedAt() != null || progress >= 100;
            long seconds = e.getTimeSpentSeconds() != null ? e.getTimeSpentSeconds()
                    : (e.getTimeSpentMinutes() == null ? 0L : e.getTimeSpentMinutes() * 60L);
            CourseReview review = reviewByUser.get(u.getId());

            Integer quizScore = null;
            if (e.getQuizAnswered() != null && e.getQuizAnswered() > 0 && e.getQuizTotal() != null && e.getQuizTotal() > 0) {
                quizScore = (int) Math.round(100.0 * (e.getQuizCorrect() == null ? 0 : e.getQuizCorrect()) / e.getQuizTotal());
                quizParticipants++;
                quizScoreSum += quizScore;
            }
            // Réussite par question (pour repérer les questions les plus ratées).
            Map<String, String> answers = aiQuizReader.readAnswers(e.getQuizAnswersJson());
            for (Map.Entry<String, String> a : answers.entrySet()) {
                try {
                    int idx = Integer.parseInt(a.getKey());
                    if (idx >= 0 && idx < aiQuestions.size()) {
                        answeredPerQuestion[idx]++;
                        if (a.getValue() != null && a.getValue().equals(aiQuestions.get(idx).correctAnswer())) {
                            correctPerQuestion[idx]++;
                        }
                    }
                } catch (NumberFormatException ignored) {
                    // clé invalide : ignorée
                }
            }

            learners.add(new LearnerRow(u.getId(), u.getFullName(), u.getEmail(), e.getEnrolledAt(),
                    e.getLastAccessedAt(), e.getCompletedAt(), done ? 100 : progress, done,
                    e.getMaxSlideIndex() == null ? null : e.getMaxSlideIndex() + 1, e.getTotalSlides(), seconds,
                    review == null ? null : review.getRating(), review == null ? null : review.getComment(),
                    review == null ? null : review.getUpdatedAt(),
                    e.getQuizAnswered(), e.getQuizCorrect(), e.getQuizTotal(), quizScore));
            totalSeconds += seconds;
            progressSum += done ? 100 : progress;
            if (done) completed++;
        }
        // Avis laissés par des personnes sans suivi enregistré (anciens avis).
        for (CourseReview r : reviews) {
            if (seen.add(r.getUser().getId())) {
                User u = r.getUser();
                learners.add(new LearnerRow(u.getId(), u.getFullName(), u.getEmail(), null, null, null, 0, false,
                        null, null, 0L, r.getRating(), r.getComment(), r.getUpdatedAt(), null, null, null, null));
            }
        }
        learners.sort(Comparator.comparing(
                (LearnerRow l) -> l.lastAccessedAt() != null ? l.lastAccessedAt() : l.reviewedAt(),
                Comparator.nullsLast(Comparator.reverseOrder())));

        int visitors = enrollments.size();
        int[] distribution = new int[5];
        double ratingSum = 0;
        for (CourseReview r : reviews) {
            int rating = Math.max(1, Math.min(5, r.getRating()));
            distribution[rating - 1]++;
            ratingSum += rating;
        }
        Integer quizAverage = quizParticipants == 0 ? null : Math.round((float) quizScoreSum / quizParticipants);

        Summary summary = new Summary(
                visitors, completed, visitors - completed,
                visitors == 0 ? 0 : Math.round((float) progressSum / visitors),
                visitors == 0 ? 0 : Math.round(100f * completed / visitors),
                totalSeconds,
                reviews.isEmpty() ? 0.0 : Math.round(ratingSum / reviews.size() * 10.0) / 10.0,
                reviews.size(), distribution, quizParticipants, quizAverage);

        // ── Quiz IA ──
        AiQuizStats aiQuiz = null;
        if (!aiQuestions.isEmpty()) {
            Map<String, Integer> difficulties = new LinkedHashMap<>();
            List<AiQuizQuestionStats> questionStats = new ArrayList<>();
            for (AiQuizReader.AiQuizQuestion q : aiQuestions) {
                String difficulty = q.difficulty() == null || q.difficulty().isBlank() ? "non précisée" : q.difficulty();
                difficulties.merge(difficulty, 1, Integer::sum);
                int answered = answeredPerQuestion[q.index()];
                int correct = correctPerQuestion[q.index()];
                questionStats.add(new AiQuizQuestionStats(q.index(), q.question(), difficulty, q.correctAnswer(),
                        answered, correct, answered == 0 ? null : Math.round(100f * correct / answered)));
            }
            aiQuiz = new AiQuizStats(aiQuestions.size(), difficulties, quizParticipants, quizAverage, questionStats);
        }

        // ── Quiz créés dans le backoffice ──
        List<ManualQuizStats> quizzes = new ArrayList<>();
        for (Quiz quiz : course.getQuizzes()) {
            List<QuizAttempt> attempts = quiz.getAttempts();
            Set<Long> participants = new HashSet<>();
            double scoreSum = 0;
            int scored = 0;
            int passed = 0;
            for (QuizAttempt a : attempts) {
                participants.add(a.getUser().getId());
                if (a.getSubmittedAt() != null && a.getScore() != null) {
                    scoreSum += a.getScore();
                    scored++;
                    if (Boolean.TRUE.equals(a.getPassed())) passed++;
                }
            }
            List<QuizAttemptRow> recent = attempts.stream()
                    .sorted(Comparator.comparing(QuizAttempt::getStartedAt, Comparator.nullsLast(Comparator.reverseOrder())))
                    .limit(10)
                    .map(a -> new QuizAttemptRow(a.getUser().getFullName(), a.getScore(), a.getPassed(),
                            a.getStatus() == null ? null : a.getStatus().name(), a.getSubmittedAt()))
                    .toList();
            quizzes.add(new ManualQuizStats(quiz.getId(), quiz.getTitle(), quiz.getPassingScore(),
                    quiz.getQuestions().size(), Boolean.TRUE.equals(quiz.getActive()), attempts.size(),
                    participants.size(), scored == 0 ? null : (int) Math.round(scoreSum / scored),
                    scored == 0 ? null : Math.round(100f * passed / scored), recent));
        }

        CourseInfo info = new CourseInfo(course.getId(), course.getTitle(),
                course.getCategoryLabel(), course.getCreatedAt(),
                course.getCreator() == null ? null : course.getCreator().getFullName(),
                analysisRepository.findByCourseId(courseId).isPresent());

        return new CourseInsights(info, summary, learners, aiQuiz, quizzes);
    }
}
