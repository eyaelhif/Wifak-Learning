package wifak.bank.backend.entities;

import jakarta.persistence.*;

import java.time.LocalDateTime;

/**
 * Points gagnés par un utilisateur (une ligne par gain).
 *
 * `uniqueKey` empêche de gagner deux fois les mêmes points pour la même
 * action (ex. « COURSE_COMPLETED:12 », « DAILY_VISIT:2026-10-04 »).
 */
@Entity
@Table(
        name = "point_transactions",
        uniqueConstraints = @UniqueConstraint(columnNames = {"user_id", "unique_key"}),
        indexes = @Index(name = "idx_points_user", columnList = "user_id")
)
public class PointTransaction {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "user_id", nullable = false)
    private User user;

    @Column(nullable = false)
    private Integer points;

    @Column(nullable = false, length = 40)
    private String type;

    @Column(nullable = false, length = 255)
    private String reason;

    private Long courseId;

    @Column(name = "unique_key", length = 150)
    private String uniqueKey;

    @Column(nullable = false)
    private LocalDateTime createdAt;

    @PrePersist
    protected void onCreate() {
        if (createdAt == null) {
            createdAt = LocalDateTime.now();
        }
    }

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public User getUser() { return user; }
    public void setUser(User user) { this.user = user; }

    public Integer getPoints() { return points; }
    public void setPoints(Integer points) { this.points = points; }

    public String getType() { return type; }
    public void setType(String type) { this.type = type; }

    public String getReason() { return reason; }
    public void setReason(String reason) { this.reason = reason; }

    public Long getCourseId() { return courseId; }
    public void setCourseId(Long courseId) { this.courseId = courseId; }

    public String getUniqueKey() { return uniqueKey; }
    public void setUniqueKey(String uniqueKey) { this.uniqueKey = uniqueKey; }

    public LocalDateTime getCreatedAt() { return createdAt; }
    public void setCreatedAt(LocalDateTime createdAt) { this.createdAt = createdAt; }
}
