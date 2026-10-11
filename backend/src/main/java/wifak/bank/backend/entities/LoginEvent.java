package wifak.bank.backend.entities;

import jakarta.persistence.*;

import java.time.LocalDateTime;

/**
 * Une connexion réussie d'un utilisateur (page de connexion du backoffice /
 * du frontoffice). Sert aux statistiques : nombre de connexions, jours
 * d'activité, connexions par jour.
 */
@Entity
@Table(
        name = "login_events",
        indexes = {
                @Index(name = "idx_login_user", columnList = "user_id"),
                @Index(name = "idx_login_date", columnList = "createdAt")
        }
)
public class LoginEvent {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "user_id", nullable = false)
    private User user;

    @Column(nullable = false)
    private LocalDateTime createdAt;

    public LoginEvent() {
    }

    public LoginEvent(User user) {
        this.user = user;
        this.createdAt = LocalDateTime.now();
    }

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

    public LocalDateTime getCreatedAt() { return createdAt; }
    public void setCreatedAt(LocalDateTime createdAt) { this.createdAt = createdAt; }
}
