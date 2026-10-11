package wifak.bank.backend.Services;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import wifak.bank.backend.Repositories.PointTransactionRepository;
import wifak.bank.backend.entities.PointTransaction;
import wifak.bank.backend.entities.User;

import java.time.LocalDate;
import java.time.LocalDateTime;
import java.util.*;

/**
 * Système de points (gamification).
 *
 * Barème :
 *   - visite quotidienne de la plateforme ........ +5   (une fois par jour)
 *   - 7 jours de visite d'affilée .................. +20  (tous les 7 jours de série)
 *   - ouverture d'un nouveau cours ................. +10
 *   - bonne réponse au quiz d'un cours ............. +10  (une fois par question)
 *   - quiz réussi à 100 % .......................... +30
 *   - cours terminé (lu jusqu'au bout) ............. +50
 *   - avis laissé sur un cours ..................... +15
 *   - cours créé, validé et publié (formateur) ..... +100
 *
 * Chaque gain porte une clé unique : refaire la même action ne rapporte pas
 * de points une seconde fois.
 */
@Service
@Transactional
public class PointsService {

    public static final int DAILY_VISIT = 5;
    public static final int STREAK_7_DAYS = 20;
    public static final int COURSE_STARTED = 10;
    public static final int QUIZ_CORRECT = 10;
    public static final int QUIZ_PERFECT = 30;
    public static final int COURSE_COMPLETED = 50;
    public static final int REVIEW_POSTED = 15;
    public static final int COURSE_PUBLISHED = 100;
    public static final int COMMUNITY_POST = 5;
    public static final int COMMUNITY_REPLY = 2;

    /** Niveaux : seuil minimal de points et nom affiché. */
    private static final int[] LEVEL_THRESHOLDS = {0, 100, 300, 700, 1500};
    private static final String[] LEVEL_NAMES = {"Débutant", "Apprenant", "Confirmé", "Expert", "Maître"};

    public record PointEntry(Integer points, String type, String reason, Long courseId, LocalDateTime createdAt) {}

    public record Level(int index, String name, int min, Integer nextMin, String nextName, int progressToNext) {}

    public record Rule(String type, String label, int points) {}

    /**
     * Badge débloqué à partir d'un certain nombre de points (5 badges).
     * icon = classe Font Awesome, color = couleur de la charte Wifak Bank.
     */
    public record Badge(int index, String code, String name, String description, String icon, String color,
                        int min, boolean unlocked) {}

    public record PointsSummary(long total, long today, long thisMonth, int streakDays, Level level,
                                Map<String, Long> byType, List<PointEntry> recent, List<Rule> rules,
                                int earnedNow, Badge badge, Badge nextBadge, List<Badge> badges) {}

    /** Les 5 badges : code, nom, description, icône, couleur, seuil de points. */
    private static final Object[][] BADGES = {
            {"PIONNIER", "Pionnier", "Premiers pas sur Wifak Learning", "fa-seedling", "#808B8C", 50},
            {"ASSIDU", "Assidu", "Revient apprendre régulièrement", "fa-book-open", "#5F86BD", 200},
            {"PERFORMANT", "Performant", "Termine ses cours et réussit ses quiz", "fa-bolt", "#1C4E8B", 500},
            {"EXPERT", "Expert Wifak", "Une référence pour ses collègues", "fa-gem", "#1F436A", 1000},
            {"LEGENDE", "Légende", "Le plus haut niveau d'engagement", "fa-crown", "#CF293E", 2000}
    };

    private final PointTransactionRepository repository;
    private final CurrentUserService currentUserService;

    public PointsService(PointTransactionRepository repository, CurrentUserService currentUserService) {
        this.repository = repository;
        this.currentUserService = currentUserService;
    }

    /**
     * Attribue des points, une seule fois par `uniqueKey`.
     * @return les points réellement gagnés (0 si déjà obtenus)
     */
    public int award(User user, String type, int points, String reason, Long courseId, String uniqueKey) {
        if (user == null || points == 0) {
            return 0;
        }
        if (uniqueKey != null && repository.existsByUserIdAndUniqueKey(user.getId(), uniqueKey)) {
            return 0;
        }
        PointTransaction t = new PointTransaction();
        t.setUser(user);
        t.setPoints(points);
        t.setType(type);
        t.setReason(reason.length() > 255 ? reason.substring(0, 255) : reason);
        t.setCourseId(courseId);
        t.setUniqueKey(uniqueKey);
        repository.save(t);
        return points;
    }

    /** Visite quotidienne (appelée à l'ouverture du frontoffice). */
    public PointsSummary recordDailyVisit() {
        User me = currentUserService.getCurrentUser();
        LocalDate today = LocalDate.now();
        int earned = award(me, "DAILY_VISIT", DAILY_VISIT, "Visite quotidienne de la plateforme", null,
                "DAILY_VISIT:" + today);
        if (earned > 0) {
            int streak = streakDays(me.getId());
            if (streak > 0 && streak % 7 == 0) {
                earned += award(me, "STREAK", STREAK_7_DAYS, streak + " jours de visite d'affilée", null,
                        "STREAK:" + today);
            }
        }
        return summaryFor(me, earned);
    }

    @Transactional(readOnly = true)
    public PointsSummary getMySummary() {
        return summaryFor(currentUserService.getCurrentUser(), 0);
    }

