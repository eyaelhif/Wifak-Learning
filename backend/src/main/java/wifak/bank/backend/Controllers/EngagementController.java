package wifak.bank.backend.Controllers;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.client.HttpStatusCodeException;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestTemplate;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.util.UriComponentsBuilder;
import wifak.bank.backend.Repositories.CourseRepository;
import wifak.bank.backend.Repositories.UserRepository;
import wifak.bank.backend.entities.Course;
import wifak.bank.backend.entities.User;

import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

/**
 * Engagement des apprenants (page « Engagement » du backoffice).
 *
 * Relaie les routes du service Python (app/api/v1/routes/engagement.py), qui lit les résultats
 * déjà calculés par app.engagement.train_engagement, et ajoute les NOMS : le service Python ne
 * connaît que des identifiants. Chaque objet JSON qui contient « user_id » reçoit « user_name »,
 * chaque objet qui contient « course_id » reçoit « course_title ».
 *
 * GET  /api/engagement/summary                       source, date, modèles, seuils
 * GET  /api/engagement/courses                       cours qui ont des séances
 * GET  /api/engagement/courses/{id}                  carte des diapositives + profils du cours
 * GET  /api/engagement/courses/{id}/sessions         séances du cours (concentration, profil)
 * GET  /api/engagement/sessions/{sessionId}/attention frise d'attention d'une séance
 * GET  /api/engagement/users/{id}                    séances d'un apprenant
 * GET  /api/engagement/users/{id}/profil             profil V2 d'un apprenant (statut, confiance, trajectoire)
 * GET  /api/engagement/profiles                      profils V2 (preuves, sources, apprenants)
 * GET  /api/engagement/authenticity?courseId=        indice d'authenticité des formations terminées
 * GET  /api/engagement/authenticity/evaluation       évaluation de l'indice sur simulation
 * POST /api/engagement/train?source=mysql            relance le calcul (arrière-plan)
 *
 * Réservé aux administrateurs et aux personnes qui voient les statistiques.
 */
@RestController
@RequestMapping("/api/engagement")
@PreAuthorize("hasAnyAuthority('ADMIN', 'MANAGE_USERS', 'VIEW_STATISTICS')")
public class EngagementController {

    /** Apprenants du jeu de test étiqueté (demo_dataset.py) : 900001, 900002… */
    private static final long DEMO_USER_START = 900_001L;

    private final UserRepository userRepository;
    private final CourseRepository courseRepository;
    private final ObjectMapper objectMapper;
    private final RestTemplate restTemplate = new RestTemplate();

    @Value("${ocr.ai.service-url:http://127.0.0.1:8001/api/v1}")
    private String aiServiceUrl;

    public EngagementController(UserRepository userRepository, CourseRepository courseRepository,
                                ObjectMapper objectMapper) {
        this.userRepository = userRepository;
        this.courseRepository = courseRepository;
        this.objectMapper = objectMapper;
    }

    @GetMapping("/summary")
    public JsonNode summary() {
        return get("/engagement/summary", null);
    }

    @GetMapping("/courses")
    public JsonNode courses() {
        return withNames(get("/engagement/courses", null));
    }

    @GetMapping("/courses/{id}")
    public JsonNode course(@PathVariable Long id) {
        return withNames(get("/engagement/courses/" + id, null));
    }

    @GetMapping("/courses/{id}/sessions")
    public JsonNode courseSessions(@PathVariable Long id) {
        return withNames(get("/engagement/courses/" + id + "/sessions", null));
    }

