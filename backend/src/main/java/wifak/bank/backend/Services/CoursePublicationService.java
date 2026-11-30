package wifak.bank.backend.Services;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import wifak.bank.backend.Repositories.ChapterRepository;
import wifak.bank.backend.Repositories.CourseAiAnalysisRepository;
import wifak.bank.backend.Repositories.CourseRepository;
import wifak.bank.backend.Repositories.CourseReviewRepository;
import wifak.bank.backend.Repositories.UserRepository;
import wifak.bank.backend.entities.Course;
import wifak.bank.backend.entities.CourseAiAnalysis;
import wifak.bank.backend.entities.User;

import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.Locale;
import java.util.Comparator;
import java.util.List;
import java.util.Optional;

/**
 * Publication d'un cours avec validation par un administrateur.
 *
 *   1. Le formateur importe le PDF et lance l'analyse IA (statut DRAFT).
 *   2. Il clique sur « Publier » : le cours passe en PENDING_REVIEW, les
 *      administrateurs (rôle ADMIN ou permission VALIDATE_CONTENT) reçoivent
 *      une notification dans le backoffice et un e-mail.
 *   3. Un administrateur valide (PUBLISHED : visible dans le frontoffice),
 *      demande des modifications (CHANGES_REQUESTED) ou refuse (REJECTED),
 *      avec une remarque. Le formateur reçoit une notification et un e-mail.
 *   4. Après modification, le formateur peut publier à nouveau.
 *
 * Une nouvelle analyse IA d'un cours remet le cours en brouillon : le
 * nouveau contenu doit être validé avant d'être visible.
 */
@Service
@Transactional
public class CoursePublicationService {

    public static final String DRAFT = "DRAFT";
    public static final String PENDING = "PENDING_REVIEW";
    public static final String PUBLISHED = "PUBLISHED";
    public static final String CHANGES = "CHANGES_REQUESTED";
    public static final String REJECTED = "REJECTED";

    public record PublicationStatus(Long courseId, String status, String comment, LocalDateTime submittedAt,
                                    LocalDateTime reviewedAt, String reviewedByName, LocalDateTime publishedAt,
                                    boolean hasAiAnalysis, boolean canSubmit, boolean canReview) {}

    public record ReviewRequest(String decision, String comment) {}

    public record Submission(Long courseId, String title, String description, String category,
                             String creatorFullName, String creatorEmail, String status, String comment,
                             LocalDateTime submittedAt, LocalDateTime reviewedAt, String reviewedByName,
                             String aiTitle, String aiSummary, String language, Double confidence,
                             Integer pages, Integer chapters, Integer quizQuestions) {}

    /** Cours publié, tel qu'affiché dans le catalogue du frontoffice. */
    public record PublishedCourse(Long id, String title, String description, String image, String category,
                                  LocalDateTime createdAt, LocalDateTime publishedAt, Double stars,
                                  Long creatorId, String creatorFullName, String summary,
                                  String contentType, boolean hasVideo, boolean mandatory,
                                  java.time.LocalDate deadline) {}

    private final CourseRepository courseRepository;
    private final CourseAiAnalysisRepository analysisRepository;
    private final UserRepository userRepository;
    private final CurrentUserService currentUserService;
    private final NotificationService notificationService;
    private final MailService mailService;
    private final PointsService pointsService;
    private final ObjectMapper objectMapper;
    private final ChapterRepository chapterRepository;

    @Value("${app.backoffice-url:http://localhost:4201}")
    private String backofficeUrl;

    /**
     * Compte chargé de valider les publications de cours (application.properties :
     * app.course-validation.admin-email). Il reçoit seul les notifications et
     * les e-mails de demande de validation, et peut valider ou refuser.
     * Vide = tous les administrateurs (rôle ADMIN ou permission VALIDATE_CONTENT).
     */
    @Value("${app.course-validation.admin-email:}")
    private String validatorEmail;

    public CoursePublicationService(CourseRepository courseRepository, CourseAiAnalysisRepository analysisRepository,
                                    UserRepository userRepository, CurrentUserService currentUserService,
                                    NotificationService notificationService, MailService mailService,
                                    PointsService pointsService, ObjectMapper objectMapper,
                                    ChapterRepository chapterRepository) {
        this.courseRepository = courseRepository;
        this.analysisRepository = analysisRepository;
        this.userRepository = userRepository;
        this.currentUserService = currentUserService;
        this.notificationService = notificationService;
        this.mailService = mailService;
        this.pointsService = pointsService;
        this.objectMapper = objectMapper;
        this.chapterRepository = chapterRepository;
    }

