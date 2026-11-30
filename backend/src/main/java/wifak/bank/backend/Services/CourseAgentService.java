package wifak.bank.backend.Services;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestTemplate;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.servlet.mvc.method.annotation.StreamingResponseBody;
import wifak.bank.backend.Repositories.CourseAiAnalysisRepository;
import wifak.bank.backend.entities.CourseAiAnalysis;
import wifak.bank.backend.entities.User;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Agent conversationnel des cours (service IA Python, LangGraph).
 *
 * Le backend prépare tout ce que l'agent a le droit de connaître, puis relaie sa réponse en direct :
 *  - les cours PUBLIÉS interrogeables (ou seulement le cours ouvert, pour l'assistant d'un cours) ;
 *  - l'apprenant connecté et SA progression (jamais celle d'un autre : elle est lue ici, à partir du
 *    jeton JWT, et non envoyée par le navigateur) ;
 *  - l'identifiant de la conversation, préfixé par l'identifiant de l'utilisateur, pour que la
 *    mémoire de l'agent ne soit partagée avec personne d'autre.
 */
@Service
public class CourseAgentService {
    private final CourseAiAnalysisRepository analysisRepository;
    private final LearningProgressService learningProgressService;
    private final CurrentUserService currentUserService;
    private final ObjectMapper objectMapper;
    private final RestTemplate restTemplate = new RestTemplate();

    @Value("${ocr.ai.service-url:http://127.0.0.1:8001/api/v1}")
    private String ocrAiServiceUrl;

    public CourseAgentService(CourseAiAnalysisRepository analysisRepository,
                              LearningProgressService learningProgressService,
                              CurrentUserService currentUserService,
                              ObjectMapper objectMapper) {
        this.analysisRepository = analysisRepository;
        this.learningProgressService = learningProgressService;
        this.currentUserService = currentUserService;
        this.objectMapper = objectMapper;
    }

    /** Réponse de l'agent en direct (NDJSON relayé depuis le service Python). */
    public StreamingResponseBody stream(Map<String, Object> request) {
        Map<String, Object> body = agentRequest(request);
        return out -> relay("/agent/chat/stream", body, out);
    }

    /** Corps envoyé au service Python. */
    private Map<String, Object> agentRequest(Map<String, Object> request) {
        String message = text(request, "message");
        if (message.length() < 2 || message.length() > 1000) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,
                    "La question doit contenir entre 2 et 1000 caractères.");
        }
        String threadId = text(request, "threadId");
        if (!threadId.matches("[A-Za-z0-9_-]{6,64}")) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Identifiant de conversation invalide.");
        }

        // Cours publiés interrogeables (sans le JSON complet des analyses)
        List<Map<String, Object>> courses = new ArrayList<>();
        Map<Long, String> pythonIds = new HashMap<>();
        Map<Long, String> titles = new HashMap<>();
        for (Object[] row : analysisRepository.findPublishedForAssistant()) {
            String pythonCourseId = (String) row[0];
            Long courseId = (Long) row[1];
            if (pythonCourseId == null || pythonCourseId.isBlank()) {
                continue;
            }
            pythonIds.put(courseId, pythonCourseId);
            titles.put(courseId, (String) row[2]);
            if ("VIDEO".equals(row[3])) {
                continue; // un cours vidéo n'a pas de texte analysé à interroger
            }
            courses.add(courseRef(pythonCourseId, courseId, (String) row[2]));
        }

        // Assistant d'un cours : la recherche se limite à ce cours
        Map<String, Object> scope = null;
        Long scopeId = number(request.get("courseId"));
        if (scopeId != null) {
            CourseAiAnalysis analysis = analysisRepository.findByCourseId(scopeId)
                    .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Aucune analyse IA pour ce cours."));
            // titre du cours publié ; aperçu d'un cours pas encore publié : titre de l'analyse
            scope = courseRef(analysis.getPythonCourseId(), scopeId, titles.getOrDefault(scopeId, analysis.getTitle()));
        }

        // Apprenant connecté et sa progression (anonyme : l'agent ne répond pas sur la progression)
        Map<String, Object> user = new LinkedHashMap<>();
        String owner = "anonyme";
        try {
            User me = currentUserService.getCurrentUser();
            owner = "u" + me.getId();
            user.put("identified", true);
            user.put("name", me.getFullName());
            List<Map<String, Object>> progress = new ArrayList<>();
            for (LearningProgressService.CourseProgress p : learningProgressService.getMyProgress()) {
                Map<String, Object> item = new LinkedHashMap<>();
                item.put("course_id", p.courseId());
                item.put("python_course_id", pythonIds.get(p.courseId()));
                item.put("title", p.courseTitle());
                item.put("progress", p.progress());
                item.put("completed", p.completed());
                item.put("quiz_total", p.quizTotal());
                item.put("quiz_answered", p.quizAnswered());
                item.put("quiz_correct", p.quizCorrect());
                item.put("quiz_answers", p.quizAnswers());
                item.put("time_spent_seconds", p.timeSpentSeconds());
                item.put("last_accessed", p.lastAccessedAt() == null ? null : p.lastAccessedAt().toString());
                progress.add(item);
            }
            user.put("progress", progress);
        } catch (Exception ex) {
            user.put("identified", false); // pas connecté (ou jeton expiré)
        }

        Map<String, Object> body = new LinkedHashMap<>();
        body.put("message", message);
        body.put("thread_id", owner + "-" + threadId);
        body.put("courses", courses);
        body.put("scope_course", scope);
        body.put("user", user);
        return body;
    }

    private static Map<String, Object> courseRef(String pythonCourseId, Long courseId, String title) {
        Map<String, Object> ref = new LinkedHashMap<>();
        ref.put("python_course_id", pythonCourseId);
        ref.put("course_id", courseId);
        ref.put("title", title);
        return ref;
    }

    /** Relaie le flux du service Python vers le navigateur, morceau par morceau. */
    private void relay(String path, Map<String, Object> body, OutputStream out) throws IOException {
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

    private static String text(Map<String, Object> request, String key) {
        Object value = request == null ? null : request.get(key);
        return value == null ? "" : value.toString().trim();
    }

    private static Long number(Object value) {
        if (value == null || value.toString().isBlank()) {
            return null;
        }
        try {
            return Long.valueOf(value.toString().trim());
        } catch (NumberFormatException ex) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Identifiant de cours invalide.");
        }
    }
}
