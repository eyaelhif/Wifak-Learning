package wifak.bank.backend.Controllers;

import org.springframework.web.bind.annotation.*;
import wifak.bank.backend.Services.CourseReviewService;
import wifak.bank.backend.Services.CourseReviewService.ReviewRequest;
import wifak.bank.backend.Services.CourseReviewService.ReviewSummary;

/**
 * Avis des apprenants sur un cours (frontoffice).
 *
 * GET  /api/courses/{courseId}/reviews  -> moyenne, nombre d'avis, avis de
 *                                          l'utilisateur connecté, liste des avis
 * POST /api/courses/{courseId}/reviews  -> crée ou modifie l'avis de
 *                                          l'utilisateur connecté
 */
@RestController
@RequestMapping("/api/courses/{courseId}/reviews")
public class CourseReviewController {

    private final CourseReviewService reviewService;

    public CourseReviewController(CourseReviewService reviewService) {
        this.reviewService = reviewService;
    }

    @GetMapping
    public ReviewSummary getReviews(@PathVariable Long courseId) {
        return reviewService.getSummary(courseId);
    }

    @PostMapping
    public ReviewSummary submitReview(@PathVariable Long courseId, @RequestBody ReviewRequest request) {
        return reviewService.upsertMyReview(courseId, request);
    }
}
