package wifak.bank.backend.entities;

import jakarta.persistence.*;

import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * Message de l'espace « Communauté » du frontoffice.
 * Sans parent : un sujet de discussion (avec un titre et un thème).
 * Avec parent : une réponse à un sujet ou à une autre réponse.
 */
@Entity
@Table(name = "community_posts", indexes = {
        @Index(name = "idx_community_parent", columnList = "parent_id"),
        @Index(name = "idx_community_author", columnList = "author_id")
})
public class CommunityPost {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "author_id", nullable = false)
    private User author;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "parent_id")
    private CommunityPost parent;

    @OneToMany(mappedBy = "parent", cascade = CascadeType.ALL, orphanRemoval = true)
    @OrderBy("createdAt ASC")
    private List<CommunityPost> replies = new ArrayList<>();

    // Titre et thème : seulement pour un sujet (message sans parent).
    @Column(length = 150)
    private String title;

    @Column(length = 40)
    private String tag;

    @Column(nullable = false, length = 3000)
    private String content;

    // Identifiants des utilisateurs qui ont aimé le message.
    @ElementCollection
    @CollectionTable(name = "community_post_likes", joinColumns = @JoinColumn(name = "post_id"))
    @Column(name = "user_id")
    private Set<Long> likedBy = new HashSet<>();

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

    public User getAuthor() { return author; }
    public void setAuthor(User author) { this.author = author; }

    public CommunityPost getParent() { return parent; }
    public void setParent(CommunityPost parent) { this.parent = parent; }

    public List<CommunityPost> getReplies() { return replies; }
    public void setReplies(List<CommunityPost> replies) { this.replies = replies; }

    public String getTitle() { return title; }
    public void setTitle(String title) { this.title = title; }

    public String getTag() { return tag; }
    public void setTag(String tag) { this.tag = tag; }

    public String getContent() { return content; }
    public void setContent(String content) { this.content = content; }

    public Set<Long> getLikedBy() { return likedBy; }
    public void setLikedBy(Set<Long> likedBy) { this.likedBy = likedBy; }

    public LocalDateTime getCreatedAt() { return createdAt; }
    public void setCreatedAt(LocalDateTime createdAt) { this.createdAt = createdAt; }
}