    @Transactional(readOnly = true)
    public PointsSummary getSummaryForUser(User user) {
        return summaryFor(user, 0);
    }

    /** Total de points de chaque utilisateur (colonne « Points » du backoffice). */
    @Transactional(readOnly = true)
    public Map<Long, Long> totalsByUser() {
        Map<Long, Long> totals = new HashMap<>();
        for (Object[] row : repository.totalsByUser()) {
            totals.put(((Number) row[0]).longValue(), row[1] == null ? 0L : ((Number) row[1]).longValue());
        }
        return totals;
    }

    public Level levelFor(long total) {
        int index = 0;
        for (int i = 0; i < LEVEL_THRESHOLDS.length; i++) {
            if (total >= LEVEL_THRESHOLDS[i]) {
                index = i;
            }
        }
        boolean last = index == LEVEL_THRESHOLDS.length - 1;
        Integer nextMin = last ? null : LEVEL_THRESHOLDS[index + 1];
        int progress = last ? 100
                : (int) Math.round(100.0 * (total - LEVEL_THRESHOLDS[index]) / (nextMin - LEVEL_THRESHOLDS[index]));
        return new Level(index, LEVEL_NAMES[index], LEVEL_THRESHOLDS[index], nextMin,
                last ? null : LEVEL_NAMES[index + 1], Math.max(0, Math.min(100, progress)));
    }

    /** Tous les badges, avec pour chacun s'il est débloqué. */
    public List<Badge> badges(long total) {
        List<Badge> list = new java.util.ArrayList<>();
        for (int i = 0; i < BADGES.length; i++) {
            Object[] b = BADGES[i];
            int min = (Integer) b[5];
            list.add(new Badge(i, (String) b[0], (String) b[1], (String) b[2], (String) b[3], (String) b[4],
                    min, total >= min));
        }
        return list;
    }

    /** Badge actuel (le plus élevé débloqué), ou null avant le premier badge. */
    public Badge badgeFor(long total) {
        Badge current = null;
        for (Badge b : badges(total)) {
            if (b.unlocked()) {
                current = b;
            }
        }
        return current;
    }

    /** Prochain badge à débloquer, ou null quand tous le sont. */
    public Badge nextBadgeFor(long total) {
        return badges(total).stream().filter(b -> !b.unlocked()).findFirst().orElse(null);
    }

    public static List<Rule> rules() {
        return List.of(
                new Rule("DAILY_VISIT", "Visite quotidienne", DAILY_VISIT),
                new Rule("STREAK", "7 jours d'affilée", STREAK_7_DAYS),
                new Rule("COURSE_STARTED", "Commencer un cours", COURSE_STARTED),
                new Rule("QUIZ_CORRECT", "Bonne réponse au quiz", QUIZ_CORRECT),
                new Rule("QUIZ_PERFECT", "Quiz réussi à 100 %", QUIZ_PERFECT),
                new Rule("COURSE_COMPLETED", "Terminer un cours", COURSE_COMPLETED),
                new Rule("REVIEW_POSTED", "Laisser un avis", REVIEW_POSTED),
                new Rule("COURSE_PUBLISHED", "Cours publié (formateur)", COURSE_PUBLISHED),
                new Rule("COMMUNITY_POST", "Lancer une discussion", COMMUNITY_POST),
                new Rule("COMMUNITY_REPLY", "Répondre dans la communauté", COMMUNITY_REPLY));
    }

    private PointsSummary summaryFor(User user, int earnedNow) {
        Long userId = user.getId();
        long total = nz(repository.totalForUser(userId));
        long today = nz(repository.totalForUserSince(userId, LocalDate.now().atStartOfDay()));
        long month = nz(repository.totalForUserSince(userId, LocalDate.now().withDayOfMonth(1).atStartOfDay()));
        Map<String, Long> byType = new LinkedHashMap<>();
        for (Object[] row : repository.totalsByTypeForUser(userId)) {
            byType.put(String.valueOf(row[0]), row[1] == null ? 0L : ((Number) row[1]).longValue());
        }
        List<PointEntry> recent = repository.findTop15ByUserIdOrderByCreatedAtDesc(userId).stream()
                .map(t -> new PointEntry(t.getPoints(), t.getType(), t.getReason(), t.getCourseId(), t.getCreatedAt()))
                .toList();
        return new PointsSummary(total, today, month, streakDays(userId), levelFor(total), byType, recent,
                rules(), earnedNow, badgeFor(total), nextBadgeFor(total), badges(total));
    }

    /** Nombre de jours consécutifs (jusqu'à aujourd'hui ou hier) avec une visite. */
    private int streakDays(Long userId) {
        Set<LocalDate> days = new HashSet<>();
        for (PointTransaction t : repository.findByUserIdAndTypeOrderByCreatedAtDesc(userId, "DAILY_VISIT")) {
            days.add(t.getCreatedAt().toLocalDate());
        }
        LocalDate day = LocalDate.now();
        if (!days.contains(day)) {
            day = day.minusDays(1);
        }
        int streak = 0;
        while (days.contains(day)) {
            streak++;
            day = day.minusDays(1);
        }
        return streak;
    }

    private static long nz(Long value) {
        return value == null ? 0L : value;
    }
}
