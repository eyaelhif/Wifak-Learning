package wifak.bank.backend.entities;

import jakarta.persistence.*;
import java.time.LocalDateTime;

@Entity
@Table(
        name = "enrollments",
        uniqueConstraints = {
                @UniqueConstraint(columnNames = {"user_id", "course_id"})
        }
)
public class Enrollment {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    // utilisateur inscrit
    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "user_id", nullable = false)
    private User user;

    // cours suivi
    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "course_id", nullable = false)
    private Course course;

    // date d'inscription
    @Column(nullable = false)
    private LocalDateTime enrolledAt;

    // progression du cours (0 - 100)
    @Column(nullable = false)
    private Integer progress;

    // temps total passé dans le cours (en minutes)
    @Column(nullable = false)
    private Integer timeSpentMinutes;

    // ── Suivi de lecture (frontoffice) ──
    // Colonnes facultatives : les inscriptions existantes restent valides.

    // dernière page (slide) consultée, pour reprendre la lecture
    private Integer lastSlideIndex;

    // page la plus avancée atteinte (sert au calcul de la progression)
    private Integer maxSlideIndex;

    // nombre total de pages du cours au moment de la lecture
    private Integer totalSlides;

    // temps passé en secondes (plus précis que timeSpentMinutes)
    private Long timeSpentSeconds;

    // dernière consultation du cours
    private LocalDateTime lastAccessedAt;

    // date à laquelle le cours a été lu jusqu'au bout
    private LocalDateTime completedAt;

    // ── Quiz IA du cours (réponses de l'apprenant) ──
    // réponses choisies, au format JSON {"indexQuestion": "option choisie"}
    @Lob
    @Column(columnDefinition = "TEXT")
    private String quizAnswersJson;

    private Integer quizTotal;
    private Integer quizAnswered;
    private Integer quizCorrect;
    private LocalDateTime quizUpdatedAt;

    // ── Passage du quiz (session surveillée) ──
    // début et fin du quiz ; une fois terminé, plus aucune réponse n'est acceptée
    private LocalDateTime quizStartedAt;
    private LocalDateTime quizFinishedAt;
    // raison de la fin : TERMINE (toutes les réponses ou bouton), QUITTE (page quittée), ONGLET (autre onglet)
    @Column(length = 20)
    private String quizEndReason;

    public Enrollment() {
        this.enrolledAt = LocalDateTime.now();
        this.progress = 0;
        this.timeSpentMinutes = 0;
    }

    // getters et setters

    public Long getId() {
        return id;
    }

    public User getUser() {
        return user;
    }

    public Course getCourse() {
        return course;
    }

    public LocalDateTime getEnrolledAt() {
        return enrolledAt;
    }

    public Integer getProgress() {
        return progress;
    }

    public Integer getTimeSpentMinutes() {
        return timeSpentMinutes;
    }

    public void setId(Long id) {
        this.id = id;
    }

    public void setUser(User user) {
        this.user = user;
    }

    public void setCourse(Course course) {
        this.course = course;
    }

    public void setEnrolledAt(LocalDateTime enrolledAt) {
        this.enrolledAt = enrolledAt;
    }

    public void setProgress(Integer progress) {
        this.progress = progress;
    }

    public void setTimeSpentMinutes(Integer timeSpentMinutes) {
        this.timeSpentMinutes = timeSpentMinutes;
    }

    public Integer getLastSlideIndex() { return lastSlideIndex; }
    public void setLastSlideIndex(Integer lastSlideIndex) { this.lastSlideIndex = lastSlideIndex; }

    public Integer getMaxSlideIndex() { return maxSlideIndex; }
    public void setMaxSlideIndex(Integer maxSlideIndex) { this.maxSlideIndex = maxSlideIndex; }

    public Integer getTotalSlides() { return totalSlides; }
    public void setTotalSlides(Integer totalSlides) { this.totalSlides = totalSlides; }

    public Long getTimeSpentSeconds() { return timeSpentSeconds; }
    public void setTimeSpentSeconds(Long timeSpentSeconds) { this.timeSpentSeconds = timeSpentSeconds; }

    public LocalDateTime getLastAccessedAt() { return lastAccessedAt; }
    public void setLastAccessedAt(LocalDateTime lastAccessedAt) { this.lastAccessedAt = lastAccessedAt; }

    public LocalDateTime getCompletedAt() { return completedAt; }
    public void setCompletedAt(LocalDateTime completedAt) { this.completedAt = completedAt; }

    public String getQuizAnswersJson() { return quizAnswersJson; }
    public void setQuizAnswersJson(String quizAnswersJson) { this.quizAnswersJson = quizAnswersJson; }

    public Integer getQuizTotal() { return quizTotal; }
    public void setQuizTotal(Integer quizTotal) { this.quizTotal = quizTotal; }

    public Integer getQuizAnswered() { return quizAnswered; }
    public void setQuizAnswered(Integer quizAnswered) { this.quizAnswered = quizAnswered; }

    public Integer getQuizCorrect() { return quizCorrect; }
    public void setQuizCorrect(Integer quizCorrect) { this.quizCorrect = quizCorrect; }

    public LocalDateTime getQuizUpdatedAt() { return quizUpdatedAt; }
    public void setQuizUpdatedAt(LocalDateTime quizUpdatedAt) { this.quizUpdatedAt = quizUpdatedAt; }

    public LocalDateTime getQuizStartedAt() { return quizStartedAt; }
    public void setQuizStartedAt(LocalDateTime quizStartedAt) { this.quizStartedAt = quizStartedAt; }

    public LocalDateTime getQuizFinishedAt() { return quizFinishedAt; }
    public void setQuizFinishedAt(LocalDateTime quizFinishedAt) { this.quizFinishedAt = quizFinishedAt; }

    public String getQuizEndReason() { return quizEndReason; }
    public void setQuizEndReason(String quizEndReason) { this.quizEndReason = quizEndReason; }
}