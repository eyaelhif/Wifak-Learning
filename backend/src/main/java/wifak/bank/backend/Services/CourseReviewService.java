package wifak.bank.backend.Services;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import wifak.bank.backend.Repositories.CourseRepository;
import wifak.bank.backend.Repositories.CourseReviewRepository;
import wifak.bank.backend.entities.Course;
import wifak.bank.backend.entities.CourseReview;
import wifak.bank.backend.entities.User;

import java.time.LocalDateTime;
import java.util.List;

/**
 * Avis des apprenants sur un cours.
 *
 * La note d'un cours n'est plus saisie dans le backoffice : Course.stars est
 * désormais la MOYENNE des avis laissés par les apprenants, recalculée à
 * chaque nouvel avis ou modification.
 */
@Service
@Transactional
public class CourseReviewService {

    /** Un avis tel qu'il est renvoyé au frontoffice. */
    public record ReviewView(Long id, Long userId, String userFullName, Integer rating,
                             String comment, LocalDateTime createdAt, LocalDateTime updatedAt) {
        static ReviewView of(CourseReview r) {
            User u = r.getUser();
            return new ReviewView(r.getId(), u.getId(), u.getFullName(), r.getRating(),
                    r.getComment(), r.getCreatedAt(), r.getUpdatedAt());
        }
    }

    /** Résumé des avis d'un cours, avec l'avis de l'utilisateur connecté s'il existe. */
    public record ReviewSummary(Long courseId, double average, long count,
                                ReviewView myReview, List<ReviewView> reviews) {}

    /** Corps de la requête POST : note de 1 à 5 + commentaire facultatif. */
    public record ReviewRequest(Integer rating, String comment) {}

    /** Note moyenne d'un cours (affichée sur les cartes et listes de cours). */
    public record CourseRating(Long courseId, double average, long count) {}

    private final CourseReviewRepository reviewRepository;
    private final CourseRepository courseRepository;
    private final CurrentUserService currentUserService;
    private final PointsService pointsService;

    public CourseReviewService(CourseReviewRepository reviewRepository,
                               CourseRepository courseRepository,
                               CurrentUserService currentUserService,
                               PointsService pointsService) {
        this.reviewRepository = reviewRepository;
        this.courseRepository = courseRepository;
        this.currentUserService = currentUserService;
        this.pointsService = pointsService;
    }

    @Transactional(readOnly = true)
    public ReviewSummary getSummary(Long courseId) {
        ensureCourseExists(courseId);
        User me = currentUserService.getCurrentUser();
        List<ReviewView> reviews = reviewRepository.findByCourseIdOrderByUpdatedAtDesc(courseId)
                .stream().map(ReviewView::of).toList();
        ReviewView mine = reviews.stream()
                .filter(r -> r.userId().equals(me.getId()))
                .findFirst().orElse(null);
        Double avg = reviewRepository.averageRating(courseId);
        return new ReviewSummary(courseId, round1(avg), reviews.size(), mine, reviews);
    }

    /** Crée l'avis de l'utilisateur connecté, ou le met à jour s'il en a déjà un. */
    public ReviewSummary upsertMyReview(Long courseId, ReviewRequest request) {
        if (request == null || request.rating() == null || request.rating() < 1 || request.rating() > 5) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "La note doit être comprise entre 1 et 5.");
        }
        String comment = request.comment() == null ? null : request.comment().trim();
        if (comment != null && comment.length() > 1000) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Le commentaire ne doit pas dépasser 1000 caractères.");
        }
        if (comment != null && comment.isEmpty()) {
            comment = null;
        }

        Course course = ensureCourseExists(courseId);
        User me = currentUserService.getCurrentUser();

        CourseReview review = reviewRepository.findByCourseIdAndUserId(courseId, me.getId())
                .orElseGet(() -> {
                    CourseReview r = new CourseReview();
                    r.setCourse(course);
                    r.setUser(me);
                    return r;
                });
        boolean firstReview = review.getId() == null;
        review.setRating(request.rating());
        review.setComment(comment);
        reviewRepository.saveAndFlush(review);
        if (firstReview) {
            pointsService.award(me, "REVIEW_POSTED", PointsService.REVIEW_POSTED,
                    "Avis laissé sur « " + course.getTitle() + " »", courseId, "REVIEW_POSTED:" + courseId);
        }

        // La note affichée du cours = moyenne des avis des apprenants.
        course.setStars(round1(reviewRepository.averageRating(courseId)));
        courseRepository.save(course);

        return getSummary(courseId);
    }

    /**
     * Note moyenne de chaque cours, calculée directement à partir des avis :
     * un cours sans avis apparaît avec une moyenne de 0 et 0 avis.
     */
    @Transactional(readOnly = true)
    public List<CourseRating> getAllRatings() {
        java.util.Map<Long, CourseRating> byCourse = new java.util.HashMap<>();
        for (Object[] row : reviewRepository.ratingStatsByCourse()) {
            Long courseId = ((Number) row[0]).longValue();
            double avg = row[1] == null ? 0.0 : ((Number) row[1]).doubleValue();
            long count = row[2] == null ? 0L : ((Number) row[2]).longValue();
            byCourse.put(courseId, new CourseRating(courseId, round1(avg), count));
        }
        return courseRepository.findAll().stream()
                .map(c -> byCourse.getOrDefault(c.getId(), new CourseRating(c.getId(), 0.0, 0L)))
                .toList();
    }

    @Transactional(readOnly = true)
    public CourseRating getRating(Long courseId) {
        ensureCourseExists(courseId);
        return new CourseRating(courseId, round1(reviewRepository.averageRating(courseId)),
                reviewRepository.countByCourseId(courseId));
    }

    /** Note donnée par l'utilisateur connecté à chacun des cours qu'il a notés. */
    @Transactional(readOnly = true)
    public java.util.Map<Long, Integer> getMyRatings() {
        User me = currentUserService.getCurrentUser();
        java.util.Map<Long, Integer> result = new java.util.HashMap<>();
        for (CourseReview r : reviewRepository.findByUserId(me.getId())) {
            result.put(r.getCourse().getId(), r.getRating());
        }
        return result;
    }

    private Course ensureCourseExists(Long courseId) {
        return courseRepository.findById(courseId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Cours introuvable."));
    }

    private static double round1(Double value) {
        if (value == null) {
            return 0.0;
        }
        return Math.round(value * 10.0) / 10.0;
    }
}
