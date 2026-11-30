package wifak.bank.backend.Controllers;

import com.fasterxml.jackson.databind.JsonNode;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.servlet.mvc.method.annotation.StreamingResponseBody;
import wifak.bank.backend.Dtos.CourseAi.CourseAiAnalysisResponseDTO;
import wifak.bank.backend.Services.CourseAiAnalysisService;

import java.security.Principal;
import java.util.Map;

@RestController
@RequestMapping("/api/course-ai")
public class CourseAiAnalysisController {
    private final CourseAiAnalysisService service;

    public CourseAiAnalysisController(CourseAiAnalysisService service) {
        this.service = service;
    }

    @PostMapping(value = "/course/{courseId}/analyze", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public CourseAiAnalysisResponseDTO analyzeCourse(@PathVariable Long courseId,
                                                     @RequestPart("file") MultipartFile file,
                                                     @RequestParam(value = "jobId", required = false) String jobId,
                                                     Principal principal) {
        return service.analyzeCourse(courseId, file, principal == null ? null : principal.getName(), jobId);
    }

    /** Progression d'une analyse en cours (étape, %, page, temps restant estimé). */
    @GetMapping("/progress/{jobId}")
    public JsonNode getProgress(@PathVariable String jobId) {
        return service.getProgress(jobId);
    }

    /** Diapositives corrigées par le tuteur dans le Studio. */
    @PutMapping("/course/{courseId}/structured-content")
    public CourseAiAnalysisResponseDTO updateStructuredContent(@PathVariable Long courseId,
                                                               @RequestBody com.fasterxml.jackson.databind.JsonNode blocks) {
        return service.updateStructuredContent(courseId, blocks);
    }

    @GetMapping("/course/{courseId}")
    public CourseAiAnalysisResponseDTO getAnalysis(@PathVariable Long courseId) {
        return service.getAnalysis(courseId);
    }

    @GetMapping("/course/{courseId}/search")
    public JsonNode search(@PathVariable Long courseId,
                           @RequestParam String query,
                           @RequestParam(defaultValue = "5") int topK) {
        return service.search(courseId, query, topK);
    }

    /** Assistant du catalogue : question sur l'ensemble des cours publiés. */
    @PostMapping("/ask-all")
    public JsonNode askAll(@RequestBody Map<String, Object> request) {
        return service.askAll(request);
    }

    /** Assistant du catalogue, réponse en direct (NDJSON : un événement JSON par ligne). */
    @PostMapping("/ask-all/stream")
    public ResponseEntity<StreamingResponseBody> askAllStream(@RequestBody Map<String, Object> request) {
        return ndjson(service.streamAskAll(request));
    }

    /** Assistant d'un cours, réponse en direct. */
    @PostMapping("/course/{courseId}/ask/stream")
    public ResponseEntity<StreamingResponseBody> askStream(@PathVariable Long courseId,
                                                           @RequestBody Map<String, Object> request) {
        return ndjson(service.streamAsk(courseId, request));
    }

    private static ResponseEntity<StreamingResponseBody> ndjson(StreamingResponseBody body) {
        return ResponseEntity.ok()
                .contentType(MediaType.parseMediaType("application/x-ndjson;charset=UTF-8"))
                .header("Cache-Control", "no-cache")
                .header("X-Accel-Buffering", "no")
                .body(body);
    }

    @PostMapping("/course/{courseId}/ask")
    public JsonNode ask(@PathVariable Long courseId, @RequestBody Map<String, Object> request) {
        return service.ask(courseId, request);
    }
}