    // ── Lecture ───────────────────────────────────────────────────────

    @Transactional(readOnly = true)
    public PublicationStatus getStatus(Long courseId) {
        Course course = findCourse(courseId);
        User me = currentUserService.getCurrentUser();
        return toStatus(course, me);
    }

    /** Cours publiés (catalogue du frontoffice). */
    @Transactional(readOnly = true)
    public List<PublishedCourse> getPublishedCourses() {
        return courseRepository.findAll().stream()
                .filter(c -> PUBLISHED.equals(c.getPublicationStatus()))
                .sorted(Comparator.comparing(Course::getPublishedAt, Comparator.nullsLast(Comparator.reverseOrder())))
                .map(c -> new PublishedCourse(c.getId(), c.getTitle(), c.getDescription(), c.getImage(),
                        c.getCategoryLabel(), c.getCreatedAt(), c.getPublishedAt(),
                        c.getStars(), c.getCreator() == null ? null : c.getCreator().getId(),
                        c.getCreator() == null ? null : c.getCreator().getFullName(),
                        // Même résumé que dans la page « Validations » du backoffice.
                        analysisRepository.findByCourseId(c.getId())
                                .map(CourseAiAnalysis::getShortSummary).orElse(null),
                        c.getContentType(), c.hasVideo(), c.isMandatory(), c.getDeadline()))
                .toList();
    }

    /** Statut de publication de chaque cours (liste des cours du backoffice). */
    @Transactional(readOnly = true)
    public java.util.Map<Long, String> getStatuses() {
        java.util.Map<Long, String> statuses = new java.util.HashMap<>();
        for (Course c : courseRepository.findAll()) {
            statuses.put(c.getId(), c.getPublicationStatus() == null ? DRAFT : c.getPublicationStatus());
        }
        return statuses;
    }

    /** Soumissions à traiter (et historique) pour la page « Validations ». */
    @Transactional(readOnly = true)
    public List<Submission> getSubmissions(String status) {
        assertReviewer(currentUserService.getCurrentUser());
        return courseRepository.findAll().stream()
                .filter(c -> c.getSubmittedAt() != null)
                .filter(c -> status == null || status.isBlank() || "ALL".equalsIgnoreCase(status)
                        || status.equalsIgnoreCase(c.getPublicationStatus()))
                .sorted(Comparator.comparing(Course::getSubmittedAt, Comparator.nullsLast(Comparator.reverseOrder())))
                .map(this::toSubmission)
                .toList();
    }

    // ── Actions ───────────────────────────────────────────────────────

