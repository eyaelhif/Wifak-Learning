package wifak.bank.backend.Services;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import wifak.bank.backend.Repositories.CommunityPostRepository;
import wifak.bank.backend.Repositories.CourseAiAnalysisRepository;
import wifak.bank.backend.Repositories.CourseRepository;
import wifak.bank.backend.Repositories.CourseReviewRepository;
import wifak.bank.backend.Repositories.EnrollmentRepository;
import wifak.bank.backend.Repositories.UserAvatarRepository;
import wifak.bank.backend.Repositories.UserRepository;
import wifak.bank.backend.entities.CommunityPost;
import wifak.bank.backend.entities.Course;
import wifak.bank.backend.entities.CourseAiAnalysis;
import wifak.bank.backend.entities.Enrollment;
import wifak.bank.backend.entities.User;

import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.stream.Collectors;

/**
 * Espace « Communauté » du frontoffice : classement des apprenants,
 * meilleurs formateurs, discussions (sujets, réponses, « j'aime ») et
 * encart « À la une » de la page d'accueil.
 */
@Service
@Transactional
public class CommunityService {

    public static final List<String> TAGS = List.of(
            "Général", "Conformité", "Risques", "Crédit", "Service client", "Digital", "Management", "Entraide");

    // ── Réponses de l'API ─────────────────────────────────────────────
    public record Author(Long id, String fullName, String role, String level, long points, String avatarVersion,
                         PointsService.Badge badge) {}

    public record PostView(Long id, String title, String tag, String content, LocalDateTime createdAt,
                           Author author, int likes, boolean likedByMe, boolean canDelete,
                           Long parentId, String replyToName, int replyCount, List<PostView> replies) {}

    public record NewPost(String title, String tag, String content) {}

    public record NewReply(String content) {}

    public record LikeResult(Long postId, int likes, boolean liked) {}

    public record LearnerRank(int rank, Long id, String fullName, long points, String level, int levelIndex,
                              int coursesCompleted, int coursesStarted, String avatarVersion, boolean me,
                              PointsService.Badge badge) {}

    public record TeacherRank(int rank, Long id, String fullName, int publishedCourses, int learners,
                              int completions, Double averageRating, int reviews, String avatarVersion) {}

    public record Leaderboard(List<LearnerRank> learners, List<TeacherRank> teachers, LearnerRank myRank,
                              int activeLearnersThisWeek, int postsThisWeek, List<String> tags) {}

    public record HighlightCourse(Long id, String title, String category, String image, String summary,
                                  String creatorFullName, Double averageRating, int ratingCount, int learners,
                                  int completionRate, LocalDateTime publishedAt, boolean isNew) {}

    public record NewsItem(String type, String icon, String title, String detail, String link, LocalDateTime date) {}

    public record Highlights(List<NewsItem> news, List<HighlightCourse> topCourses, int newCoursesThisMonth,
                             int publishedCourses) {}

    private final CommunityPostRepository postRepository;
    private final UserRepository userRepository;
    private final CourseRepository courseRepository;
    private final EnrollmentRepository enrollmentRepository;
    private final CourseReviewRepository reviewRepository;
    private final CourseAiAnalysisRepository analysisRepository;
    private final UserAvatarRepository avatarRepository;
    private final CurrentUserService currentUserService;
    private final PointsService pointsService;

    public CommunityService(CommunityPostRepository postRepository, UserRepository userRepository,
                            CourseRepository courseRepository, EnrollmentRepository enrollmentRepository,
                            CourseReviewRepository reviewRepository, CourseAiAnalysisRepository analysisRepository,
                            UserAvatarRepository avatarRepository, CurrentUserService currentUserService,
                            PointsService pointsService) {
        this.postRepository = postRepository;
        this.userRepository = userRepository;
        this.courseRepository = courseRepository;
        this.enrollmentRepository = enrollmentRepository;
        this.reviewRepository = reviewRepository;
        this.analysisRepository = analysisRepository;
        this.avatarRepository = avatarRepository;
        this.currentUserService = currentUserService;
        this.pointsService = pointsService;
    }

    // ══════════════════════════ Discussions ══════════════════════════