    @GetMapping("/sessions/{sessionId}/attention")
    public JsonNode sessionAttention(@PathVariable String sessionId) {
        if (!sessionId.matches("[A-Za-z0-9_-]{1,60}")) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Identifiant de séance invalide.");
        }
        return withNames(get("/engagement/sessions/" + sessionId + "/attention", null));
    }

    @GetMapping("/users/{id}")
    public JsonNode user(@PathVariable Long id) {
        return withNames(get("/engagement/users/" + id, null));
    }

    /** Profil V2 d'un apprenant : statut (confirmé / provisoire / ambigu), confiance, trajectoire. */
    @GetMapping("/users/{id}/profil")
    public JsonNode userProfile(@PathVariable Long id) {
        return withNames(get("/engagement/users/" + id + "/profil", null));
    }

    /** Profils V2 : preuves chiffrées, composition par source de données, liste des apprenants. */
    @GetMapping("/profiles")
    public JsonNode profiles() {
        return withNames(get("/engagement/profiles", null));
    }


    /** Indice d'authenticité des formations terminées (cours facultatif). */
    @GetMapping("/authenticity")
    public JsonNode authenticity(@RequestParam(required = false) Long courseId) {
        Map<String, Object> query = new HashMap<>();
        if (courseId != null) {
            query.put("course_id", courseId);
        }
        return withNames(get("/engagement/authenticity", query));
    }

    /** Évaluation de l'indice d'authenticité sur simulation (PR AUC, rappel, précision...). */
    @GetMapping("/authenticity/evaluation")
    public JsonNode authenticityEvaluation() {
        return get("/engagement/authenticity/evaluation", null);
    }

    /** Recalcule l'indice d'authenticité sur les données de la plateforme. */
    @PostMapping("/authenticity/train")
    public JsonNode authenticityTrain() {
        String url = UriComponentsBuilder.fromHttpUrl(aiServiceUrl + "/engagement/authenticity/train")
                .queryParam("source", "mysql").toUriString();
        try {
            return restTemplate.postForObject(url, null, JsonNode.class);
        } catch (HttpStatusCodeException ex) {
            throw relayError(ex);
        } catch (ResourceAccessException ex) {
            throw unavailable();
        }
    }

    @PostMapping("/train")
    public JsonNode train(@RequestParam(defaultValue = "mysql") String source) {
        if (!source.equals("mysql") && !source.equals("simulation")) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Source inconnue (mysql ou simulation).");
        }
        String url = UriComponentsBuilder.fromHttpUrl(aiServiceUrl + "/engagement/train")
                .queryParam("source", source).toUriString();
        try {
            return restTemplate.postForObject(url, null, JsonNode.class);
        } catch (HttpStatusCodeException ex) {
            throw relayError(ex);
        } catch (ResourceAccessException ex) {
            throw unavailable();
        }
    }

    // ── interne ────────────────────────────────────────────────────────────────

    private JsonNode get(String path, Map<String, Object> query) {
        UriComponentsBuilder b = UriComponentsBuilder.fromHttpUrl(aiServiceUrl + path);
        if (query != null) {
            query.forEach((name, value) -> b.queryParam(name, value));
        }
        try {
            return restTemplate.getForObject(b.toUriString(), JsonNode.class);
        } catch (HttpStatusCodeException ex) {
            throw relayError(ex);
        } catch (ResourceAccessException ex) {
            throw unavailable();
        }
    }

    /** Erreur du service Python : même code HTTP, avec son message (« detail »). */
    private ResponseStatusException relayError(HttpStatusCodeException ex) {
        String message = "Erreur du service d'analyse.";
        try {
            JsonNode body = objectMapper.readTree(ex.getResponseBodyAsString());
            if (body.hasNonNull("detail") && body.get("detail").isTextual()) {
                message = body.get("detail").asText();
            }
        } catch (Exception ignored) {
            // corps non JSON : message générique
        }
        HttpStatus status = HttpStatus.resolve(ex.getStatusCode().value());
        return new ResponseStatusException(status != null ? status : HttpStatus.BAD_GATEWAY, message);
    }

    private ResponseStatusException unavailable() {
        return new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE,
                "Le service d'analyse (Python, port 8001) ne répond pas.");
    }

    /** Ajoute user_name et course_title partout où il y a user_id et course_id. */
    private JsonNode withNames(JsonNode root) {
        if (root == null) {
            return null;
        }
        Set<Long> userIds = new HashSet<>();
        Set<Long> courseIds = new HashSet<>();
        collect(root, userIds, courseIds);
        Map<Long, String> users = new HashMap<>();
        for (User u : userRepository.findAllById(userIds)) {
            users.put(u.getId(), u.getFullName());
        }
        Map<Long, String> courses = new HashMap<>();
        for (Course c : courseRepository.findAllById(courseIds)) {
            courses.put(c.getId(), c.getTitle());
        }
        fill(root, users, courses);
        return root;
    }

    private void collect(JsonNode node, Set<Long> userIds, Set<Long> courseIds) {
        if (node.isObject()) {
            if (node.path("user_id").canConvertToLong()) {
                userIds.add(node.get("user_id").asLong());
            }
            if (node.path("course_id").canConvertToLong()) {
                courseIds.add(node.get("course_id").asLong());
            }
        }
        if (node.isContainerNode()) {
            node.forEach(child -> collect(child, userIds, courseIds));
        }
    }

    private void fill(JsonNode node, Map<Long, String> users, Map<Long, String> courses) {
        if (node.isObject()) {
            ObjectNode obj = (ObjectNode) node;
            if (obj.path("user_id").canConvertToLong()) {
                long id = obj.get("user_id").asLong();
                String fallback = id >= DEMO_USER_START
                        ? "Démo n° " + (id - DEMO_USER_START + 1)      // jeu de test (app/engagement/demo_dataset.py)
                        : "Apprenant n° " + id;
                obj.put("user_name", users.getOrDefault(id, fallback));
            }
            if (obj.path("course_id").canConvertToLong()) {
                long id = obj.get("course_id").asLong();
                obj.put("course_title", courses.getOrDefault(id, "Cours n° " + id));
            }
        }
        if (node.isContainerNode()) {
            node.forEach(child -> fill(child, users, courses));
        }
    }
}
