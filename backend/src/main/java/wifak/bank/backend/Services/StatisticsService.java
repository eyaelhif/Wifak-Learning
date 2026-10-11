package wifak.bank.backend.Services;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import wifak.bank.backend.Repositories.CourseRepository;
import wifak.bank.backend.Repositories.CourseReviewRepository;
import wifak.bank.backend.Repositories.EnrollmentRepository;
import wifak.bank.backend.Repositories.LoginEventRepository;
import wifak.bank.backend.Repositories.PointTransactionRepository;
import wifak.bank.backend.Repositories.UserRepository;
import wifak.bank.backend.entities.Course;
import wifak.bank.backend.entities.CourseReview;
import wifak.bank.backend.entities.Enrollment;
import wifak.bank.backend.entities.LoginEvent;
import wifak.bank.backend.entities.PointTransaction;
import wifak.bank.backend.entities.Profil;
import wifak.bank.backend.entities.User;

import java.time.LocalDate;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.function.Function;
import java.util.stream.Collectors;

/**
 * Statistiques de l'application (page « Statistiques » du backoffice) et
 * statistiques détaillées d'un utilisateur (bouton « Statistiques » de la
 * liste des utilisateurs).
 *
 * Sources : connexions (LoginEvent), progression dans les cours (Enrollment :
 * temps passé, avancement, quiz), avis (CourseReview), points
 * (PointTransaction) et cours (Course, statut de publication).
 */
@Service
@Transactional(readOnly = true)
public class StatisticsService {

    public static final int DAYS = 30;

    // ── Réponses ──────────────────────────────────────────────────────
    public record DayValue(LocalDate date, long value) {}

    public record Overview(Kpis kpis, Map<String, List<DayValue>> daily, List<CourseRow> courses,
                           List<CategoryRow> categories, List<UserRow> users, Map<String, Long> publication,
                           LocalDateTime generatedAt, List<CalendarEvent> events, Map<String, Long> loginsByDay,
                           CourseProgressSplit courseProgress) {}

    /**
     * Avancement dans les cours publiés, pour chaque couple (apprenant actif,
     * cours publié) : pas commencé, en cours ou terminé.
     */
    public record CourseProgressSplit(long notStarted, long inProgress, long completed, int learners,
                                      int publishedCourses) {}

    /**
     * Événement daté affiché dans le calendrier de la page Statistiques :
     * USER_CREATED, COURSE_CREATED, COURSE_SUBMITTED, COURSE_PUBLISHED,
     * COURSE_COMPLETED ou REVIEW.
     */
    public record CalendarEvent(LocalDateTime date, String type, String title, String detail,
                                Long courseId, Long userId) {}

    /** Période couverte par le calendrier (jours). */
    public static final int CALENDAR_DAYS = 365;

    public record Kpis(long totalUsers, long activeAccounts, long learners, long activeUsers7d, long activeUsers30d,
                       long loginsToday, long logins30d, long totalCourses, long publishedCourses, long pendingCourses,
                       long enrollments, long completions, int completionRate, long learningSeconds,
                       long avgLearningSecondsPerLearner, long quizAnswered, long quizCorrect, Integer quizSuccessRate,
                       long reviews, Double averageRating, long totalPoints) {}

    public record CourseRow(Long id, String title, String category, String status, String creatorFullName,
                            int learners, int completed, int completionRate, long timeSpentSeconds,
                            Integer averageProgress, Double averageRating, long ratingCount, Integer quizSuccessRate) {}

    public record CategoryRow(String name, int courses, int learners, int completed) {}

    public record UserRow(Long id, String fullName, String email, boolean active, String profils,
                          LocalDateTime lastLoginAt, long loginCount, long logins30d, long timeSpentSeconds,
                          int coursesStarted, int coursesCompleted, Integer averageProgress, Integer quizSuccessRate,
                          long points, LocalDateTime lastActivityAt) {}

    public record UserStatistics(UserIdentity user, UserKpis kpis, Map<String, List<DayValue>> daily,
                                 List<UserCourseRow> courses, List<LocalDateTime> recentLogins,
                                 List<PointsService.PointEntry> recentActivity, List<UserReviewRow> reviews,
                                 List<CourseRow> createdCourses, PointsService.Level level,
                                 Map<String, Long> pointsByType) {}