    /** Le formateur demande la publication de son cours. */
    public PublicationStatus submit(Long courseId) {
        Course course = findCourse(courseId);
        User me = currentUserService.getCurrentUser();
        if (!canSubmit(me, course)) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN,
                    "Seul l'auteur du cours ou un administrateur peut demander sa publication.");
        }
        // Un cours vidéo se publie avec sa vidéo, un cours importé avec son analyse IA
        // et un cours vide avec au moins un chapitre rédigé dans le studio.
        if (!hasContent(course)) {
            String type = course.getContentType();
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "VIDEO".equals(type)
                    ? "Importez d'abord la vidéo du cours avant de le publier."
                    : "EMPTY".equals(type)
                    ? "Ajoutez au moins un chapitre au cours avant de le publier."
                    : "Analysez d'abord le PDF du cours avant de le publier.");
        }
        if (PENDING.equals(course.getPublicationStatus())) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Ce cours est déjà en attente de validation.");
        }
        if (PUBLISHED.equals(course.getPublicationStatus())) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Ce cours est déjà publié.");
        }

        course.setPublicationStatus(PENDING);
        course.setSubmittedAt(LocalDateTime.now());
        course.setReviewedAt(null);
        course.setReviewedByName(null);
        course.setPublicationComment(null);
        courseRepository.save(course);

        String title = "Cours à valider : " + course.getTitle();
        String message = me.getFullName() + " demande la publication du cours « " + course.getTitle()
                + " ». Validez-le, demandez des modifications ou refusez-le avec une remarque.";
        List<User> reviewers = reviewers();
        for (User reviewer : reviewers) {
            notificationService.notify(reviewer, "COURSE_SUBMITTED", title, message, "/admin/publications", courseId);
        }
        // E-mail : au compte validateur configuré (même s'il n'a pas encore de
        // compte sur la plateforme), sinon à tous les administrateurs.
        List<String> recipients = hasValidatorEmail()
                ? List.of(validatorEmail.trim())
                : reviewers.stream().map(User::getEmail).toList();
        MailTemplate mail = MailTemplate.create("Un nouveau cours attend votre validation")
                .preheader(me.getFullName() + " demande la publication du cours « " + course.getTitle() + " ».")
                .badge("Validation requise", MailTemplate.Tone.WARNING)
                .greeting("Bonjour,")
                .paragraph(me.getFullName() + " vient de soumettre un cours pour publication sur Wifak Learning. "
                        + "Merci de le relire, puis de le valider, de demander des modifications ou de le refuser "
                        + "en indiquant une remarque au formateur.")
                .detail("Cours", course.getTitle())
                .detail("Catégorie", course.getCategoryLabel())
                .detail("Formateur", me.getFullName())
                .detail("E-mail du formateur", me.getEmail())
                .detail("Soumis le", formatDate(course.getSubmittedAt()))
                .button("Examiner le cours", backofficeUrl + "/#/admin/publications");
        mailService.send(recipients, "Cours à valider : « " + course.getTitle() + " » — Wifak Learning", mail);
        return toStatus(course, me);
    }

    /** Décision de l'administrateur : APPROVE, CHANGES ou REJECT (avec remarque). */
    public PublicationStatus review(Long courseId, ReviewRequest request) {
        Course course = findCourse(courseId);
        User me = currentUserService.getCurrentUser();
        assertReviewer(me);
        if (!PENDING.equals(course.getPublicationStatus())) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Ce cours n'est pas en attente de validation.");
        }
        String decision = request == null || request.decision() == null ? "" : request.decision().trim().toUpperCase();
        String comment = request == null || request.comment() == null ? "" : request.comment().trim();
        if (comment.length() > 2000) {
            comment = comment.substring(0, 2000);
        }

        String newStatus;
        String notifType;
        String notifTitle;
        String notifMessage;
        switch (decision) {
            case "APPROVE" -> {
                newStatus = PUBLISHED;
                notifType = "COURSE_APPROVED";
                notifTitle = "Cours publié : " + course.getTitle();
                notifMessage = "Votre cours « " + course.getTitle() + " » a été accepté et publié dans le frontoffice."
                        + (comment.isEmpty() ? "" : " Remarque : " + comment);
                course.setPublishedAt(LocalDateTime.now());
            }
            case "CHANGES" -> {
                if (comment.isEmpty()) {
                    throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Indiquez les modifications attendues.");
                }
                newStatus = CHANGES;
                notifType = "COURSE_CHANGES_REQUESTED";
                notifTitle = "Modifications demandées : " + course.getTitle();
                notifMessage = "Des modifications sont demandées sur votre cours « " + course.getTitle() + " » : " + comment;
            }
            case "REJECT" -> {
                if (comment.isEmpty()) {
                    throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Indiquez la raison du refus.");
                }
                newStatus = REJECTED;
                notifType = "COURSE_REJECTED";
                notifTitle = "Cours refusé : " + course.getTitle();
                notifMessage = "Votre cours « " + course.getTitle() + " » n'a pas été accepté. Motif : " + comment;
            }
            default -> throw new ResponseStatusException(HttpStatus.BAD_REQUEST,
                    "Décision inconnue (APPROVE, CHANGES ou REJECT).");
        }

        course.setPublicationStatus(newStatus);
        course.setPublicationComment(comment.isEmpty() ? null : comment);
        course.setReviewedAt(LocalDateTime.now());
        course.setReviewedByName(me.getFullName());
        courseRepository.save(course);

        User creator = course.getCreator();
        String link = "/admin/courses/" + courseId + "/studio";
        notificationService.notify(creator, notifType, notifTitle, notifMessage, link, courseId);
        if (creator != null) {
            mailService.send(List.of(creator.getEmail()), notifTitle + " — Wifak Learning",
                    reviewMail(course, newStatus, comment, me, creator, backofficeUrl + "/#" + link));
            if (PUBLISHED.equals(newStatus)) {
                pointsService.award(creator, "COURSE_PUBLISHED", PointsService.COURSE_PUBLISHED,
                        "Cours publié : « " + course.getTitle() + " »", courseId, "COURSE_PUBLISHED:" + courseId);
            }
        }
        return toStatus(course, me);
    }

    /** Appelé après une nouvelle analyse IA : le nouveau contenu doit être revalidé. */
    public void markAsDraftAfterNewAnalysis(Course course) {
        if (!DRAFT.equals(course.getPublicationStatus())) {
            course.setPublicationStatus(DRAFT);
            course.setPublicationComment(null);
            courseRepository.save(course);
        }
    }

    // ── Outils ────────────────────────────────────────────────────────

    /** E-mail envoyé au formateur après la décision de l'administrateur. */
    private MailTemplate reviewMail(Course course, String status, String comment, User reviewer, User creator, String url) {
        MailTemplate mail;
        switch (status) {
            case PUBLISHED -> mail = MailTemplate.create("Félicitations, votre cours est publié !")
                    .preheader("Votre cours « " + course.getTitle() + " » est maintenant visible par les apprenants.")
                    .badge("Cours publié", MailTemplate.Tone.SUCCESS)
                    .paragraph("Votre cours a été validé. Il est désormais visible par tous les apprenants "
                            + "dans le catalogue Wifak Learning.")
                    .paragraph("Merci pour votre contribution : vous gagnez +" + PointsService.COURSE_PUBLISHED
                            + " points sur la plateforme.");
            case CHANGES -> mail = MailTemplate.create("Quelques modifications sont demandées sur votre cours")
                    .preheader("Des modifications sont demandées avant la publication de « " + course.getTitle() + " ».")
                    .badge("Modifications demandées", MailTemplate.Tone.WARNING)
                    .paragraph("Votre cours a été relu. Avant sa publication, quelques modifications sont nécessaires. "
                            + "Apportez-les dans le studio du cours, puis cliquez de nouveau sur « Publier ».");
            default -> mail = MailTemplate.create("Votre cours n'a pas été accepté")
                    .preheader("Votre demande de publication pour « " + course.getTitle() + " » n'a pas été acceptée.")
                    .badge("Publication refusée", MailTemplate.Tone.DANGER)
                    .paragraph("Après relecture, votre cours n'a pas été accepté pour publication. "
                            + "Vous trouverez le motif ci-dessous. Vous pouvez retravailler le cours et le soumettre à nouveau.");
        }
        mail.greeting("Bonjour " + creator.getFullName() + ",")
                .detail("Cours", course.getTitle())
                .detail("Catégorie", course.getCategoryLabel())
                .detail("Examiné par", reviewer.getFullName())
                .detail("Date", formatDate(course.getReviewedAt()));
        if (!comment.isEmpty()) {
            String noteTitle = switch (status) {
                case PUBLISHED -> "Remarque du validateur";
                case CHANGES -> "Modifications demandées";
                default -> "Motif du refus";
            };
            MailTemplate.Tone tone = switch (status) {
                case PUBLISHED -> MailTemplate.Tone.SUCCESS;
                case CHANGES -> MailTemplate.Tone.WARNING;
                default -> MailTemplate.Tone.DANGER;
            };
            mail.note(noteTitle, comment, tone);
        }
        return mail.button(PUBLISHED.equals(status) ? "Voir mon cours" : "Ouvrir le cours", url);
    }

    private static final DateTimeFormatter MAIL_DATE =
            DateTimeFormatter.ofPattern("d MMMM yyyy 'à' HH'h'mm", Locale.FRENCH);

    private static String formatDate(LocalDateTime date) {
        return date == null ? null : date.format(MAIL_DATE);
    }

    public boolean isReviewer(User user) {
        if (user == null) {
            return false;
        }
        // Le compte validateur configuré peut toujours valider.
        if (isValidator(user)) {
            return true;
        }
        if (user.getRole() != null && "ADMIN".equals(user.getRole().name())) {
            return true;
        }
        return user.getProfils().stream()
                .flatMap(p -> p.getPermissions().stream())
                .anyMatch(p -> "VALIDATE_CONTENT".equals(p.getName()));
    }

    /** Destinataires des notifications de validation. */
    private List<User> reviewers() {
        if (hasValidatorEmail()) {
            List<User> validator = userRepository.findAll().stream().filter(this::isValidator).toList();
            if (!validator.isEmpty()) {
                return validator;
            }
            // Compte validateur introuvable : on prévient les administrateurs.
        }
        return userRepository.findAll().stream()
                .filter(u -> !Boolean.FALSE.equals(u.getActive()))
                .filter(this::isReviewer)
                .toList();
    }

    private boolean hasValidatorEmail() {
        return validatorEmail != null && !validatorEmail.isBlank();
    }

    private boolean isValidator(User user) {
        return hasValidatorEmail() && user.getEmail() != null
                && user.getEmail().trim().equalsIgnoreCase(validatorEmail.trim());
    }

    private boolean canSubmit(User user, Course course) {
        if (isReviewer(user)) {
            return true;
        }
        if (course.getCreator() != null && course.getCreator().getId().equals(user.getId())) {
            return true;
        }
        return user.getProfils().stream()
                .flatMap(p -> p.getPermissions().stream())
                .anyMatch(p -> "EDIT_COURSE".equals(p.getName()) || "GENERATE_AI_CONTENT".equals(p.getName()));
    }

    private void assertReviewer(User user) {
        if (!isReviewer(user)) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN,
                    "Seul un administrateur (ou la permission VALIDATE_CONTENT) peut valider une publication.");
        }
    }

    /** Le cours a-t-il un contenu publiable (analyse IA, vidéo ou chapitres) ? */
    private boolean hasContent(Course c) {
        return analysisRepository.findByCourseId(c.getId()).isPresent() || c.hasVideo() || hasChapters(c);
    }

    private boolean hasChapters(Course c) {
        return "EMPTY".equals(c.getContentType()) && !chapterRepository.findByCourseIdOrderByChapterOrderAsc(c.getId()).isEmpty();
    }

    private Course findCourse(Long courseId) {
        return courseRepository.findById(courseId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Cours introuvable."));
    }

    private PublicationStatus toStatus(Course c, User me) {
        String status = c.getPublicationStatus() == null ? DRAFT : c.getPublicationStatus();
        boolean hasAnalysis = analysisRepository.findByCourseId(c.getId()).isPresent();
        boolean hasContent = hasAnalysis || c.hasVideo() || hasChapters(c);
        boolean canSubmit = hasContent && !PENDING.equals(status) && !PUBLISHED.equals(status) && canSubmit(me, c);
        return new PublicationStatus(c.getId(), status, c.getPublicationComment(), c.getSubmittedAt(),
                c.getReviewedAt(), c.getReviewedByName(), c.getPublishedAt(), hasAnalysis, canSubmit,
                PENDING.equals(status) && isReviewer(me));
    }

    private Submission toSubmission(Course c) {
        Optional<CourseAiAnalysis> analysis = analysisRepository.findByCourseId(c.getId());
        Integer pages = null, chapters = null, quiz = null;
        if (analysis.isPresent()) {
            try {
                JsonNode json = objectMapper.readTree(analysis.get().getAnalysisJson());
                pages = json.path("metadata").path("pages").isNumber() ? json.path("metadata").path("pages").asInt() : null;
                chapters = json.path("chapters").size();
                quiz = json.path("quiz").size();
            } catch (Exception ignored) {
                // analyse illisible : détails non affichés
            }
        }
        User creator = c.getCreator();
        return new Submission(c.getId(), c.getTitle(), c.getDescription(),
                c.getCategoryLabel(),
                creator == null ? null : creator.getFullName(), creator == null ? null : creator.getEmail(),
                c.getPublicationStatus(), c.getPublicationComment(), c.getSubmittedAt(), c.getReviewedAt(),
                c.getReviewedByName(),
                analysis.map(CourseAiAnalysis::getTitle).orElse(null),
                analysis.map(CourseAiAnalysis::getShortSummary).orElse(null),
                analysis.map(CourseAiAnalysis::getLanguage).orElse(null),
                analysis.map(CourseAiAnalysis::getConfidence).orElse(null),
                pages, chapters, quiz);
    }
}
