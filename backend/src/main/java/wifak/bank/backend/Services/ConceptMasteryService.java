package wifak.bank.backend.Services;

import com.fasterxml.jackson.databind.JsonNode;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestTemplate;
import wifak.bank.backend.Services.AiQuizReader.AiQuizQuestion;
import wifak.bank.backend.entities.Enrollment;
import wifak.bank.backend.entities.User;
import wifak.bank.backend.Repositories.EnrollmentRepository;

import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * Maîtrise par notion de l'apprenant connecté.
 *
 * Les réponses aux quiz IA (Enrollment.quizAnswersJson) sont rassemblées ici puis envoyées au service
 * Python (POST /analytics/mastery, modèle de Rasch avec hasard, seuil recalibré sur ASSISTments) qui
 * renvoie l'état de chaque notion. La notion d'une question est la partie du cours dont elle vient ;
 * pour une question sans notion connue, on utilise le titre du cours.
 */
@Service
public class ConceptMasteryService {

    /**
     * {@code courseId} / {@code page} : où revoir la notion dans le cours (page d'une question ratée de
     * préférence) ; {@code page} est null quand la question ne donne pas sa page.
     */
    public record ConceptState(String concept, String level, double score, int answers, int correct,
                               double effectiveAnswers, String lastSeen, Double trend, List<String> courses,
                               Long courseId, Integer page) {}

    /** Endroit du cours où se trouve une notion ; {@code missed} = vient d'une question ratée. */
    private record Location(Long courseId, Integer page, boolean missed) {
        int priority() {
            return (missed ? 2 : 0) + (page != null ? 1 : 0);
        }
    }

    public record MyMastery(boolean available, String message, int answers,
                            List<ConceptState> concepts, List<String> weakConcepts) {}

    // Titres de partie trop généraux pour désigner une notion seuls : on leur ajoute le cours.
    private static final Set<String> GENERIC = Set.of("introduction", "conclusion", "plan", "objectifs",
            "objectif", "généralités", "generalites", "définitions", "definitions", "définition", "definition",
            "exemple", "exemples", "résumé", "resume", "sommaire", "rappel", "rappels", "exercice", "exercices");

    private final EnrollmentRepository enrollmentRepository;
    private final CurrentUserService currentUserService;
    private final AiQuizReader aiQuizReader;
    private final RestTemplate restTemplate = new RestTemplate();

    @Value("${ocr.ai.service-url:http://127.0.0.1:8001/api/v1}")
    private String aiServiceUrl;

    public ConceptMasteryService(EnrollmentRepository enrollmentRepository,
                                 CurrentUserService currentUserService,
                                 AiQuizReader aiQuizReader) {
        this.enrollmentRepository = enrollmentRepository;
        this.currentUserService = currentUserService;
        this.aiQuizReader = aiQuizReader;
    }

    @Transactional(readOnly = true)
    public MyMastery getMyMastery() {
        User me = currentUserService.getCurrentUser();
        List<Map<String, Object>> answers = new ArrayList<>();
        Map<String, String> courseTitles = new HashMap<>();
        Map<String, Location> locations = new HashMap<>();

        for (Enrollment e : enrollmentRepository.findByUserId(me.getId())) {
            Map<String, String> chosen = aiQuizReader.readAnswers(e.getQuizAnswersJson());
            if (chosen.isEmpty()) {
                continue;
            }
            Long courseId = e.getCourse().getId();
            String courseTitle = e.getCourse().getTitle();
            courseTitles.put(String.valueOf(courseId), courseTitle);
            List<AiQuizQuestion> questions = aiQuizReader.questions(courseId);
            String answeredAt = isoDate(e.getQuizFinishedAt() != null ? e.getQuizFinishedAt()
                    : e.getLastAccessedAt() != null ? e.getLastAccessedAt() : e.getEnrolledAt());

            for (Map.Entry<String, String> entry : chosen.entrySet()) {
                int index;
                try {
                    index = Integer.parseInt(entry.getKey());
                } catch (NumberFormatException ex) {
                    continue;
                }
                if (index < 0 || index >= questions.size() || entry.getValue() == null) {
                    continue;
                }
                AiQuizQuestion q = questions.get(index);
                String concept = conceptOf(q, courseTitle);
                boolean correct = entry.getValue().equals(q.correctAnswer());
                Location here = new Location(courseId, q.page(), !correct);
                locations.merge(concept, here, (old, now) -> now.priority() > old.priority() ? now : old);
                Map<String, Object> a = new LinkedHashMap<>();
                a.put("concept", concept);
                a.put("difficulty", q.difficulty() == null || q.difficulty().isBlank() ? "MEDIUM" : q.difficulty());
                a.put("correct", correct);
                a.put("answered_at", answeredAt);
                a.put("course_id", String.valueOf(courseId));
                a.put("page", q.page());
                answers.add(a);
            }
        }

        if (answers.isEmpty()) {
            return new MyMastery(true, "Répondez à un quiz pour voir vos notions.", 0, List.of(), List.of());
        }
        JsonNode body;
        try {
            body = restTemplate.postForObject(aiServiceUrl + "/analytics/mastery",
                    Map.of("answers", answers), JsonNode.class);
        } catch (RestClientException ex) {
            return new MyMastery(false, "Le service IA est indisponible pour le moment.", answers.size(),
                    List.of(), List.of());
        }
        if (body == null) {
            return new MyMastery(false, "Réponse vide du service IA.", answers.size(), List.of(), List.of());
        }

        List<ConceptState> concepts = new ArrayList<>();
        for (JsonNode c : body.path("concepts")) {
            List<String> courses = new ArrayList<>();
            c.path("course_ids").forEach(id -> courses.add(courseTitles.getOrDefault(id.asText(), id.asText())));
            String name = c.path("concept").asText("");
            Location where = locations.get(name);
            concepts.add(new ConceptState(name, c.path("level").asText("UNKNOWN"),
                    c.path("score").asDouble(), c.path("n").asInt(), c.path("correct").asInt(),
                    c.path("effective_n").asDouble(), c.path("last_seen").asText(null),
                    c.path("trend").isNumber() ? c.path("trend").asDouble() : null, courses,
                    where != null ? where.courseId() : null, where != null ? where.page() : null));
        }
        List<String> weak = new ArrayList<>();
        body.path("weak_concepts").forEach(w -> weak.add(w.asText()));
        return new MyMastery(true, null, answers.size(), concepts, weak);
    }

    /** Partie du cours de la question ; titre du cours si inconnue, ou ajouté si la partie est trop générale. */
    private static String conceptOf(AiQuizQuestion q, String courseTitle) {
        String concept = q.concept();
        if (concept == null || concept.isBlank()) {
            return courseTitle;
        }
        String key = concept.trim().toLowerCase(Locale.ROOT).replaceAll("[\\s:.…]+$", "");
        return GENERIC.contains(key) ? concept + " — " + courseTitle : concept;
    }

    private static String isoDate(LocalDateTime when) {
        LocalDateTime t = when != null ? when : LocalDateTime.now();
        return t.atZone(ZoneId.systemDefault()).toOffsetDateTime().toString();
    }
}