    @Transactional(readOnly = true)
    public List<PostView> posts(String tag) {
        User me = currentUserService.getCurrentUser();
        Context ctx = context();
        return postRepository.findByParentIsNullOrderByCreatedAtDesc().stream()
                .filter(p -> tag == null || tag.isBlank() || tag.equalsIgnoreCase(p.getTag()))
                .limit(60)
                .map(p -> view(p, me, ctx, 0))
                .toList();
    }

    public PostView create(NewPost request) {
        User me = currentUserService.getCurrentUser();
        String content = clean(request == null ? null : request.content(), 3000);
        String title = clean(request == null ? null : request.title(), 150);
        if (title.length() < 5) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Donnez un titre à votre sujet (5 caractères minimum).");
        }
        if (content.length() < 5) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Votre message est trop court.");
        }
        String tag = request.tag() != null && TAGS.contains(request.tag()) ? request.tag() : "Général";
        CommunityPost post = new CommunityPost();
        post.setAuthor(me);
        post.setTitle(title);
        post.setTag(tag);
        post.setContent(content);
        postRepository.save(post);
        pointsService.award(me, "COMMUNITY_POST", PointsService.COMMUNITY_POST, "Nouveau sujet dans la communauté", null,
                "COMMUNITY_POST:" + post.getId());
        return view(post, me, context(), 0);
    }

    public PostView reply(Long postId, NewReply request) {
        User me = currentUserService.getCurrentUser();
        CommunityPost parent = find(postId);
        String content = clean(request == null ? null : request.content(), 3000);
        if (content.length() < 2) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Votre réponse est vide.");
        }
        CommunityPost reply = new CommunityPost();
        reply.setAuthor(me);
        reply.setParent(parent);
        reply.setContent(content);
        parent.getReplies().add(reply);
        postRepository.save(reply);
        pointsService.award(me, "COMMUNITY_REPLY", PointsService.COMMUNITY_REPLY, "Réponse dans la communauté", null,
                "COMMUNITY_REPLY:" + reply.getId());
        // On renvoie le sujet complet (avec la nouvelle réponse).
        return view(root(parent), me, context(), 0);
    }

    public LikeResult toggleLike(Long postId) {
        User me = currentUserService.getCurrentUser();
        CommunityPost post = find(postId);
        boolean liked;
        if (post.getLikedBy().contains(me.getId())) {
            post.getLikedBy().remove(me.getId());
            liked = false;
        } else {
            post.getLikedBy().add(me.getId());
            liked = true;
        }
        postRepository.save(post);
        return new LikeResult(post.getId(), post.getLikedBy().size(), liked);
    }

    public void delete(Long postId) {
        User me = currentUserService.getCurrentUser();
        CommunityPost post = find(postId);
        if (!canDelete(post, me)) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "Vous ne pouvez supprimer que vos propres messages.");
        }
        if (post.getParent() != null) {
            post.getParent().getReplies().remove(post);
        }
        post.getAuthor().getCommunityPosts().remove(post);
        postRepository.delete(post);
    }

    // ══════════════════════════ Classement ══════════════════════════

    @Transactional(readOnly = true)
    public Leaderboard leaderboard() {
        User me = currentUserService.getCurrentUser();
        Context ctx = context();
        List<Enrollment> enrollments = enrollmentRepository.findAll();
        Map<Long, List<Enrollment>> byUser = enrollments.stream().filter(e -> e.getUser() != null)
                .collect(Collectors.groupingBy(e -> e.getUser().getId()));

        // ── Apprenants : classés par points ──
        List<User> users = userRepository.findAll().stream()
                .filter(u -> !Boolean.FALSE.equals(u.getActive()))
                .sorted(Comparator.comparingLong((User u) -> ctx.points.getOrDefault(u.getId(), 0L)).reversed()
                        .thenComparing(User::getFullName, Comparator.nullsLast(Comparator.naturalOrder())))
                .toList();
        List<LearnerRank> ranked = new ArrayList<>();
        int rank = 0;
        for (User u : users) {
            long points = ctx.points.getOrDefault(u.getId(), 0L);
            if (points <= 0 && !Objects.equals(u.getId(), me.getId())) {
                continue;
            }
            rank++;
            List<Enrollment> ue = byUser.getOrDefault(u.getId(), List.of());
            PointsService.Level level = pointsService.levelFor(points);
            ranked.add(new LearnerRank(rank, u.getId(), u.getFullName(), points, level.name(), level.index(),
                    (int) ue.stream().filter(this::isCompleted).count(), ue.size(),
                    ctx.avatarVersion(u.getId()), Objects.equals(u.getId(), me.getId()), pointsService.badgeFor(points)));
        }
        LearnerRank myRank = ranked.stream().filter(LearnerRank::me).findFirst().orElse(null);

        // ── Formateurs : cours publiés, apprenants, réussite et notes ──
        Map<Long, List<Enrollment>> byCourse = enrollments.stream().filter(e -> e.getCourse() != null)
                .collect(Collectors.groupingBy(e -> e.getCourse().getId()));
        Map<Long, double[]> ratings = ratingStats();
        Map<Long, List<Course>> publishedByCreator = courseRepository.findAll().stream()
                .filter(c -> CoursePublicationService.PUBLISHED.equals(c.getPublicationStatus()) && c.getCreator() != null)
                .collect(Collectors.groupingBy(c -> c.getCreator().getId()));
        List<TeacherRank> teachers = new ArrayList<>();
        for (Map.Entry<Long, List<Course>> entry : publishedByCreator.entrySet()) {
            User teacher = entry.getValue().get(0).getCreator();
            int learners = 0;
            int completions = 0;
            double ratingSum = 0;
            int reviews = 0;
            for (Course c : entry.getValue()) {
                List<Enrollment> ce = byCourse.getOrDefault(c.getId(), List.of());
                learners += ce.size();
                completions += (int) ce.stream().filter(this::isCompleted).count();
                double[] r = ratings.get(c.getId());
                if (r != null) {
                    ratingSum += r[0] * r[1];
                    reviews += (int) r[1];
                }
            }
            Double average = reviews == 0 ? null : Math.round(ratingSum / reviews * 10.0) / 10.0;
            teachers.add(new TeacherRank(0, teacher.getId(), teacher.getFullName(), entry.getValue().size(),
                    learners, completions, average, reviews, ctx.avatarVersion(teacher.getId())));
        }
        // Score : satisfaction des apprenants, audience, réussite et nombre de cours.
        teachers.sort(Comparator.comparingDouble(this::teacherScore).reversed());
        List<TeacherRank> topTeachers = new ArrayList<>();
        for (int i = 0; i < Math.min(5, teachers.size()); i++) {
            TeacherRank t = teachers.get(i);
            topTeachers.add(new TeacherRank(i + 1, t.id(), t.fullName(), t.publishedCourses(), t.learners(),
                    t.completions(), t.averageRating(), t.reviews(), t.avatarVersion()));
        }

        LocalDateTime weekAgo = LocalDateTime.now().minusDays(7);
        Set<Long> activeThisWeek = new HashSet<>();
        for (Enrollment e : enrollments) {
            if (e.getUser() != null && e.getLastAccessedAt() != null && e.getLastAccessedAt().isAfter(weekAgo)) {
                activeThisWeek.add(e.getUser().getId());
            }
        }
        return new Leaderboard(ranked.stream().limit(10).toList(), topTeachers, myRank, activeThisWeek.size(),
                (int) postRepository.countByCreatedAtGreaterThanEqual(weekAgo), TAGS);
    }

    private double teacherScore(TeacherRank t) {
        double rating = t.averageRating() == null ? 3.0 : t.averageRating();
        return rating * 20 + t.learners() * 2 + t.completions() * 3 + t.publishedCourses() * 5;
    }

    // ══════════════════════════ À la une (accueil) ══════════════════════════

    @Transactional(readOnly = true)
    public Highlights highlights() {
        User me = currentUserService.getCurrentUser();
        LocalDateTime now = LocalDateTime.now();
        Map<Long, double[]> ratings = ratingStats();
        List<Enrollment> enrollments = enrollmentRepository.findAll();
        Map<Long, List<Enrollment>> byCourse = enrollments.stream().filter(e -> e.getCourse() != null)
                .collect(Collectors.groupingBy(e -> e.getCourse().getId()));
        List<Course> published = courseRepository.findAll().stream()
                .filter(c -> CoursePublicationService.PUBLISHED.equals(c.getPublicationStatus()))
                .toList();

        // ── Les 6 meilleurs cours : note des apprenants, audience, réussite ──
        List<HighlightCourse> top = published.stream().map(c -> {
                    List<Enrollment> ce = byCourse.getOrDefault(c.getId(), List.of());
                    double[] r = ratings.get(c.getId());
                    int completed = (int) ce.stream().filter(this::isCompleted).count();
                    LocalDateTime publishedAt = c.getPublishedAt() != null ? c.getPublishedAt() : c.getCreatedAt();
                    return new HighlightCourse(c.getId(), c.getTitle(), c.getCategoryLabel(), c.getImage(),
                            analysisRepository.findByCourseId(c.getId()).map(CourseAiAnalysis::getShortSummary)
                                    .orElse(c.getDescription()),
                            c.getCreator() == null ? null : c.getCreator().getFullName(),
                            r == null ? null : Math.round(r[0] * 10.0) / 10.0, r == null ? 0 : (int) r[1],
                            ce.size(), ce.isEmpty() ? 0 : Math.round(100f * completed / ce.size()), publishedAt,
                            publishedAt != null && publishedAt.isAfter(now.minusDays(14)));
                })
                .sorted(Comparator.comparingDouble(this::courseScore).reversed())
                .limit(6)
                .toList();

        // ── Nouveautés et informations importantes ──
        List<NewsItem> news = new ArrayList<>();
        List<Enrollment> mine = enrollments.stream()
                .filter(e -> e.getUser() != null && Objects.equals(e.getUser().getId(), me.getId()))
                .toList();
        mine.stream()
                .filter(e -> !isCompleted(e) && e.getCourse() != null && e.getLastAccessedAt() != null)
                .max(Comparator.comparing(Enrollment::getLastAccessedAt))
                .ifPresent(e -> news.add(new NewsItem("RESUME", "fa-play", "Reprenez votre cours",
                        "« " + e.getCourse().getTitle() + " » — " + (e.getProgress() == null ? 0 : e.getProgress())
                                + " % terminé", "/frontoffice/courses/" + e.getCourse().getId() + "/ai",
                        e.getLastAccessedAt())));

        Set<Long> started = mine.stream().filter(e -> e.getCourse() != null)
                .map(e -> e.getCourse().getId()).collect(Collectors.toSet());
        published.stream()
                .filter(c -> c.getPublishedAt() != null && c.getPublishedAt().isAfter(now.minusDays(30)))
                .sorted(Comparator.comparing(Course::getPublishedAt).reversed())
                .limit(3)
                .forEach(c -> news.add(new NewsItem("NEW_COURSE", "fa-wand-magic-sparkles", "Nouveau cours",
                        "« " + c.getTitle() + " »" + (c.getCategoryLabel() == null ? "" : " · " + c.getCategoryLabel())
                                + (started.contains(c.getId()) ? "" : " — à découvrir"),
                        "/frontoffice/courses/" + c.getId() + "/ai", c.getPublishedAt())));

        long myPoints = pointsService.totalsByUser().getOrDefault(me.getId(), 0L);
        PointsService.Level level = pointsService.levelFor(myPoints);
        if (level.nextMin() != null) {
            long missing = level.nextMin() - myPoints;
            news.add(new NewsItem("LEVEL", "fa-trophy", "Objectif niveau " + level.nextName(),
                    "Plus que " + missing + " point" + (missing > 1 ? "s" : "") + " pour passer au niveau supérieur.",
                    "/frontoffice/profile", null));
        }

        postRepository.findByParentIsNullOrderByCreatedAtDesc().stream()
                .filter(p -> p.getCreatedAt().isAfter(now.minusDays(14)))
                .max(Comparator.comparingInt((CommunityPost p) -> p.getReplies().size() * 2 + p.getLikedBy().size())
                        .thenComparing(CommunityPost::getCreatedAt))
                .ifPresent(p -> news.add(new NewsItem("DISCUSSION", "fa-comments", "Discussion à la une",
                        "« " + p.getTitle() + " » — " + countReplies(p) + " réponse" + (countReplies(p) > 1 ? "s" : ""),
                        "/frontoffice/community", p.getCreatedAt())));

        int newThisMonth = (int) published.stream()
                .filter(c -> c.getPublishedAt() != null && c.getPublishedAt().isAfter(now.minusDays(30))).count();
        return new Highlights(news.stream().limit(6).toList(), top, newThisMonth, published.size());
    }

    private double courseScore(HighlightCourse c) {
        double rating = c.averageRating() == null ? 3.0 : c.averageRating();
        return rating * 20 + Math.min(c.ratingCount(), 20) * 2 + c.learners() * 1.5 + c.completionRate() * 0.2
                + (c.isNew() ? 8 : 0);
    }

    // ══════════════════════════ Outils ══════════════════════════

    /** Données partagées pour construire les réponses (points, photos). */
    private final class Context {
        final Map<Long, Long> points = pointsService.totalsByUser();
        final Map<Long, String> avatars = new HashMap<>();

        Context() {
            for (Object[] row : avatarRepository.allUpdatedAt()) {
                avatars.put(((Number) row[0]).longValue(), row[1] == null ? "1" : row[1].toString());
            }
        }

        String avatarVersion(Long userId) {
            return avatars.get(userId);
        }
    }

    private Context context() {
        return new Context();
    }

    private PostView view(CommunityPost post, User me, Context ctx, int depth) {
        List<PostView> replies = post.getReplies().stream()
                .map(r -> view(r, me, ctx, depth + 1))
                .toList();
        return new PostView(post.getId(), post.getTitle(), post.getTag(), post.getContent(), post.getCreatedAt(),
                author(post.getAuthor(), ctx), post.getLikedBy().size(), post.getLikedBy().contains(me.getId()),
                canDelete(post, me), post.getParent() == null ? null : post.getParent().getId(),
                post.getParent() != null && post.getParent().getParent() != null
                        ? post.getParent().getAuthor().getFullName() : null,
                countReplies(post), replies);
    }

    private Author author(User u, Context ctx) {
        long points = ctx.points.getOrDefault(u.getId(), 0L);
        return new Author(u.getId(), u.getFullName(), roleOf(u), pointsService.levelFor(points).name(), points,
                ctx.avatarVersion(u.getId()), pointsService.badgeFor(points));
    }

    /** Rôle affiché à côté du nom : Administrateur, Formateur ou Apprenant. */
    private String roleOf(User u) {
        if (currentUserService.isAdmin(u)) {
            return "Administrateur";
        }
        boolean trainer = u.getProfils() != null && u.getProfils().stream()
                .map(p -> p.getName() == null ? "" : p.getName().trim().toUpperCase())
                .anyMatch(n -> n.equals("FORMATEUR") || n.equals("PROF") || n.equals("PROFESSEUR")
                        || n.equals("ENSEIGNANT") || n.equals("TUTEUR"));
        return trainer || currentUserService.hasAnyPermission(u, "CREATE_COURSE") ? "Formateur" : "Apprenant";
    }

    private boolean canDelete(CommunityPost post, User me) {
        return Objects.equals(post.getAuthor().getId(), me.getId()) || currentUserService.isAdmin(me);
    }

    private int countReplies(CommunityPost post) {
        int count = 0;
        for (CommunityPost r : post.getReplies()) {
            count += 1 + countReplies(r);
        }
        return count;
    }

    private CommunityPost root(CommunityPost post) {
        CommunityPost current = post;
        while (current.getParent() != null) {
            current = current.getParent();
        }
        return current;
    }

    private CommunityPost find(Long id) {
        return postRepository.findById(id)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Message introuvable."));
    }

    /** {idCours: [moyenne, nombre d'avis]} */
    private Map<Long, double[]> ratingStats() {
        Map<Long, double[]> stats = new HashMap<>();
        for (Object[] row : reviewRepository.ratingStatsByCourse()) {
            stats.put(((Number) row[0]).longValue(), new double[]{
                    row[1] == null ? 0 : ((Number) row[1]).doubleValue(),
                    row[2] == null ? 0 : ((Number) row[2]).doubleValue()});
        }
        return stats;
    }

    private boolean isCompleted(Enrollment e) {
        return e.getCompletedAt() != null || (e.getProgress() != null && e.getProgress() >= 100);
    }

    private static String clean(String value, int max) {
        if (value == null) {
            return "";
        }
        String v = value.replace("\r", "").trim();
        return v.length() > max ? v.substring(0, max) : v;
    }
}
