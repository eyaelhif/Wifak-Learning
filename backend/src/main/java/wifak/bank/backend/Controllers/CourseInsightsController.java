package wifak.bank.backend.Controllers;

import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import wifak.bank.backend.Services.CourseInsightsService;
import wifak.bank.backend.Services.CourseInsightsService.CourseInsights;

/**
 * Détails d'un cours pour le backoffice (bouton « Détails » de la liste des
 * cours) : apprenants, progression, notes et quiz.
 */
@RestController
@RequestMapping("/api/courses/{courseId}/insights")
public class CourseInsightsController {

    private final CourseInsightsService insightsService;

    public CourseInsightsController(CourseInsightsService insightsService) {
        this.insightsService = insightsService;
    }

    @GetMapping
    @PreAuthorize("hasAnyAuthority('ADMIN', 'MANAGE_USERS', 'VIEW_STATISTICS', 'VIEW_COURSES', 'EDIT_COURSE', 'VALIDATE_CONTENT', 'GENERATE_AI_CONTENT')")
    public CourseInsights getInsights(@PathVariable Long courseId) {
        return insightsService.getInsights(courseId);
    }
}
