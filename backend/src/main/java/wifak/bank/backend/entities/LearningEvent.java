package wifak.bank.backend.entities;

import jakarta.persistence.*;

import java.time.LocalDateTime;

/**
 * Une trace de navigation d'un apprenant dans un cours (module « engagement ») :
 * ouverture d'une diapositive, changement d'onglet, inactivité, réponse au quiz…
 *
 * Les événements sont envoyés par lots par le frontoffice (EngagementTrackerService) puis
 * analysés par le service Python (app/engagement) : profils d'apprenants, attention
 * diapositive par diapositive (HMM) et indice d'authenticité des formations.
 *
 * `ts` est l'heure de l'événement côté navigateur (précise à la milliseconde : les lots
 * arrivent jusqu'à 15 s plus tard) ; `receivedAt` est l'heure de réception par le serveur.
 */
@Entity
@Table(
        name = "learning_events",
        indexes = {
                @Index(name = "idx_levent_user_course_ts", columnList = "user_id, course_id, ts"),
                @Index(name = "idx_levent_session", columnList = "session_id")
        }
)
public class LearningEvent {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "user_id", nullable = false)
    private Long userId;

    @Column(name = "course_id", nullable = false)
    private Long courseId;

    /** Une séance = une visite du cours (nouvelle séance après 30 min d'inactivité). */
    @Column(name = "session_id", nullable = false, length = 40)
    private String sessionId;

    @Column(name = "event_type", nullable = false, length = 30)
    private String eventType;

    @Column(name = "slide_index")
    private Integer slideIndex;

    @Column(name = "ts", nullable = false, columnDefinition = "DATETIME(3)")
    private LocalDateTime ts;

    /** Détails en JSON : {"words":120,"kind":"slide"}, {"question":2,"correct":true}… */
    @Column(name = "meta", length = 1000)
    private String meta;

    @Column(name = "received_at", nullable = false)
    private LocalDateTime receivedAt;

    @PrePersist
    protected void onCreate() {
        if (receivedAt == null) {
            receivedAt = LocalDateTime.now();
        }
    }

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public Long getUserId() { return userId; }
    public void setUserId(Long userId) { this.userId = userId; }

    public Long getCourseId() { return courseId; }
    public void setCourseId(Long courseId) { this.courseId = courseId; }

    public String getSessionId() { return sessionId; }
    public void setSessionId(String sessionId) { this.sessionId = sessionId; }

    public String getEventType() { return eventType; }
    public void setEventType(String eventType) { this.eventType = eventType; }

    public Integer getSlideIndex() { return slideIndex; }
    public void setSlideIndex(Integer slideIndex) { this.slideIndex = slideIndex; }

    public LocalDateTime getTs() { return ts; }
    public void setTs(LocalDateTime ts) { this.ts = ts; }

    public String getMeta() { return meta; }
    public void setMeta(String meta) { this.meta = meta; }

    public LocalDateTime getReceivedAt() { return receivedAt; }
    public void setReceivedAt(LocalDateTime receivedAt) { this.receivedAt = receivedAt; }
}