    public record UserIdentity(Long id, String fullName, String email, String role, List<String> profils,
                               boolean active, LocalDateTime createdAt, LocalDateTime lastLoginAt) {}

    public record UserKpis(long loginCount, long logins30d, int activeDays30d, long timeSpentSeconds,
                           long avgTimePerCourseSeconds, int coursesStarted, int coursesCompleted, int coursesInProgress,
                           Integer averageProgress, long quizAnswered, long quizCorrect, Integer quizSuccessRate,
                           int reviews, Double averageRatingGiven, long points, long pointsThisMonth, int streakDays,
                           int coursesCreated, int learnersOnMyCourses, LocalDateTime lastActivityAt) {}

    public record UserCourseRow(Long courseId, String title, String category, int progress, boolean completed,
                                long timeSpentSeconds, Integer quizAnswered, Integer quizCorrect, Integer quizTotal,
                                Integer quizScore, Integer myRating, LocalDateTime enrolledAt,
                                LocalDateTime lastAccessedAt, LocalDateTime completedAt) {}

    public record UserReviewRow(Long courseId, String courseTitle, Integer rating, String comment,
                                LocalDateTime date) {}

    private final UserRepository userRepository;
    private final CourseRepository courseRepository;
    private final EnrollmentRepository enrollmentRepository;
    private final CourseReviewRepository reviewRepository;
    private final PointTransactionRepository pointRepository;
    private final LoginEventRepository loginRepository;
    private final PointsService pointsService;

    public StatisticsService(UserRepository userRepository, CourseRepository courseRepository,
                             EnrollmentRepository enrollmentRepository, CourseReviewRepository reviewRepository,
                             PointTransactionRepository pointRepository, LoginEventRepository loginRepository,
                             PointsService pointsService) {
        this.userRepository = userRepository;
        this.courseRepository = courseRepository;
        this.enrollmentRepository = enrollmentRepository;
        this.reviewRepository = reviewRepository;
        this.pointRepository = pointRepository;
        this.loginRepository = loginRepository;
        this.pointsService = pointsService;
    }

