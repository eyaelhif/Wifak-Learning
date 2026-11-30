package wifak.bank.backend.Controllers;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import wifak.bank.backend.Repositories.LearningEventRepository;
import wifak.bank.backend.Services.CurrentUserService;
import wifak.bank.backend.entities.LearningEvent;
import wifak.bank.backend.entities.User;

import java.time.Instant;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;

/**
 * Collecte des traces de navigation (module « engagement des apprenants »).
 *
 * POST /api/tracking/events   lot d'événements envoyé toutes les 15 s par le frontoffice.
 *
 * L'utilisateur vient du JWT (jamais du corps de la requête) ; les types d'événements sont
 * contrôlés ; l'heure du navigateur est gardée si elle est plausible (± 1 jour), sinon
 * l'heure du serveur la remplace.
 */
@RestController
@RequestMapping("/api/tracking")
public class TrackingController {

    private static final Set<String> TYPES = Set.of(
            "course_open", "course_leave", "slide_open", "tab_hidden", "tab_visible",
            "idle_start", "idle_end", "quiz_answer", "heartbeat", "quiz_start", "quiz_end");
    private static final int MAX_BATCH = 500;

    private final LearningEventRepository repository;
    private final CurrentUserService currentUserService;
    private final ObjectMapper objectMapper;

    public TrackingController(LearningEventRepository repository, CurrentUserService currentUserService,
                              ObjectMapper objectMapper) {
        this.repository = repository;
        this.currentUserService = currentUserService;
        this.objectMapper = objectMapper;
    }

    /** Un événement tel qu'envoyé par le navigateur (ts en millisecondes depuis 1970). */
    public record TrackEvent(String type, Long courseId, Integer slide, Long ts, String sessionId, JsonNode meta) {}

    @PostMapping("/events")
    public ResponseEntity<Void> collect(@RequestBody List<TrackEvent> batch) {
        if (batch == null || batch.isEmpty()) {
            return ResponseEntity.noContent().build();
        }
        if (batch.size() > MAX_BATCH) {
            throw new ResponseStatusException(HttpStatus.PAYLOAD_TOO_LARGE, "Lot trop grand (500 événements maximum).");
        }
        User user = currentUserService.getCurrentUser();
        LocalDateTime now = LocalDateTime.now();
        List<LearningEvent> rows = new ArrayList<>(batch.size());
        for (TrackEvent e : batch) {
            if (e == null || e.type() == null || !TYPES.contains(e.type()) || e.courseId() == null
                    || e.sessionId() == null || e.sessionId().isBlank() || e.sessionId().length() > 40) {
                continue;
            }
            LearningEvent row = new LearningEvent();
            row.setUserId(user.getId());
            row.setCourseId(e.courseId());
            row.setSessionId(e.sessionId());
            row.setEventType(e.type());
            row.setSlideIndex(e.slide());
            row.setTs(clientTime(e.ts(), now));
            row.setMeta(meta(e.meta()));
            row.setReceivedAt(now);
            rows.add(row);
        }
        repository.saveAll(rows);
        return ResponseEntity.noContent().build();
    }

    private LocalDateTime clientTime(Long millis, LocalDateTime now) {
        if (millis == null) {
            return now;
        }
        LocalDateTime t = LocalDateTime.ofInstant(Instant.ofEpochMilli(millis), ZoneId.systemDefault());
        return t.isBefore(now.minusDays(1)) || t.isAfter(now.plusDays(1)) ? now : t;
    }

    private String meta(JsonNode meta) {
        if (meta == null || meta.isNull() || !meta.isObject()) {
            return null;
        }
        try {
            String json = objectMapper.writeValueAsString(meta);
            return json.length() <= 1000 ? json : null;
        } catch (Exception ex) {
            return null;
        }
    }
}
