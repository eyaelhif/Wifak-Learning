package wifak.bank.backend.Controllers;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import wifak.bank.backend.Services.CourseContentService;

/**
 * GET /api/courses/{courseId}/content : chapitres, leçons et images d'un cours
 * rédigé dans le studio (« cours vide »), pour le lecteur du frontoffice.
 */
@RestController
@RequestMapping("/api/courses/{courseId}/content")
public class CourseContentController {

    private final CourseContentService contentService;

    public CourseContentController(CourseContentService contentService) {
        this.contentService = contentService;
    }

    @GetMapping
    public CourseContentService.CourseContent content(@PathVariable Long courseId) {
        return contentService.content(courseId);
    }
}
