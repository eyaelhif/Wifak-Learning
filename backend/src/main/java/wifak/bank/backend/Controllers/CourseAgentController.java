package wifak.bank.backend.Controllers;

import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.servlet.mvc.method.annotation.StreamingResponseBody;
import wifak.bank.backend.Services.CourseAgentService;

import java.util.Map;

/**
 * Agent conversationnel des cours (LangGraph, service IA) : panneau « Assistant IA » et onglet
 * assistant de chaque cours. Corps : {"message", "threadId", "courseId" (facultatif)}.
 */
@RestController
@RequestMapping("/api/course-ai/agent")
public class CourseAgentController {
    private final CourseAgentService service;

    public CourseAgentController(CourseAgentService service) {
        this.service = service;
    }

    /** Réponse en direct (NDJSON : un événement JSON par ligne). */
    @PostMapping("/stream")
    public ResponseEntity<StreamingResponseBody> stream(@RequestBody Map<String, Object> request) {
        return ResponseEntity.ok()
                .contentType(MediaType.parseMediaType("application/x-ndjson;charset=UTF-8"))
                .header("Cache-Control", "no-cache")
                .header("X-Accel-Buffering", "no")
                .body(service.stream(request));
    }
}