    // ══ Vue d'ensemble de l'application ══════════════════════════════
    public Overview overview() {
        LocalDateTime now = LocalDateTime.now();
        LocalDate today = now.toLocalDate();
        LocalDateTime since30 = today.minusDays(DAYS - 1L).atStartOfDay();
        LocalDateTime since7 = today.minusDays(6).atStartOfDay();

        List<User> users = userRepository.findAll();
        List<Course> courses = courseRepository.findAll();
        List<Enrollment> enrollments = enrollmentRepository.findAll();
        List<CourseReview> reviews = reviewRepository.findAll();
        List<PointTransaction> points = pointRepository.findAll();
        List<LocalDateTime> logins30 = loginRepository.datesSince(since30);

        Map<Long, Long> loginCounts = toCountMap(loginRepository.countsByUser());
        Map<Long, Long> loginCounts30 = toCountMap(loginRepository.countsByUserSince(since30));
        Map<Long, Long> pointTotals = pointsService.totalsByUser();
        Map<Long, List<Enrollment>> byUser = enrollments.stream()
                .filter(e -> e.getUser() != null)
                .collect(Collectors.groupingBy(e -> e.getUser().getId()));
        Map<Long, List<Enrollment>> byCourse = enrollments.stream()
                .filter(e -> e.getCourse() != null)
                .collect(Collectors.groupingBy(e -> e.getCourse().getId()));
        Map<Long, List<CourseReview>> reviewsByCourse = reviews.stream()
                .filter(r -> r.getCourse() != null)
                .collect(Collectors.groupingBy(r -> r.getCourse().getId()));

        // Utilisateurs actifs = connectés OU ayant suivi un cours sur la période.
        Set<Long> active7 = new HashSet<>();
        Set<Long> active30 = new HashSet<>();
        for (User u : users) {
            LocalDateTime last = lastActivity(u, byUser.getOrDefault(u.getId(), List.of()));
            if (last != null && !last.isBefore(since7)) active7.add(u.getId());
            if (last != null && !last.isBefore(since30)) active30.add(u.getId());
        }

        long completions = enrollments.stream().filter(this::isCompleted).count();
        long learningSeconds = enrollments.stream().mapToLong(this::seconds).sum();
        long quizAnswered = enrollments.stream().mapToLong(e -> nz(e.getQuizAnswered())).sum();
        long quizCorrect = enrollments.stream().mapToLong(e -> nz(e.getQuizCorrect())).sum();
        long learners = byUser.size();
        Double avgRating = reviews.isEmpty() ? null
                : round1(reviews.stream().mapToInt(r -> nz(r.getRating())).average().orElse(0));

        Kpis kpis = new Kpis(
                users.size(),
                users.stream().filter(u -> !Boolean.FALSE.equals(u.getActive())).count(),
                learners,
                active7.size(),
                active30.size(),
                logins30.stream().filter(d -> d.toLocalDate().equals(today)).count(),
                logins30.size(),
                courses.size(),
                courses.stream().filter(c -> "PUBLISHED".equals(c.getPublicationStatus())).count(),
                courses.stream().filter(c -> "PENDING_REVIEW".equals(c.getPublicationStatus())).count(),
                enrollments.size(),
                completions,
                percent(completions, enrollments.size()),
                learningSeconds,
                learners == 0 ? 0 : learningSeconds / learners,
                quizAnswered,
                quizCorrect,
                quizAnswered == 0 ? null : percent(quizCorrect, quizAnswered),
                reviews.size(),
                avgRating,
                points.stream().mapToLong(p -> nz(p.getPoints())).sum()
        );

        Map<String, List<DayValue>> daily = new LinkedHashMap<>();
        daily.put("logins", series(today, logins30, Function.identity(), d -> 1L));
        daily.put("activeLearners", distinctPerDay(today, enrollments.stream()
                .filter(e -> e.getLastAccessedAt() != null && e.getUser() != null)
                .collect(Collectors.toList())));
        daily.put("enrollments", series(today, enrollments, Enrollment::getEnrolledAt, e -> 1L));
        daily.put("completions", series(today, enrollments.stream().filter(this::isCompleted).toList(),
                Enrollment::getCompletedAt, e -> 1L));
        daily.put("points", series(today, points, PointTransaction::getCreatedAt, p -> (long) nz(p.getPoints())));

        List<CourseRow> courseRows = courses.stream()
                .map(c -> courseRow(c, byCourse.getOrDefault(c.getId(), List.of()),
                        reviewsByCourse.getOrDefault(c.getId(), List.of())))
                .sorted(Comparator.comparingInt(CourseRow::learners).reversed()
                        .thenComparing(CourseRow::timeSpentSeconds, Comparator.reverseOrder()))
                .toList();

        Map<String, int[]> cats = new LinkedHashMap<>();
        for (Course c : courses) {
            String name = c.getCategoryLabel() == null ? "Autre" : c.getCategoryLabel();
            int[] v = cats.computeIfAbsent(name, k -> new int[3]);
            List<Enrollment> ce = byCourse.getOrDefault(c.getId(), List.of());
            v[0]++;
            v[1] += ce.size();
            v[2] += (int) ce.stream().filter(this::isCompleted).count();
        }
        List<CategoryRow> categories = cats.entrySet().stream()
                .map(e -> new CategoryRow(e.getKey(), e.getValue()[0], e.getValue()[1], e.getValue()[2]))
                .sorted(Comparator.comparingInt(CategoryRow::learners).reversed().thenComparing(CategoryRow::courses, Comparator.reverseOrder()))
                .toList();

        List<UserRow> userRows = users.stream().map(u -> {
            List<Enrollment> ue = byUser.getOrDefault(u.getId(), List.of());
            long answered = ue.stream().mapToLong(e -> nz(e.getQuizAnswered())).sum();
            long correct = ue.stream().mapToLong(e -> nz(e.getQuizCorrect())).sum();
            return new UserRow(u.getId(), u.getFullName(), u.getEmail(), !Boolean.FALSE.equals(u.getActive()),
                    profilNames(u), u.getLastLoginAt(),
                    loginCounts.getOrDefault(u.getId(), 0L), loginCounts30.getOrDefault(u.getId(), 0L),
                    ue.stream().mapToLong(this::seconds).sum(), ue.size(),
                    (int) ue.stream().filter(this::isCompleted).count(), averageProgress(ue),
                    answered == 0 ? null : percent(correct, answered),
                    pointTotals.getOrDefault(u.getId(), 0L), lastActivity(u, ue));
        }).sorted(Comparator.comparingLong(UserRow::timeSpentSeconds).reversed()
                .thenComparing(UserRow::loginCount, Comparator.reverseOrder())).toList();

        Map<String, Long> publication = new LinkedHashMap<>();
        for (String s : List.of("DRAFT", "PENDING_REVIEW", "PUBLISHED", "CHANGES_REQUESTED", "REJECTED")) {
            publication.put(s, courses.stream()
                    .filter(c -> s.equals(c.getPublicationStatus() == null ? "DRAFT" : c.getPublicationStatus()))
                    .count());
        }

        // ── Calendrier : événements datés et connexions par jour (12 derniers mois) ──
        LocalDateTime sinceCalendar = today.minusDays(CALENDAR_DAYS - 1L).atStartOfDay();
        List<CalendarEvent> events = calendarEvents(users, courses, enrollments, reviews, sinceCalendar);
        Map<String, Long> loginsByDay = new java.util.TreeMap<>(); // « 2026-10-06 » -> nombre
        for (LocalDateTime d : loginRepository.datesSince(sinceCalendar)) {
            loginsByDay.merge(d.toLocalDate().toString(), 1L, Long::sum);
        }

        // ── Avancement : (apprenants actifs non administrateurs) × (cours publiés) ──
        Set<Long> publishedIds = courses.stream()
                .filter(c -> "PUBLISHED".equals(c.getPublicationStatus()))
                .map(Course::getId).collect(Collectors.toSet());
        Set<Long> learnerIds = users.stream()
                .filter(u -> !Boolean.FALSE.equals(u.getActive()))
                .filter(u -> u.getRole() == null || !"ADMIN".equals(u.getRole().name()))
                .map(User::getId).collect(Collectors.toSet());
        long inProgressPairs = 0;
        long completedPairs = 0;
        for (Enrollment e : enrollments) {
            if (e.getUser() == null || e.getCourse() == null
                    || !learnerIds.contains(e.getUser().getId()) || !publishedIds.contains(e.getCourse().getId())) {
                continue;
            }
            if (isCompleted(e)) {
                completedPairs++;
            } else if (nz(e.getProgress()) > 0 || e.getLastAccessedAt() != null) {
                inProgressPairs++;
            }
        }
        long allPairs = (long) learnerIds.size() * publishedIds.size();
        CourseProgressSplit split = new CourseProgressSplit(Math.max(0, allPairs - inProgressPairs - completedPairs),
                inProgressPairs, completedPairs, learnerIds.size(), publishedIds.size());

        return new Overview(kpis, daily, courseRows, categories, userRows, publication, now, events, loginsByDay, split);
    }

