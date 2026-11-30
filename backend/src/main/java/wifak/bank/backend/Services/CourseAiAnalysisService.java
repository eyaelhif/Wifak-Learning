package wifak.bank.backend.Services;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.ByteArrayResource;
import org.springframework.http.*;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;
import org.springframework.web.client.RestTemplate;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.servlet.mvc.method.annotation.StreamingResponseBody;
import org.springframework.web.util.UriComponentsBuilder;
import wifak.bank.backend.Dtos.CourseAi.CourseAiAnalysisResponseDTO;
import wifak.bank.backend.Repositories.CourseAiAnalysisRepository;
import wifak.bank.backend.entities.Course;
import wifak.bank.backend.entities.CourseAiAnalysis;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

@Service
@Transactional
public class CourseAiAnalysisService {
    private final CourseService courseService;
    private final CourseAiAnalysisRepository repository;
    private final ObjectMapper objectMapper;
    private final CoursePublicationService publicationService;
    private final RestTemplate restTemplate = new RestTemplate();

    @Value("${ocr.ai.service-url:http://127.0.0.1:8001/api/v1}")
    private String ocrAiServiceUrl;

    public CourseAiAnalysisService(CourseService courseService,
                                   CourseAiAnalysisRepository repository,
                                   ObjectMapper objectMapper,
                                   CoursePublicationService publicationService) {
        this.courseService = courseService;
        this.publicationService = publicationService;
        this.repository = repository;
        this.objectMapper = objectMapper;
    }

    public CourseAiAnalysisResponseDTO analyzeCourse(Long courseId, MultipartFile file, String username) {
        return analyzeCourse(courseId, file, username, null);
    }

    public CourseAiAnalysisResponseDTO analyzeCourse(Long courseId, MultipartFile file, String username, String jobId) {
        Course course = courseService.getCourseById(courseId);
        JsonNode analysis = callPythonAnalyze(courseId, course.getTitle(), file, username, jobId);

        CourseAiAnalysis entity = repository.findByCourseId(courseId).orElseGet(CourseAiAnalysis::new);
        entity.setCourse(course);
        entity.setPythonCourseId(text(analysis, "course_id"));
        entity.setStatus(text(analysis, "status", "COMPLETED"));
        entity.setTitle(text(analysis, "title"));
        entity.setLanguage(text(analysis, "language"));
        entity.setConfidence(number(analysis, "confidence"));
        entity.setShortSummary(text(analysis, "short_summary"));
        entity.setDetailedSummary(text(analysis, "detailed_summary"));
        entity.setAnalysisJson(analysis.toString());
        entity.setVectorIndexed(analysis.path("metadata").path("vector_indexed").asBoolean(false));

        CourseAiAnalysis saved = repository.save(entity);
        // Nouveau contenu : il doit être publié puis validé par un administrateur
        // avant d'être visible dans le frontoffice.
        publicationService.markAsDraftAfterNewAnalysis(course);
        return CourseAiAnalysisResponseDTO.fromEntity(saved, objectMapper);
    }

    /**
     * Diapositives corrigées par le tuteur dans le Studio : remplace le contenu
     * structuré (structured_content) de l'analyse, d'où le frontoffice construit
     * les diapositives de l'apprenant. Le cours repasse en brouillon et doit
     * être revalidé, comme après une nouvelle analyse.
     */
    public CourseAiAnalysisResponseDTO updateStructuredContent(Long courseId, JsonNode blocks) {
        if (blocks == null || !blocks.isArray()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Le contenu des diapositives est invalide.");
        }
        Course course = courseService.assertCanEditCourse(courseId);
        CourseAiAnalysis entity = repository.findByCourseId(courseId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Aucune analyse IA pour ce cours."));
        ObjectNode root;
        try {
            JsonNode parsed = objectMapper.readTree(entity.getAnalysisJson());
            root = parsed instanceof ObjectNode node ? node : objectMapper.createObjectNode();
        } catch (IOException e) {
            throw new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR, "Analyse enregistrée illisible.");
        }
        root.set("structured_content", blocks);
        entity.setAnalysisJson(root.toString());
        CourseAiAnalysis saved = repository.save(entity);
        publicationService.markAsDraftAfterNewAnalysis(course);
        return CourseAiAnalysisResponseDTO.fromEntity(saved, objectMapper);
    }

