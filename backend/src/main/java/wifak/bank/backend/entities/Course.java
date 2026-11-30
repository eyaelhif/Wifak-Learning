package wifak.bank.backend.entities;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import jakarta.persistence.*;
import jakarta.validation.constraints.*;
import lombok.Data;
import lombok.NoArgsConstructor;
import com.fasterxml.jackson.annotation.JsonIgnore;
import wifak.bank.backend.entities.enums.CourseCategory;

import java.util.ArrayList;
import java.util.List;

import java.time.LocalDateTime;

@Entity
@Table(name = "courses")
@Data
@NoArgsConstructor
public class Course {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @NotBlank
    @Size(min = 3, max = 150)
    @Column(nullable = false, length = 150)
    private String title;

    @NotBlank
    @Size(min = 10, max = 3000)
    @Column(nullable = false, length = 3000)
    private String description;

    // image URL or path
    @Size(max = 500)
    @Column(length = 500)
    private String image;

    @NotNull
    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 40)
    private CourseCategory category;

    // Nom libre de la catégorie quand « Autre » (OTHER) est choisi dans le formulaire.
    @Size(max = 80)
    @Column(name = "custom_category", length = 80)
    private String customCategory;

    // Cours obligatoire pour les collaborateurs (choisi à la création) ; faux pour les cours existants.
    @Column(nullable = false, columnDefinition = "boolean default false")
    private boolean mandatory = false;

    // Date limite pour terminer le cours (facultative) : calendrier de l'accueil et rappels.
    @Column(name = "deadline")
    private java.time.LocalDate deadline;

    @Column(nullable = false, updatable = false)
    private LocalDateTime createdAt;

    // note moyenne 0..5, calculée à partir des avis des apprenants (CourseReview)
    @NotNull
    @DecimalMin("0.0")
    @DecimalMax("5.0")
    @Column(nullable = false)
    private Double stars = 0.0;

    // Many courses created by one user
    @NotNull
    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "creator_id", nullable = false)
    @JsonIgnoreProperties({"hibernateLazyInitializer", "handler"}) // avoids serialization issues
    private User creator;

    @OneToMany(mappedBy = "course", cascade = CascadeType.ALL, orphanRemoval = true)
    @JsonIgnore
    private List<Chapter> chapters = new ArrayList<>();

    @OneToMany(mappedBy = "course", cascade = CascadeType.ALL, orphanRemoval = true)
    private List<Quiz> quizzes = new ArrayList<>();

    // Avis des apprenants : supprimés avec le cours.
    @OneToMany(mappedBy = "course", cascade = CascadeType.ALL, orphanRemoval = true)
    @JsonIgnore
    private List<CourseReview> reviews = new ArrayList<>();

    // Inscriptions / progression des apprenants : supprimées avec le cours
    // (sinon la suppression d'un cours déjà ouvert échouerait).
    @OneToMany(mappedBy = "course", cascade = CascadeType.ALL, orphanRemoval = true)
    @JsonIgnore
    private List<Enrollment> enrollments = new ArrayList<>();

    // ── Publication (validation par un administrateur) ──
    // DRAFT -> PENDING_REVIEW -> PUBLISHED | CHANGES_REQUESTED | REJECTED
    // Seuls les cours PUBLISHED sont visibles dans le frontoffice.
    @Column(length = 30)
    private String publicationStatus = "DRAFT";

    // remarque de l'administrateur (modifications demandées / refus)
    @Column(length = 2000)
    private String publicationComment;

    private LocalDateTime submittedAt;

    private LocalDateTime reviewedAt;

    @Column(length = 100)
    private String reviewedByName;

    private LocalDateTime publishedAt;

    // ── Type de cours ──
    // EMPTY : cours vide (chapitres saisis à la main), DOCUMENT : support PDF
    // analysé par l'IA, VIDEO : vidéo importée par le formateur.
    @Column(name = "content_type", length = 20)
    private String contentType = "EMPTY";

    // Vidéo du cours (fichier stocké sur le serveur, dossier app.video-dir)
    @Column(name = "video_file", length = 255)
    private String videoFile;

    @Column(name = "video_original_name", length = 255)
    private String videoOriginalName;

    @Column(name = "video_mime", length = 100)
    private String videoMime;

    private Long videoSize;

    private LocalDateTime videoUploadedAt;

    @PrePersist
    protected void onCreate() {
        this.createdAt = LocalDateTime.now();
        if (this.publicationStatus == null) {
            this.publicationStatus = "DRAFT";
        }
    }

    public String getPublicationStatus() { return publicationStatus; }
    public void setPublicationStatus(String publicationStatus) { this.publicationStatus = publicationStatus; }

    public String getPublicationComment() { return publicationComment; }
    public void setPublicationComment(String publicationComment) { this.publicationComment = publicationComment; }

    public LocalDateTime getSubmittedAt() { return submittedAt; }
    public void setSubmittedAt(LocalDateTime submittedAt) { this.submittedAt = submittedAt; }

    public LocalDateTime getReviewedAt() { return reviewedAt; }
    public void setReviewedAt(LocalDateTime reviewedAt) { this.reviewedAt = reviewedAt; }

    public String getReviewedByName() { return reviewedByName; }
    public void setReviewedByName(String reviewedByName) { this.reviewedByName = reviewedByName; }

    public LocalDateTime getPublishedAt() { return publishedAt; }
    public void setPublishedAt(LocalDateTime publishedAt) { this.publishedAt = publishedAt; }

    public String getContentType() { return contentType == null ? "EMPTY" : contentType; }
    public void setContentType(String contentType) { this.contentType = contentType; }

    public String getVideoFile() { return videoFile; }
    public void setVideoFile(String videoFile) { this.videoFile = videoFile; }

    public String getVideoOriginalName() { return videoOriginalName; }
    public void setVideoOriginalName(String videoOriginalName) { this.videoOriginalName = videoOriginalName; }

    public String getVideoMime() { return videoMime; }
    public void setVideoMime(String videoMime) { this.videoMime = videoMime; }

    public Long getVideoSize() { return videoSize; }
    public void setVideoSize(Long videoSize) { this.videoSize = videoSize; }

    public LocalDateTime getVideoUploadedAt() { return videoUploadedAt; }
    public void setVideoUploadedAt(LocalDateTime videoUploadedAt) { this.videoUploadedAt = videoUploadedAt; }

    /** Le cours a-t-il une vidéo importée ? */
    public boolean hasVideo() { return videoFile != null && !videoFile.isBlank(); }

    /** Faux pour les cours créés avant l'ajout du type (colonne encore vide). */
    public boolean hasStoredContentType() { return contentType != null && !contentType.isBlank(); }

    public Long getId() {
        return id;
    }

    public void setId(Long id) {
        this.id = id;
    }

    public String getTitle() {
        return title;
    }

    public void setTitle(String title) {
        this.title = title;
    }

    public String getDescription() {
        return description;
    }

    public void setDescription(String description) {
        this.description = description;
    }

    public String getImage() {
        return image;
    }

    public void setImage(String image) {
        this.image = image;
    }

    public CourseCategory getCategory() {
        return category;
    }

    public void setCategory(CourseCategory category) {
        this.category = category;
    }

    public String getCustomCategory() {
        return customCategory;
    }

    public boolean isMandatory() {
        return mandatory;
    }

    public void setMandatory(boolean mandatory) {
        this.mandatory = mandatory;
    }

    public java.time.LocalDate getDeadline() {
        return deadline;
    }

    public void setDeadline(java.time.LocalDate deadline) {
        this.deadline = deadline;
    }

    public void setCustomCategory(String customCategory) {
        this.customCategory = customCategory;
    }

    /**
     * Libellé français de la catégorie, affiché dans le backoffice et le
     * frontoffice. Pour « Autre », c'est le nom saisi par le formateur.
     */
    public String getCategoryLabel() {
        if (category == null) {
            return null;
        }
        return switch (category) {
            case COMPLIANCE -> "Conformité";
            case RISK -> "Gestion des risques";
            case AML_KYC -> "LBA / KYC";
            case CREDIT -> "Crédit";
            case CUSTOMER_SERVICE -> "Service client";
            case IT_SECURITY -> "Sécurité informatique";
            case OTHER -> customCategory != null && !customCategory.isBlank() ? customCategory.trim() : "Autre";
        };
    }

    public LocalDateTime getCreatedAt() {
        return createdAt;
    }

    public void setCreatedAt(LocalDateTime createdAt) {
        this.createdAt = createdAt;
    }

    public Double getStars() {
        return stars;
    }

    public void setStars(Double stars) {
        this.stars = stars;
    }

    public User getCreator() {
        return creator;
    }

    public void setCreator(User creator) {
        this.creator = creator;
    }
}