    private List<CalendarEvent> calendarEvents(List<User> users, List<Course> courses, List<Enrollment> enrollments,
                                               List<CourseReview> reviews, LocalDateTime since) {
        List<CalendarEvent> events = new java.util.ArrayList<>();
        for (User u : users) {
            if (u.getCreatedAt() != null && !u.getCreatedAt().isBefore(since)) {
                events.add(new CalendarEvent(u.getCreatedAt(), "USER_CREATED", "Nouveau compte",
                        u.getFullName(), null, u.getId()));
            }
        }
        for (Course c : courses) {
            String by = c.getCreator() == null ? "" : " par " + c.getCreator().getFullName();
            if (c.getCreatedAt() != null && !c.getCreatedAt().isBefore(since)) {
                events.add(new CalendarEvent(c.getCreatedAt(), "COURSE_CREATED", "Cours créé",
                        "« " + c.getTitle() + " »" + by, c.getId(), null));
            }
            if (c.getSubmittedAt() != null && !c.getSubmittedAt().isBefore(since)) {
                events.add(new CalendarEvent(c.getSubmittedAt(), "COURSE_SUBMITTED", "Soumis pour validation",
                        "« " + c.getTitle() + " »" + by, c.getId(), null));
            }
            if (c.getPublishedAt() != null && !c.getPublishedAt().isBefore(since)) {
                events.add(new CalendarEvent(c.getPublishedAt(), "COURSE_PUBLISHED", "Cours publié",
                        "« " + c.getTitle() + " »", c.getId(), null));
            }
        }
        for (Enrollment e : enrollments) {
            if (isCompleted(e) && e.getCompletedAt() != null && !e.getCompletedAt().isBefore(since)
                    && e.getUser() != null && e.getCourse() != null) {
                events.add(new CalendarEvent(e.getCompletedAt(), "COURSE_COMPLETED", "Cours terminé",
                        e.getUser().getFullName() + " — « " + e.getCourse().getTitle() + " »",
                        e.getCourse().getId(), e.getUser().getId()));
            }
        }
        for (CourseReview r : reviews) {
            LocalDateTime date = r.getCreatedAt() != null ? r.getCreatedAt() : r.getUpdatedAt();
            if (date != null && !date.isBefore(since) && r.getUser() != null && r.getCourse() != null) {
                events.add(new CalendarEvent(date, "REVIEW", "Nouvel avis (" + nz(r.getRating()) + "/5)",
                        r.getUser().getFullName() + " — « " + r.getCourse().getTitle() + " »",
                        r.getCourse().getId(), r.getUser().getId()));
            }
        }
        events.sort(Comparator.comparing(CalendarEvent::date).reversed());
        return events.size() > 800 ? events.subList(0, 800) : events;
    }

