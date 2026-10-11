package wifak.bank.backend.Controllers;

import org.springframework.http.ContentDisposition;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import wifak.bank.backend.Services.CourseReportService;

import java.nio.charset.StandardCharsets;

/**
 * Rapport PDF d'un cours pour le département RH.
 *
 * GET /api/courses/{courseId}/report.pdf
 * (administrateur, auteur du cours, ou permission MANAGE_USERS /
 * VIEW_STATISTICS / VALIDATE_CONTENT — vérifié dans CourseReportService)
 */
@RestController
@RequestMapping("/api/courses/{courseId}")
public class CourseReportController {

    private final CourseReportService reportService;

    public CourseReportController(CourseReportService reportService) {
        this.reportService = reportService;
    }

    @GetMapping(value = "/report.pdf", produces = MediaType.APPLICATION_PDF_VALUE)
    @PreAuthorize("isAuthenticated()")
    public ResponseEntity<byte[]> report(@PathVariable Long courseId) {
        byte[] pdf = reportService.buildReport(courseId);
        return ResponseEntity.ok()
                .contentType(MediaType.APPLICATION_PDF)
                .header(HttpHeaders.CONTENT_DISPOSITION, ContentDisposition.attachment()
                        .filename("rapport-cours-" + courseId + ".pdf", StandardCharsets.UTF_8).build().toString())
                .body(pdf);
    }
}
