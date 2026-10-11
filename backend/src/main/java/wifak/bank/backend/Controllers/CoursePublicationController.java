package wifak.bank.backend.Controllers;

import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;
import wifak.bank.backend.Services.CoursePublicationService;
import wifak.bank.backend.Services.CoursePublicationService.PublicationStatus;
import wifak.bank.backend.Services.CoursePublicationService.PublishedCourse;
import wifak.bank.backend.Services.CoursePublicationService.ReviewRequest;
import wifak.bank.backend.Services.CoursePublicationService.Submission;

import java.util.List;

/**
 * Publication des cours avec validation par un administrateur.
 *
 * GET  /api/courses/published                        -> catalogue du frontoffice (cours publiés)
 * GET  /api/courses/{id}/publication                 -> statut de publication d'un cours
 * POST /api/courses/{id}/publication/submit          -> le formateur demande la publication
 * POST /api/courses/{id}/publication/review          -> l'admin décide {decision: APPROVE|CHANGES|REJECT, comment}
 * GET  /api/course-publications?status=PENDING_REVIEW -> soumissions (page « Validations »)
 */
@RestController
@PreAuthorize("isAuthenticated()")
public class CoursePublicationController {

    private final CoursePublicationService publicationService;

    public CoursePublicationController(CoursePublicationService publicationService) {
        this.publicationService = publicationService;
    }

    @GetMapping("/api/courses/published")
    public List<PublishedCourse> getPublishedCourses() {
        return publicationService.getPublishedCourses();
    }

    @GetMapping("/api/courses/{courseId}/publication")
    public PublicationStatus getStatus(@PathVariable Long courseId) {
        return publicationService.getStatus(courseId);
    }

    @PostMapping("/api/courses/{courseId}/publication/submit")
    public PublicationStatus submit(@PathVariable Long courseId) {
        return publicationService.submit(courseId);
    }

    @PostMapping("/api/courses/{courseId}/publication/review")
    public PublicationStatus review(@PathVariable Long courseId, @RequestBody ReviewRequest request) {
        return publicationService.review(courseId, request);
    }

    /** {courseId: statut} pour tous les cours. */
    @GetMapping("/api/course-publications/statuses")
    public java.util.Map<Long, String> getStatuses() {
        return publicationService.getStatuses();
    }

    @GetMapping("/api/course-publications")
    public List<Submission> getSubmissions(@RequestParam(required = false) String status) {
        return publicationService.getSubmissions(status);
    }
}
