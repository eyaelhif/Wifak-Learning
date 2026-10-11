package wifak.bank.backend.Controllers;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import wifak.bank.backend.Services.CourseReviewService;
import wifak.bank.backend.Services.CourseReviewService.CourseRating;

import java.util.List;

/**
 * Notes moyennes des cours, calculées à partir des avis des apprenants.
 *
 * GET /api/course-ratings            -> [{courseId, average, count}, ...] pour tous les cours
 * GET /api/course-ratings/{courseId} -> {courseId, average, count}
 */
@RestController
@RequestMapping("/api/course-ratings")
public class CourseRatingController {

    private final CourseReviewService reviewService;

    public CourseRatingController(CourseReviewService reviewService) {
        this.reviewService = reviewService;
    }

    @GetMapping
    public List<CourseRating> getAllRatings() {
        return reviewService.getAllRatings();
    }

    @GetMapping("/{courseId}")
    public CourseRating getRating(@PathVariable Long courseId) {
        return reviewService.getRating(courseId);
    }
}