    /**
     * Progression d'une analyse, lue auprès du service Python. Si le service
     * ne répond pas (il est occupé ou pas encore joignable), on renvoie un état
     * « inconnu » plutôt qu'une erreur : le backoffice réessaie simplement.
     */
    @Transactional(readOnly = true)
    public JsonNode getProgress(String jobId) {
        if (jobId == null || !jobId.matches("[A-Za-z0-9_-]{6,64}")) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Identifiant d'analyse invalide.");
        }
        try {
            return restTemplate.getForObject(ocrAiServiceUrl + "/courses/progress/" + jobId, JsonNode.class);
        } catch (Exception ex) {
            return objectMapper.createObjectNode()
                    .put("job_id", jobId)
                    .put("status", "UNKNOWN")
                    .put("message", "Progression momentanément indisponible");
        }
    }

    @Transactional(readOnly = true)
    public CourseAiAnalysisResponseDTO getAnalysis(Long courseId) {
        CourseAiAnalysis analysis = repository.findByCourseId(courseId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Aucune analyse IA pour ce cours."));
        return CourseAiAnalysisResponseDTO.fromEntity(analysis, objectMapper);
    }

    @Transactional(readOnly = true)
    public JsonNode search(Long courseId, String query, int topK) {
        CourseAiAnalysis analysis = repository.findByCourseId(courseId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Aucune analyse IA pour ce cours."));
        String url = UriComponentsBuilder.fromHttpUrl(ocrAiServiceUrl)
                .path("/courses/{pythonCourseId}/search")
                .queryParam("query", query)
                .queryParam("top_k", topK)
                .buildAndExpand(analysis.getPythonCourseId())
                .toUriString();
        return restTemplate.getForObject(url, JsonNode.class);
    }

    @Transactional(readOnly = true)
    public JsonNode ask(Long courseId, Map<String, Object> request) {
        CourseAiAnalysis analysis = repository.findByCourseId(courseId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Aucune analyse IA pour ce cours."));
        String url = ocrAiServiceUrl + "/courses/" + analysis.getPythonCourseId() + "/ask";
        return restTemplate.postForObject(url, request, JsonNode.class);
    }

    /**
     * Assistant du catalogue (frontoffice) : une question sur TOUS les cours publiés.
     * Le backend fournit la liste des cours autorisés (PUBLISHED, avec une analyse IA) ;
     * le service Python choisit le cours le plus pertinent et y répond avec le chatbot vérifié.
     */
    @Transactional(readOnly = true)
    public JsonNode askAll(Map<String, Object> request) {
        Map<String, Object> body = askAllBody(request);
        try {
            return restTemplate.postForObject(ocrAiServiceUrl + "/courses/ask-all", body, JsonNode.class);
        } catch (Exception ex) {
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY,
                    "L'assistant IA est indisponible pour le moment.", ex);
        }
    }

    /**
     * Assistant du catalogue, réponse EN DIRECT : le flux NDJSON du service Python (une ligne JSON
     * par événement : ligne en cours d'écriture, ligne vérifiée, réponse finale…) est relayé tel
     * quel au frontoffice, au fur et à mesure.
     */
    @Transactional(readOnly = true)
    public StreamingResponseBody streamAskAll(Map<String, Object> request) {
        Map<String, Object> body = askAllBody(request);
        return out -> relayStream("/courses/ask-all/stream", body, out);
    }

    /** Assistant d'un cours, réponse en direct (même principe que streamAskAll). */
    @Transactional(readOnly = true)
    public StreamingResponseBody streamAsk(Long courseId, Map<String, Object> request) {
        CourseAiAnalysis analysis = repository.findByCourseId(courseId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Aucune analyse IA pour ce cours."));
        String path = "/courses/" + analysis.getPythonCourseId() + "/ask/stream";
        Map<String, Object> body = new LinkedHashMap<>(request == null ? Map.of() : request);
        return out -> relayStream(path, body, out);
    }

    /** Relaie le flux du service Python vers le navigateur, morceau par morceau. */
    private void relayStream(String path, Map<String, Object> body, OutputStream out) throws IOException {
        try {
            byte[] json = objectMapper.writeValueAsBytes(body);
            restTemplate.execute(ocrAiServiceUrl + path, HttpMethod.POST,
                    req -> {
                        req.getHeaders().setContentType(MediaType.APPLICATION_JSON);
                        req.getBody().write(json);
                    },
                    res -> {
                        try (InputStream in = res.getBody()) {
                            byte[] buffer = new byte[2048];
                            int n;
                            while ((n = in.read(buffer)) != -1) {
                                out.write(buffer, 0, n);
                                out.flush();   // envoyé tout de suite au navigateur
                            }
                        }
                        return null;
                    });
        } catch (Exception ex) {
            // service Python injoignable (ou navigateur fermé) : événement d'erreur, si possible
            try {
                String error = objectMapper.writeValueAsString(Map.of(
                        "type", "error", "message", "L'assistant IA est indisponible pour le moment."));
                out.write((error + "\n").getBytes(StandardCharsets.UTF_8));
                out.flush();
            } catch (IOException ignored) {
                // la connexion avec le navigateur est déjà fermée
            }
        }
    }

    /** Question + liste des cours publiés interrogeables (corps envoyé au service Python). */
    private Map<String, Object> askAllBody(Map<String, Object> request) {
        Object raw = request == null ? null : request.get("question");
        String question = raw == null ? "" : raw.toString().trim();
        if (question.length() < 3 || question.length() > 1000) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,
                    "La question doit contenir entre 3 et 1000 caractères.");
        }
        List<Map<String, Object>> courses = new ArrayList<>();
        for (Object[] row : repository.findPublishedForAssistant()) {
            String pythonCourseId = (String) row[0];
            String contentType = (String) row[3];
            if (pythonCourseId == null || pythonCourseId.isBlank() || "VIDEO".equals(contentType)) {
                continue; // un cours vidéo n'a pas de texte analysé à interroger
            }
            Map<String, Object> ref = new LinkedHashMap<>();
            ref.put("python_course_id", pythonCourseId);
            ref.put("course_id", row[1]);
            ref.put("title", row[2]);
            courses.add(ref);
        }
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("question", question);
        body.put("courses", courses);
        return body;
    }

    private JsonNode callPythonAnalyze(Long courseId, String courseTitle, MultipartFile file, String username, String jobId) {
        try {
            HttpHeaders headers = new HttpHeaders();
            headers.setContentType(MediaType.MULTIPART_FORM_DATA);
            HttpHeaders fileHeaders = new HttpHeaders();
            fileHeaders.setContentType(resolveFileContentType(file));
            ByteArrayResource fileResource = new ByteArrayResource(file.getBytes()) {
                @Override
                public String getFilename() {
                    return file.getOriginalFilename();
                }
            };
            MultiValueMap<String, Object> body = new LinkedMultiValueMap<>();
            body.add("file", new HttpEntity<>(fileResource, fileHeaders));
            body.add("source_course_id", String.valueOf(courseId));
            body.add("created_by", username == null ? "backoffice" : username);
            // Titre saisi par le créateur : il prime sur la ligne détectée dans le PDF.
            if (courseTitle != null && !courseTitle.isBlank()) {
                body.add("course_title", courseTitle.trim());
            }
            if (jobId != null && jobId.matches("[A-Za-z0-9_-]{6,64}")) {
                body.add("job_id", jobId);
            }
            ResponseEntity<String> response = restTemplate.exchange(
                    ocrAiServiceUrl + "/courses/analyze",
                    HttpMethod.POST,
                    new HttpEntity<>(body, headers),
                    String.class
            );
            return objectMapper.readTree(response.getBody());
        } catch (IOException ex) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Impossible de lire le fichier envoyé.", ex);
        } catch (Exception ex) {
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "Le service d'analyse IA est indisponible : " + ex.getMessage(), ex);
        }
    }

    private MediaType resolveFileContentType(MultipartFile file) {
        String contentType = file.getContentType();
        if (contentType != null && !contentType.isBlank() && !MediaType.APPLICATION_OCTET_STREAM_VALUE.equals(contentType)) {
            return MediaType.parseMediaType(contentType);
        }

        String filename = file.getOriginalFilename();
        String lowerFilename = filename == null ? "" : filename.toLowerCase();

        if (lowerFilename.endsWith(".pdf")) {
            return MediaType.APPLICATION_PDF;
        }
        if (lowerFilename.endsWith(".jpg") || lowerFilename.endsWith(".jpeg")) {
            return MediaType.IMAGE_JPEG;
        }
        if (lowerFilename.endsWith(".png")) {
            return MediaType.IMAGE_PNG;
        }

        return MediaType.APPLICATION_OCTET_STREAM;
    }

    private String text(JsonNode node, String field) {
        return text(node, field, null);
    }

    private String text(JsonNode node, String field, String fallback) {
        JsonNode value = node.path(field);
        return value.isMissingNode() || value.isNull() ? fallback : value.asText();
    }

    private Double number(JsonNode node, String field) {
        JsonNode value = node.path(field);
        return value.isNumber() ? value.asDouble() : null;
    }
}