    // ══ Statistiques d'un utilisateur ════════════════════════════════
    public UserStatistics forUser(Long userId) {
        User u = userRepository.findById(userId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Utilisateur introuvable."));
        LocalDate today = LocalDate.now();
        LocalDateTime since30 = today.minusDays(DAYS - 1L).atStartOfDay();

        List<Enrollment> ue = enrollmentRepository.findByUserId(userId);
        List<LocalDateTime> logins30 = loginRepository.datesForUserSince(userId, since30);
        List<CourseReview> myReviews = reviewRepository.findByUserId(userId);
        Map<Long, Integer> myRatings = myReviews.stream().filter(r -> r.getCourse() != null)
                .collect(Collectors.toMap(r -> r.getCourse().getId(), r -> nz(r.getRating()), (a, b) -> a));
        PointsService.PointsSummary pts = pointsService.getSummaryForUser(u);

        long timeSpent = ue.stream().mapToLong(this::seconds).sum();
        int completed = (int) ue.stream().filter(this::isCompleted).count();
        long answered = ue.stream().mapToLong(e -> nz(e.getQuizAnswered())).sum();
        long correct = ue.stream().mapToLong(e -> nz(e.getQuizCorrect())).sum();

        // Jours actifs : jours avec une connexion ou un accès à un cours.
        Set<LocalDate> activeDays = new HashSet<>();
        logins30.forEach(d -> activeDays.add(d.toLocalDate()));
        ue.stream().map(Enrollment::getLastAccessedAt).filter(Objects::nonNull)
                .filter(d -> !d.isBefore(since30)).forEach(d -> activeDays.add(d.toLocalDate()));

        List<Course> created = courseRepository.findByCreatorId(userId);
        List<CourseRow> createdRows = created.stream().map(c -> courseRow(c,
                enrollmentRepository.findByCourseId(c.getId()),
                reviewRepository.findByCourseIdOrderByUpdatedAtDesc(c.getId()))).toList();

        UserKpis kpis = new UserKpis(
                loginRepository.countByUserId(userId),
                logins30.size(),
                activeDays.size(),
                timeSpent,
                ue.isEmpty() ? 0 : timeSpent / ue.size(),
                ue.size(),
                completed,
                ue.size() - completed,
                averageProgress(ue),
                answered,
                correct,
                answered == 0 ? null : percent(correct, answered),
                myReviews.size(),
                myReviews.isEmpty() ? null : round1(myReviews.stream().mapToInt(r -> nz(r.getRating())).average().orElse(0)),
                pts.total(),
                pts.thisMonth(),
                pts.streakDays(),
                created.size(),
                createdRows.stream().mapToInt(CourseRow::learners).sum(),
                lastActivity(u, ue)
        );

        Map<String, List<DayValue>> daily = new LinkedHashMap<>();
        daily.put("logins", series(today, logins30, Function.identity(), d -> 1L));
        List<PointTransaction> myPoints = pointRepository.findByUserIdAndCreatedAtGreaterThanEqual(userId, since30);
        daily.put("points", series(today, myPoints, PointTransaction::getCreatedAt, p -> (long) nz(p.getPoints())));
        daily.put("courseAccess", series(today, ue, Enrollment::getLastAccessedAt, e -> 1L));

        List<UserCourseRow> courseRows = ue.stream()
                .sorted(Comparator.comparing(Enrollment::getLastAccessedAt, Comparator.nullsLast(Comparator.reverseOrder())))
                .map(e -> {
                    Course c = e.getCourse();
                    Integer score = e.getQuizTotal() != null && e.getQuizTotal() > 0 && nz(e.getQuizAnswered()) > 0
                            ? percent(nz(e.getQuizCorrect()), e.getQuizTotal()) : null;
                    return new UserCourseRow(c == null ? null : c.getId(), c == null ? "Cours supprimé" : c.getTitle(),
                            c == null ? null : c.getCategoryLabel(), progressOf(e), isCompleted(e), seconds(e),
                            e.getQuizAnswered(), e.getQuizCorrect(), e.getQuizTotal(), score,
                            c == null ? null : myRatings.get(c.getId()),
                            e.getEnrolledAt(), e.getLastAccessedAt(), e.getCompletedAt());
                }).toList();

        List<UserReviewRow> reviewRows = myReviews.stream()
                .sorted(Comparator.comparing(CourseReview::getUpdatedAt, Comparator.nullsLast(Comparator.reverseOrder())))
                .map(r -> new UserReviewRow(r.getCourse() == null ? null : r.getCourse().getId(),
                        r.getCourse() == null ? "Cours supprimé" : r.getCourse().getTitle(), r.getRating(),
                        r.getComment(), r.getUpdatedAt() != null ? r.getUpdatedAt() : r.getCreatedAt()))
                .toList();

        List<LocalDateTime> recentLogins = loginRepository.findTop20ByUserIdOrderByCreatedAtDesc(userId).stream()
                .map(LoginEvent::getCreatedAt).toList();

        Map<String, Long> byType = new LinkedHashMap<>();
        for (Object[] row : pointRepository.totalsByTypeForUser(userId)) {
            byType.put(String.valueOf(row[0]), row[1] == null ? 0L : ((Number) row[1]).longValue());
        }

        UserIdentity identity = new UserIdentity(u.getId(), u.getFullName(), u.getEmail(),
                u.getRole() == null ? null : u.getRole().name(),
                u.getProfils().stream().map(Profil::getName).sorted().toList(),
                !Boolean.FALSE.equals(u.getActive()), u.getCreatedAt(), u.getLastLoginAt());

        List<PointsService.PointEntry> recent = pts.recent() == null ? List.of() : pts.recent();
        return new UserStatistics(identity, kpis, daily, courseRows, recentLogins, recent,
                reviewRows, createdRows, pts.level(), byType);
    }

    // ── Outils ────────────────────────────────────────────────────────
    private CourseRow courseRow(Course c, List<Enrollment> ce, List<CourseReview> cr) {
        int completed = (int) ce.stream().filter(this::isCompleted).count();
        long answered = ce.stream().mapToLong(e -> nz(e.getQuizAnswered())).sum();
        long correct = ce.stream().mapToLong(e -> nz(e.getQuizCorrect())).sum();
        Double rating = cr.isEmpty() ? null : round1(cr.stream().mapToInt(r -> nz(r.getRating())).average().orElse(0));
        return new CourseRow(c.getId(), c.getTitle(), c.getCategoryLabel(),
                c.getPublicationStatus() == null ? "DRAFT" : c.getPublicationStatus(),
                c.getCreator() == null ? null : c.getCreator().getFullName(),
                ce.size(), completed, percent(completed, ce.size()),
                ce.stream().mapToLong(this::seconds).sum(), averageProgress(ce),
                rating, cr.size(), answered == 0 ? null : percent(correct, answered));
    }

    /** Valeur par jour sur les 30 derniers jours (jours sans valeur = 0). */
    private <T> List<DayValue> series(LocalDate today, List<T> items, Function<T, LocalDateTime> date,
                                      Function<T, Long> value) {
        Map<LocalDate, Long> sums = new HashMap<>();
        LocalDate first = today.minusDays(DAYS - 1L);
        for (T item : items) {
            LocalDateTime d = date.apply(item);
            if (d == null) continue;
            LocalDate day = d.toLocalDate();
            if (day.isBefore(first) || day.isAfter(today)) continue;
            sums.merge(day, value.apply(item), Long::sum);
        }
        List<DayValue> out = new ArrayList<>(DAYS);
        for (int i = 0; i < DAYS; i++) {
            LocalDate day = first.plusDays(i);
            out.add(new DayValue(day, sums.getOrDefault(day, 0L)));
        }
        return out;
    }

    /** Nombre d'apprenants distincts ayant ouvert un cours chaque jour (dernier accès connu). */
    private List<DayValue> distinctPerDay(LocalDate today, List<Enrollment> items) {
        Map<LocalDate, Set<Long>> perDay = new HashMap<>();
        for (Enrollment e : items) {
            perDay.computeIfAbsent(e.getLastAccessedAt().toLocalDate(), k -> new HashSet<>()).add(e.getUser().getId());
        }
        LocalDate first = today.minusDays(DAYS - 1L);
        List<DayValue> out = new ArrayList<>(DAYS);
        for (int i = 0; i < DAYS; i++) {
            LocalDate day = first.plusDays(i);
            out.add(new DayValue(day, perDay.getOrDefault(day, Set.of()).size()));
        }
        return out;
    }

    private LocalDateTime lastActivity(User u, List<Enrollment> ue) {
        LocalDateTime last = u.getLastLoginAt();
        for (Enrollment e : ue) {
            LocalDateTime d = e.getLastAccessedAt();
            if (d != null && (last == null || d.isAfter(last))) last = d;
        }
        return last;
    }

    private boolean isCompleted(Enrollment e) {
        return e.getCompletedAt() != null || nz(e.getProgress()) >= 100;
    }

    private int progressOf(Enrollment e) {
        return isCompleted(e) ? 100 : Math.max(0, Math.min(100, nz(e.getProgress())));
    }

    private Integer averageProgress(List<Enrollment> list) {
        if (list.isEmpty()) return null;
        return (int) Math.round(list.stream().mapToInt(this::progressOf).average().orElse(0));
    }

    /** Temps passé (secondes) ; anciennes inscriptions : minutes × 60. */
    private long seconds(Enrollment e) {
        if (e.getTimeSpentSeconds() != null && e.getTimeSpentSeconds() > 0) return e.getTimeSpentSeconds();
        return nz(e.getTimeSpentMinutes()) * 60L;
    }

    private static String profilNames(User u) {
        return u.getProfils().stream().map(Profil::getName).sorted().collect(Collectors.joining(", "));
    }

    private static Map<Long, Long> toCountMap(List<Object[]> rows) {
        Map<Long, Long> map = new HashMap<>();
        for (Object[] row : rows) {
            if (row[0] != null) map.put(((Number) row[0]).longValue(), row[1] == null ? 0L : ((Number) row[1]).longValue());
        }
        return map;
    }

    private static int percent(long part, long total) {
        return total <= 0 ? 0 : (int) Math.round(100.0 * part / total);
    }

    private static double round1(double v) {
        return Math.round(v * 10) / 10.0;
    }

    private static int nz(Integer v) {
        return v == null ? 0 : v;
    }
}
