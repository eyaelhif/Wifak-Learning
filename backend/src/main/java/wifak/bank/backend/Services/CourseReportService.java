package wifak.bank.backend.Services;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.core.io.ClassPathResource;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import wifak.bank.backend.Repositories.ChapterRepository;
import wifak.bank.backend.Repositories.CourseAiAnalysisRepository;
import wifak.bank.backend.Repositories.CourseRepository;
import wifak.bank.backend.Services.CourseInsightsService.AiQuizQuestionStats;
import wifak.bank.backend.Services.CourseInsightsService.CourseInsights;
import wifak.bank.backend.Services.CourseInsightsService.LearnerRow;
import wifak.bank.backend.Services.CourseInsightsService.Summary;
import wifak.bank.backend.entities.Chapter;
import wifak.bank.backend.entities.Course;
import wifak.bank.backend.entities.CourseAiAnalysis;
import wifak.bank.backend.entities.User;

import javax.imageio.ImageIO;
import java.awt.image.BufferedImage;
import java.io.InputStream;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.Objects;
import java.util.Optional;

/**
 * Rapport PDF d'un cours destiné au département RH (bouton « Rapport PDF »
 * du backoffice) : fiche du cours, indicateurs, points d'attention, résumé,
 * mots-clés, chapitres, avancement et note des apprenants, liste des
 * participants, réussite au quiz et avis.
 */
@Service
@Transactional(readOnly = true)
public class CourseReportService {

    // Charte Wifak Learning
    private static final int NAVY = 0x1B2B5E;
    private static final int GOLD = 0xC9A84C;
    private static final int CRIMSON = 0xC0392B;
    private static final int TEAL = 0x2F7D78;
    private static final int AMBER = 0xE08A1E;
    private static final int INK = 0x171B2A;
    private static final int MUTED = 0x6B6D78;
    private static final int BORDER = 0xE2DED5;
    private static final int STONE = 0xF6F4EF;
    private static final int TRACK = 0xECEAE4;
    private static final int CHIP = 0xEDF0F7;
    private static final int WHITE = 0xFFFFFF;

    private static final float MARGIN = 40f;
    private static final float CONTENT_WIDTH = SimplePdf.PAGE_WIDTH - 2 * MARGIN;
    private static final float BOTTOM = SimplePdf.PAGE_HEIGHT - 58f;

    private static final DateTimeFormatter DATE = DateTimeFormatter.ofPattern("dd/MM/yyyy", Locale.FRANCE);
    private static final DateTimeFormatter DATE_TIME = DateTimeFormatter.ofPattern("dd/MM/yyyy 'à' HH:mm", Locale.FRANCE);

    private final CourseRepository courseRepository;
    private final CourseAiAnalysisRepository analysisRepository;
    private final ChapterRepository chapterRepository;
    private final CourseInsightsService insightsService;
    private final CurrentUserService currentUserService;
    private final ObjectMapper objectMapper;

    public CourseReportService(CourseRepository courseRepository,
                               CourseAiAnalysisRepository analysisRepository,
                               ChapterRepository chapterRepository,
                               CourseInsightsService insightsService,
                               CurrentUserService currentUserService,
                               ObjectMapper objectMapper) {
        this.courseRepository = courseRepository;
        this.analysisRepository = analysisRepository;
        this.chapterRepository = chapterRepository;
        this.insightsService = insightsService;
        this.currentUserService = currentUserService;
        this.objectMapper = objectMapper;
    }

    /** Un chapitre du cours tel qu'affiché dans le rapport. */
    private record ChapterLine(String title, String summary, List<String> subchapters) {}

    public byte[] buildReport(Long courseId) {
        User me = currentUserService.getCurrentUser();
        Course course = courseRepository.findById(courseId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Cours introuvable."));
        boolean isCreator = course.getCreator() != null && Objects.equals(course.getCreator().getId(), me.getId());
        if (!currentUserService.isAdmin(me) && !isCreator
                && !currentUserService.hasAnyPermission(me, "MANAGE_USERS", "VIEW_STATISTICS", "VALIDATE_CONTENT")) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "Vous n'avez pas accès au rapport de ce cours.");
        }

        CourseInsights insights = insightsService.getInsights(courseId);
        Optional<CourseAiAnalysis> analysis = analysisRepository.findByCourseId(courseId);
        JsonNode json = null;
        if (analysis.isPresent()) {
            try {
                json = objectMapper.readTree(analysis.get().getAnalysisJson());
            } catch (Exception ignored) {
                json = null; // analyse illisible : le rapport reste générable
            }
        }
        return new Report(course, insights, analysis.orElse(null), json, me).render();
    }

    // ═══════════════════════════════════════════════════════════════════
    //  Mise en page du rapport
    // ═══════════════════════════════════════════════════════════════════

    private final class Report {
        private final Course course;
        private final CourseInsights insights;
        private final CourseAiAnalysis analysis;
        private final JsonNode json;
        private final User author;
        private final SimplePdf pdf = new SimplePdf();
        private final LocalDateTime now = LocalDateTime.now();
        private float y;

        Report(Course course, CourseInsights insights, CourseAiAnalysis analysis, JsonNode json, User author) {
            this.course = course;
            this.insights = insights;
            this.analysis = analysis;
            this.json = json;
            this.author = author;
        }

        byte[] render() {
            header();
            titleBlock();
            courseSheet();
            keyFigures();
            attentionPoints();
            summaryAndKeywords();
            chapters();
            distributions();
            participants();
            quizQuestions();
            reviews();
            finishPages();
            return pdf.toBytes("Rapport de cours - " + course.getTitle());
        }

        // ── En-tête de la première page ──
        private void header() {
            BufferedImage logo = loadLogo();
            float textX = MARGIN;
            if (logo != null) {
                float h = 50f;
                float w = h * logo.getWidth() / logo.getHeight();
                pdf.image("Logo", logo, MARGIN, 30f, w, h);
                textX = MARGIN + w + 12f;
            }
            pdf.text(textX, 52f, "Wifak Learning", true, 15f, NAVY);
            pdf.text(textX, 67f, "Plateforme de formation de Wifak Bank", false, 8.5f, MUTED);

            float right = MARGIN + CONTENT_WIDTH;
            pdf.textRight(right, 46f, "RAPPORT DE COURS", true, 8.5f, GOLD);
            pdf.textRight(right, 59f, "Département des Ressources Humaines", false, 8.5f, INK);
            pdf.textRight(right, 71f, "Généré le " + now.format(DATE_TIME), false, 7.5f, MUTED);
            pdf.textRight(right, 82f, "par " + safe(author.getFullName(), author.getEmail()), false, 7.5f, MUTED);

            pdf.fillRect(MARGIN, 94f, CONTENT_WIDTH, 2f, NAVY);
            pdf.fillRect(MARGIN, 94f, 70f, 2f, GOLD);
            y = 122f;
        }

        // ── Titre du cours + statut ──
        private void titleBlock() {
            List<String> lines = pdf.wrap(course.getTitle(), true, 20f, CONTENT_WIDTH);
            for (int i = 0; i < Math.min(3, lines.size()); i++) {
                pdf.text(MARGIN, y + 4f, lines.get(i), true, 20f, NAVY);
                y += 24f;
            }
            String status = statusOf(course);
            String statusText = statusLabel(status);
            float pillW = pdf.width(statusText, true, 7.5f) + 16f;
            pdf.fillRoundRect(MARGIN, y - 2f, pillW, 15f, 7.5f, statusColor(status));
            pdf.text(MARGIN + 8f, y + 8.6f, statusText, true, 7.5f, WHITE);

            String meta = safe(course.getCategoryLabel(), "Sans catégorie")
                    + "   •   Formateur : " + (course.getCreator() == null ? "—" : course.getCreator().getFullName())
                    + "   •   Créé le " + date(course.getCreatedAt());
            pdf.text(MARGIN + pillW + 10f, y + 8.6f, pdf.ellipsize(meta, false, 9f, CONTENT_WIDTH - pillW - 10f), false, 9f, MUTED);
            y += 30f;
        }

        // ── Fiche d'identité du cours ──
        private void courseSheet() {
            sectionTitle("Fiche du cours", 140f);
            List<String[]> fields = new ArrayList<>();
            User creator = course.getCreator();
            fields.add(new String[]{"Catégorie", safe(course.getCategoryLabel(), "—")});
            fields.add(new String[]{"Formateur", creator == null ? "—"
                    : creator.getFullName() + (creator.getEmail() == null ? "" : "  (" + creator.getEmail() + ")")});
            fields.add(new String[]{"Date de création", date(course.getCreatedAt())});
            fields.add(new String[]{"Publication", publicationText()});
            fields.add(new String[]{"Validé par", course.getReviewedByName() == null ? "—"
                    : course.getReviewedByName() + (course.getReviewedAt() == null ? "" : " le " + date(course.getReviewedAt()))});
            fields.add(new String[]{"Support analysé", supportText()});
            fields.add(new String[]{"Contenu pédagogique", countsText()});
            fields.add(new String[]{"Langue du support", languageText()});

            float colW = (CONTENT_WIDTH - 24f) / 2f;
            int rows = (fields.size() + 1) / 2;
            float boxH = rows * 31f + 14f;
            ensureSpace(boxH);
            pdf.fillRoundRect(MARGIN, y, CONTENT_WIDTH, boxH, 6f, STONE);
            for (int i = 0; i < fields.size(); i++) {
                float x = MARGIN + 12f + (i % 2) * (colW + 12f);
                float rowY = y + 12f + (i / 2) * 31f;
                pdf.text(x, rowY + 8f, fields.get(i)[0].toUpperCase(Locale.FRANCE), true, 6.8f, MUTED);
                pdf.text(x, rowY + 21f, pdf.ellipsize(fields.get(i)[1], true, 9f, colW - 4f), true, 9f, INK);
            }
            y += boxH + 22f;
        }

        // ── Indicateurs clés (2 rangées de 4 tuiles) ──
        private void keyFigures() {
            sectionTitle("Indicateurs clés", 130f);
            Summary s = insights.summary();
            int visitors = s.visitors();
            long average = visitors == 0 ? 0 : s.totalStudySeconds() / visitors;
            LocalDateTime lastActivity = insights.learners().stream()
                    .map(LearnerRow::lastAccessedAt).filter(Objects::nonNull)
                    .max(Comparator.naturalOrder()).orElse(null);
            int quizQuestions = insights.aiQuiz() == null ? 0 : insights.aiQuiz().questionCount();

            String[][] tiles = {
                    {"Apprenants", String.valueOf(visitors), "ont consulté le cours"},
                    {"Cours terminé", String.valueOf(s.completed()), "taux de réussite : " + s.completionRate() + " %"},
                    {"En cours", String.valueOf(s.inProgress()), "progression moyenne : " + s.averageProgress() + " %"},
                    {"Temps de formation", duration(s.totalStudySeconds()), "en moyenne " + duration(average) + " / apprenant"},
                    {"Note moyenne", s.ratingCount() == 0 ? "—" : decimal(s.ratingAverage()) + " / 5",
                            s.ratingCount() + " avis"},
                    {"Score moyen au quiz", s.quizAverageScore() == null ? "—" : s.quizAverageScore() + " %",
                            s.quizParticipants() + " participant" + (s.quizParticipants() > 1 ? "s" : "")},
                    {"Questions de quiz", String.valueOf(quizQuestions), "générées par l'IA"},
                    {"Dernière activité", lastActivity == null ? "—" : date(lastActivity),
                            lastActivity == null ? "aucun accès" : relative(lastActivity)}
            };
            int[] accents = {NAVY, TEAL, GOLD, NAVY, GOLD, TEAL, NAVY, CRIMSON};
            float gap = 10f;
            float w = (CONTENT_WIDTH - 3 * gap) / 4f;
            float h = 60f;
            ensureSpace(2 * h + gap);
            for (int i = 0; i < tiles.length; i++) {
                float x = MARGIN + (i % 4) * (w + gap);
                float top = y + (i / 4) * (h + gap);
                pdf.fillRoundRect(x, top, w, h, 6f, BORDER);
                pdf.fillRoundRect(x + 0.8f, top + 0.8f, w - 1.6f, h - 1.6f, 5.5f, WHITE);
                pdf.fillRect(x + 0.8f, top + 10f, 2.5f, h - 20f, accents[i]);
                pdf.text(x + 11f, top + 16f, tiles[i][0].toUpperCase(Locale.FRANCE), true, 6.6f, MUTED);
                pdf.text(x + 11f, top + 37f, pdf.ellipsize(tiles[i][1], true, 16f, w - 18f), true, 16f, INK);
                pdf.text(x + 11f, top + 50f, pdf.ellipsize(tiles[i][2], false, 7.2f, w - 16f), false, 7.2f, MUTED);
            }
            y += 2 * h + gap + 22f;
        }

        // ── Points d'attention calculés pour les RH ──
        private void attentionPoints() {
            Summary s = insights.summary();
            List<String> points = new ArrayList<>();
            if (s.visitors() == 0) {
                points.add("Aucun collaborateur n'a encore consulté ce cours : pensez à le communiquer aux équipes concernées.");
            } else {
                points.add(s.completed() + " apprenant" + plural(s.completed()) + " sur " + s.visitors()
                        + " " + (s.completed() > 1 ? "ont" : "a") + " terminé le cours (" + s.completionRate() + " %).");
                List<String> inactive = insights.learners().stream()
                        .filter(l -> !l.completed() && l.lastAccessedAt() != null
                                && ChronoUnit.DAYS.between(l.lastAccessedAt(), now) >= 14)
                        .map(LearnerRow::fullName).toList();
                if (!inactive.isEmpty()) {
                    points.add(inactive.size() + " apprenant" + plural(inactive.size())
                            + " sans activité depuis plus de 14 jours, sans avoir terminé : "
                            + String.join(", ", inactive.subList(0, Math.min(5, inactive.size())))
                            + (inactive.size() > 5 ? "…" : "") + ".");
                }
                List<String> notStarted = insights.learners().stream()
                        .filter(l -> l.enrolledAt() != null && l.progress() == 0 && !l.completed())
                        .map(LearnerRow::fullName).toList();
                if (!notStarted.isEmpty()) {
                    points.add(notStarted.size() + " apprenant" + plural(notStarted.size())
                            + " inscrit" + plural(notStarted.size()) + " mais sans progression.");
                }
            }
            if (insights.aiQuiz() != null) {
                insights.aiQuiz().questions().stream()
                        .filter(q -> q.successRate() != null && q.answeredCount() > 0)
                        .min(Comparator.comparing(AiQuizQuestionStats::successRate))
                        .filter(q -> q.successRate() < 70)
                        .ifPresent(q -> points.add("Question du quiz la moins réussie (" + q.successRate()
                                + " % de bonnes réponses) : « " + shorten(q.question(), 110)
                                + " » — notion à renforcer."));
            }
            if (s.ratingCount() > 0) {
                points.add("Satisfaction : " + decimal(s.ratingAverage()) + " / 5 sur " + s.ratingCount() + " avis"
                        + (s.ratingAverage() >= 4 ? " — cours très apprécié." : s.ratingAverage() < 3
                        ? " — à revoir avec le formateur." : "."));
            }
            if (points.isEmpty()) {
                return;
            }
            sectionTitle("Points d'attention");
            for (String point : points) {
                List<String> lines = pdf.wrap(point, false, 9f, CONTENT_WIDTH - 16f);
                ensureSpace(lines.size() * 12.5f + 4f);
                pdf.fillRoundRect(MARGIN + 1f, y + 3.5f, 5f, 5f, 2.5f, GOLD);
                for (String line : lines) {
                    pdf.text(MARGIN + 14f, y + 9f, line, false, 9f, INK);
                    y += 12.5f;
                }
                y += 4f;
            }
            y += 14f;
        }

        // ── Résumé du cours + mots-clés ──
        private void summaryAndKeywords() {
            String summary = analysis != null && notBlank(analysis.getShortSummary())
                    ? analysis.getShortSummary() : course.getDescription();
            sectionTitle("Résumé du cours");
            List<String> lines = pdf.wrap(safe(summary, "Aucun résumé disponible."), false, 9.5f, CONTENT_WIDTH);
            for (String line : lines) {
                ensureSpace(13.5f);
                pdf.text(MARGIN, y + 10f, line, false, 9.5f, INK);
                y += 13.5f;
            }
            y += 8f;

            List<String> keywords = new ArrayList<>();
            if (json != null) {
                json.path("keywords").forEach(k -> {
                    if (notBlank(k.asText()) && keywords.size() < 14) {
                        keywords.add(k.asText().trim());
                    }
                });
            }
            if (!keywords.isEmpty()) {
                ensureSpace(36f);
                pdf.text(MARGIN, y + 8f, "MOTS-CLÉS", true, 6.8f, MUTED);
                y += 14f;
                float x = MARGIN;
                for (String keyword : keywords) {
                    String label = pdf.ellipsize(keyword, true, 8f, 180f);
                    float w = pdf.width(label, true, 8f) + 16f;
                    if (x + w > MARGIN + CONTENT_WIDTH) {
                        x = MARGIN;
                        y += 21f;
                        ensureSpace(21f);
                    }
                    pdf.fillRoundRect(x, y, w, 16f, 8f, CHIP);
                    pdf.text(x + 8f, y + 11f, label, true, 8f, NAVY);
                    x += w + 6f;
                }
                y += 22f;
            }
            y += 14f;
        }

        // ── Chapitres ──
        private void chapters() {
            List<ChapterLine> chapters = readChapters();
            sectionTitle("Contenu du cours — " + chapters.size() + " chapitre" + plural(chapters.size()));
            if (chapters.isEmpty()) {
                ensureSpace(16f);
                pdf.text(MARGIN, y + 10f, "Aucun chapitre : le support du cours n'a pas encore été analysé.", false, 9f, MUTED);
                y += 30f;
                return;
            }
            int index = 1;
            for (ChapterLine chapter : chapters) {
                List<String> titleLines = pdf.wrap(chapter.title(), true, 10f, CONTENT_WIDTH - 34f);
                List<String> summaryLines = notBlank(chapter.summary())
                        ? pdf.wrap(chapter.summary(), false, 8.6f, CONTENT_WIDTH - 34f) : List.of();
                if (summaryLines.size() > 3) {
                    summaryLines = new ArrayList<>(summaryLines.subList(0, 3));
                    summaryLines.set(2, pdf.ellipsize(summaryLines.get(2) + " …", false, 8.6f, CONTENT_WIDTH - 34f));
                }
                List<String> subLines = chapter.subchapters().isEmpty() ? List.of()
                        : pdf.wrap("Sections : " + String.join("  •  ", chapter.subchapters()), false, 8f, CONTENT_WIDTH - 34f);
                if (subLines.size() > 2) {
                    subLines = new ArrayList<>(subLines.subList(0, 2));
                    subLines.set(1, pdf.ellipsize(subLines.get(1) + " …", false, 8f, CONTENT_WIDTH - 34f));
                }
                float blockH = titleLines.size() * 13f + summaryLines.size() * 11.5f + subLines.size() * 11f + 12f;
                ensureSpace(Math.min(blockH, 120f));

                pdf.fillRoundRect(MARGIN, y + 1f, 22f, 16f, 4f, NAVY);
                pdf.textCenter(MARGIN + 11f, y + 12.2f, String.format(Locale.ROOT, "%02d", index++), true, 8f, WHITE);
                float textX = MARGIN + 34f;
                for (String line : titleLines) {
                    pdf.text(textX, y + 12f, line, true, 10f, INK);
                    y += 13f;
                }
                for (String line : summaryLines) {
                    pdf.text(textX, y + 10f, line, false, 8.6f, MUTED);
                    y += 11.5f;
                }
                for (String line : subLines) {
                    pdf.text(textX, y + 10f, line, false, 8f, TEAL);
                    y += 11f;
                }
                y += 4f;
                pdf.line(textX, y + 2f, MARGIN + CONTENT_WIDTH, y + 2f, BORDER, 0.6f);
                y += 8f;
            }
            y += 12f;
        }

        // ── Avancement et notes (deux colonnes) ──
        private void distributions() {
            sectionTitle("Avancement et satisfaction des apprenants", 5 * 19f + 22f);
            int[] buckets = new int[5]; // terminé, 75-99, 50-74, 25-49, <25
            for (LearnerRow l : insights.learners()) {
                if (l.enrolledAt() == null && l.lastAccessedAt() == null) {
                    continue; // avis seul, sans suivi
                }
                int p = l.progress();
                if (l.completed() || p >= 100) buckets[0]++;
                else if (p >= 75) buckets[1]++;
                else if (p >= 50) buckets[2]++;
                else if (p >= 25) buckets[3]++;
                else buckets[4]++;
            }
            String[] progressLabels = {"Terminé (100 %)", "75 à 99 %", "50 à 74 %", "25 à 49 %", "Moins de 25 %"};
            int[] progressColors = {TEAL, NAVY, NAVY, GOLD, CRIMSON};

            int[] ratings = insights.summary().ratingDistribution();
            String[] ratingLabels = {"5 étoiles", "4 étoiles", "3 étoiles", "2 étoiles", "1 étoile"};
            int[] ratingValues = {ratings[4], ratings[3], ratings[2], ratings[1], ratings[0]};
            int[] ratingColors = {GOLD, GOLD, GOLD, GOLD, GOLD};

            float colW = (CONTENT_WIDTH - 24f) / 2f;
            ensureSpace(5 * 19f + 22f);
            float top = y;
            barList(MARGIN, top, colW, "Avancement dans le cours", progressLabels, buckets, progressColors);
            barList(MARGIN + colW + 24f, top, colW, "Notes données (" + insights.summary().ratingCount() + " avis)",
                    ratingLabels, ratingValues, ratingColors);
            y = top + 22f + 5 * 19f + 20f;
        }

        private void barList(float x, float top, float w, String title, String[] labels, int[] values, int[] colors) {
            pdf.text(x, top + 9f, title, true, 9f, INK);
            int max = 1;
            for (int v : values) max = Math.max(max, v);
            int total = 0;
            for (int v : values) total += v;
            float labelW = 82f;
            float countW = 46f;
            float trackW = w - labelW - countW;
            for (int i = 0; i < labels.length; i++) {
                float rowY = top + 22f + i * 19f;
                pdf.text(x, rowY + 9f, labels[i], false, 8.2f, MUTED);
                pdf.fillRoundRect(x + labelW, rowY + 2.5f, trackW, 8f, 4f, TRACK);
                if (values[i] > 0) {
                    pdf.fillRoundRect(x + labelW, rowY + 2.5f, Math.max(8f, trackW * values[i] / max), 8f, 4f, colors[i]);
                }
                String count = values[i] + (total > 0 ? "  (" + Math.round(100f * values[i] / total) + " %)" : "");
                pdf.textRight(x + w, rowY + 9f, count, true, 8.2f, INK);
            }
        }

        // ── Tableau des participants ──
        private void participants() {
            List<LearnerRow> learners = insights.learners();
            sectionTitle("Participants (" + learners.size() + ")", 48f);
            if (learners.isEmpty()) {
                ensureSpace(16f);
                pdf.text(MARGIN, y + 10f, "Aucun apprenant n'a encore consulté ce cours.", false, 9f, MUTED);
                y += 30f;
                return;
            }
            String[] headers = {"Apprenant", "Début", "Dernier accès", "Progression", "Temps", "Quiz", "Note"};
            float[] widths = {170f, 56f, 62f, 92f, 48f, 44f, 43.28f};
            tableHeader(headers, widths);
            int row = 0;
            for (LearnerRow l : learners) {
                if (y + 26f > BOTTOM) {
                    newPage();
                    tableHeader(headers, widths);
                }
                if (row++ % 2 == 1) {
                    pdf.fillRect(MARGIN, y, CONTENT_WIDTH, 26f, STONE);
                }
                float x = MARGIN + 6f;
                pdf.text(x, y + 11f, pdf.ellipsize(l.fullName(), true, 8.4f, widths[0] - 10f), true, 8.4f, INK);
                pdf.text(x, y + 21f, pdf.ellipsize(l.email(), false, 7.2f, widths[0] - 10f), false, 7.2f, MUTED);
                x = MARGIN + widths[0];
                pdf.text(x, y + 16f, date(l.enrolledAt()), false, 8f, INK);
                x += widths[1];
                pdf.text(x, y + 16f, date(l.lastAccessedAt()), false, 8f, INK);
                x += widths[2];
                int progress = l.completed() ? 100 : l.progress();
                float trackW = widths[3] - 36f;
                pdf.fillRoundRect(x, y + 11f, trackW, 5f, 2.5f, TRACK);
                if (progress > 0) {
                    pdf.fillRoundRect(x, y + 11f, Math.max(5f, trackW * progress / 100f), 5f, 2.5f, l.completed() ? TEAL : NAVY);
                }
                pdf.text(x + trackW + 5f, y + 16f, progress + " %", true, 8f, l.completed() ? TEAL : INK);
                x += widths[3];
                pdf.text(x, y + 16f, l.timeSpentSeconds() > 0 ? duration(l.timeSpentSeconds()) : "—", false, 8f, INK);
                x += widths[4];
                pdf.text(x, y + 16f, l.quizScore() == null ? "—" : l.quizScore() + " %", false, 8f, INK);
                x += widths[5];
                pdf.text(x, y + 16f, l.rating() == null ? "—" : l.rating() + "/5", true, 8f, l.rating() == null ? MUTED : GOLD);
                y += 26f;
            }
            pdf.line(MARGIN, y, MARGIN + CONTENT_WIDTH, y, BORDER, 0.6f);
            y += 24f;
        }

        private void tableHeader(String[] headers, float[] widths) {
            ensureSpace(22f + 26f);
            pdf.fillRoundRect(MARGIN, y, CONTENT_WIDTH, 20f, 4f, NAVY);
            float x = MARGIN;
            for (int i = 0; i < headers.length; i++) {
                pdf.text(x + (i == 0 ? 6f : 0f), y + 13.2f, headers[i].toUpperCase(Locale.FRANCE), true, 6.8f, WHITE);
                x += widths[i];
            }
            y += 22f;
        }

        // ── Réussite par question du quiz IA ──
        private void quizQuestions() {
            if (insights.aiQuiz() == null || insights.aiQuiz().questions().isEmpty()) {
                return;
            }
            sectionTitle("Quiz — réussite par question", 50f);
            String[] headers = {"N°", "Question", "Difficulté", "Réponses", "Réussite"};
            float[] widths = {26f, 282f, 68f, 56f, 83.28f};
            tableHeader(headers, widths);
            int row = 0;
            for (AiQuizQuestionStats q : insights.aiQuiz().questions()) {
                List<String> lines = pdf.wrap(q.question(), false, 8.2f, widths[1] - 10f);
                if (lines.size() > 2) {
                    lines = new ArrayList<>(lines.subList(0, 2));
                    lines.set(1, pdf.ellipsize(lines.get(1) + " …", false, 8.2f, widths[1] - 10f));
                }
                float h = Math.max(22f, lines.size() * 10.5f + 9f);
                if (y + h > BOTTOM) {
                    newPage();
                    tableHeader(headers, widths);
                }
                if (row++ % 2 == 1) {
                    pdf.fillRect(MARGIN, y, CONTENT_WIDTH, h, STONE);
                }
                float mid = y + h / 2f + 3f;
                pdf.text(MARGIN + 6f, mid, String.valueOf(q.index() + 1), true, 8.2f, NAVY);
                float lineY = y + (h - lines.size() * 10.5f) / 2f + 8f;
                for (String line : lines) {
                    pdf.text(MARGIN + widths[0], lineY, line, false, 8.2f, INK);
                    lineY += 10.5f;
                }
                float x = MARGIN + widths[0] + widths[1];
                pdf.text(x, mid, capitalize(q.difficulty()), false, 8f, MUTED);
                x += widths[2];
                pdf.text(x, mid, String.valueOf(q.answeredCount()), false, 8f, INK);
                x += widths[3];
                if (q.successRate() == null) {
                    pdf.text(x, mid, "—", false, 8f, MUTED);
                } else {
                    int rate = q.successRate();
                    int color = rate >= 70 ? TEAL : rate >= 40 ? AMBER : CRIMSON;
                    float trackW = widths[4] - 38f;
                    pdf.fillRoundRect(x, mid - 6f, trackW, 5f, 2.5f, TRACK);
                    if (rate > 0) {
                        pdf.fillRoundRect(x, mid - 6f, Math.max(5f, trackW * rate / 100f), 5f, 2.5f, color);
                    }
                    pdf.text(x + trackW + 5f, mid, rate + " %", true, 8f, color);
                }
                y += h;
            }
            pdf.line(MARGIN, y, MARGIN + CONTENT_WIDTH, y, BORDER, 0.6f);
            y += 24f;
        }

        // ── Derniers avis écrits ──
        private void reviews() {
            List<LearnerRow> withComment = insights.learners().stream()
                    .filter(l -> l.rating() != null && notBlank(l.comment()))
                    .sorted(Comparator.comparing(LearnerRow::reviewedAt, Comparator.nullsLast(Comparator.reverseOrder())))
                    .limit(8).toList();
            if (withComment.isEmpty()) {
                return;
            }
            sectionTitle("Avis des apprenants", 60f);
            for (LearnerRow l : withComment) {
                List<String> lines = pdf.wrap(l.comment(), false, 8.6f, CONTENT_WIDTH - 24f);
                if (lines.size() > 4) {
                    lines = new ArrayList<>(lines.subList(0, 4));
                    lines.set(3, pdf.ellipsize(lines.get(3) + " …", false, 8.6f, CONTENT_WIDTH - 24f));
                }
                float h = 24f + lines.size() * 11.5f + 6f;
                ensureSpace(h + 8f);
                pdf.fillRoundRect(MARGIN, y, CONTENT_WIDTH, h, 6f, STONE);
                pdf.fillRect(MARGIN, y + 8f, 2.5f, h - 16f, GOLD);
                pdf.text(MARGIN + 12f, y + 15f, l.fullName(), true, 8.8f, INK);
                String stars = l.rating() + "/5  •  " + date(l.reviewedAt());
                pdf.textRight(MARGIN + CONTENT_WIDTH - 12f, y + 15f, stars, true, 8f, GOLD);
                float lineY = y + 29f;
                for (String line : lines) {
                    pdf.text(MARGIN + 12f, lineY, line, false, 8.6f, MUTED);
                    lineY += 11.5f;
                }
                y += h + 8f;
            }
            y += 10f;
        }

        // ── En-têtes / pieds de page ──
        private void finishPages() {
            int total = pdf.pageCount();
            for (int i = 0; i < total; i++) {
                pdf.selectPage(i);
                float footerY = SimplePdf.PAGE_HEIGHT - 34f;
                pdf.line(MARGIN, footerY - 10f, MARGIN + CONTENT_WIDTH, footerY - 10f, BORDER, 0.6f);
                pdf.text(MARGIN, footerY, "Wifak Bank · Wifak Learning — Document interne destiné au département RH",
                        false, 7f, MUTED);
                pdf.textRight(MARGIN + CONTENT_WIDTH, footerY, "Page " + (i + 1) + " / " + total, true, 7f, NAVY);
                if (i > 0) {
                    pdf.text(MARGIN, 30f, pdf.ellipsize("Rapport de cours — " + course.getTitle(), true, 7.5f,
                            CONTENT_WIDTH - 120f), true, 7.5f, NAVY);
                    pdf.textRight(MARGIN + CONTENT_WIDTH, 30f, "Wifak Learning", true, 7.5f, GOLD);
                    pdf.line(MARGIN, 37f, MARGIN + CONTENT_WIDTH, 37f, BORDER, 0.6f);
                }
            }
        }

        // ── Outils de mise en page ──
        private void sectionTitle(String title) {
            sectionTitle(title, 24f);
        }

        /** Titre de section, gardé sur la même page que son premier bloc (hauteur firstBlock). */
        private void sectionTitle(String title, float firstBlock) {
            ensureSpace(24f + firstBlock);
            pdf.fillRect(MARGIN, y, 3f, 13f, GOLD);
            pdf.text(MARGIN + 10f, y + 10.5f, title, true, 12f, NAVY);
            y += 24f;
        }

        private void ensureSpace(float height) {
            if (y + height > BOTTOM) {
                newPage();
            }
        }

        private void newPage() {
            pdf.newPage();
            y = 58f;
        }

        private List<ChapterLine> readChapters() {
            List<ChapterLine> result = new ArrayList<>();
            if (json != null && json.path("chapters").isArray() && json.path("chapters").size() > 0) {
                for (JsonNode chapter : json.path("chapters")) {
                    List<String> subs = new ArrayList<>();
                    chapter.path("subchapters").forEach(sub -> {
                        if (notBlank(sub.path("title").asText())) {
                            subs.add(sub.path("title").asText().trim());
                        }
                    });
                    result.add(new ChapterLine(safe(chapter.path("title").asText(), "Chapitre"),
                            chapter.path("summary").isTextual() ? chapter.path("summary").asText() : null, subs));
                }
                return result;
            }
            for (Chapter chapter : chapterRepository.findByCourseIdOrderByChapterOrderAsc(course.getId())) {
                result.add(new ChapterLine(safe(chapter.getTitle(), "Chapitre"), shorten(chapter.getContent(), 300), List.of()));
            }
            return result;
        }

        private String publicationText() {
            String status = statusOf(course);
            String text = statusLabel(status);
            if ("PUBLISHED".equals(status) && course.getPublishedAt() != null) {
                return text + " le " + date(course.getPublishedAt());
            }
            if ("PENDING_REVIEW".equals(status) && course.getSubmittedAt() != null) {
                return text + " depuis le " + date(course.getSubmittedAt());
            }
            return text;
        }

        private String supportText() {
            if (json == null) {
                return "Pas encore analysé";
            }
            JsonNode pages = json.path("metadata").path("pages");
            String text = pages.isNumber() ? pages.asInt() + " page" + plural(pages.asInt()) : "PDF analysé";
            if (analysis != null && analysis.getConfidence() != null) {
                double confidence = analysis.getConfidence() <= 1 ? analysis.getConfidence() * 100 : analysis.getConfidence();
                text += " · fiabilité de l'analyse " + Math.round(confidence) + " %";
            }
            return text;
        }

        private String countsText() {
            if (json == null) {
                return "—";
            }
            int chapters = json.path("chapters").size();
            int quiz = json.path("quiz").size();
            int cards = json.path("flashcards").size();
            return chapters + " chapitre" + plural(chapters) + " · " + quiz + " question" + plural(quiz)
                    + " · " + cards + " fiche" + plural(cards);
        }

        private String languageText() {
            String language = analysis == null ? null : analysis.getLanguage();
            if (!notBlank(language)) {
                return "—";
            }
            return switch (language.toLowerCase(Locale.ROOT)) {
                case "fr", "french", "français" -> "Français";
                case "en", "english", "anglais" -> "Anglais";
                case "ar", "arabic", "arabe" -> "Arabe";
                default -> capitalize(language);
            };
        }
    }

    // ═══════════════════════════════════════════════════════════════════
    //  Petits utilitaires
    // ═══════════════════════════════════════════════════════════════════

    private static BufferedImage loadLogo() {
        try (InputStream in = new ClassPathResource("mail/wifak-logo.png").getInputStream()) {
            return ImageIO.read(in);
        } catch (Exception ex) {
            return null; // logo absent : rapport sans logo
        }
    }

    private static String statusOf(Course course) {
        return course.getPublicationStatus() == null ? "DRAFT" : course.getPublicationStatus();
    }

    private static String statusLabel(String status) {
        return switch (status) {
            case "PENDING_REVIEW" -> "En attente de validation";
            case "PUBLISHED" -> "Publié";
            case "CHANGES_REQUESTED" -> "Modifications demandées";
            case "REJECTED" -> "Refusé";
            default -> "Brouillon";
        };
    }

    private static int statusColor(String status) {
        return switch (status) {
            case "PENDING_REVIEW" -> GOLD;
            case "PUBLISHED" -> TEAL;
            case "CHANGES_REQUESTED" -> AMBER;
            case "REJECTED" -> CRIMSON;
            default -> MUTED;
        };
    }

    private static String date(LocalDateTime value) {
        return value == null ? "—" : value.format(DATE);
    }

    private String relative(LocalDateTime value) {
        long days = ChronoUnit.DAYS.between(value.toLocalDate(), LocalDateTime.now().toLocalDate());
        if (days <= 0) return "aujourd'hui";
        if (days == 1) return "hier";
        return "il y a " + days + " jours";
    }

    /** 45 s · 12 min · 2 h 05 */
    private static String duration(long seconds) {
        if (seconds <= 0) return "0 min";
        if (seconds < 60) return seconds + " s";
        long minutes = seconds / 60;
        if (minutes < 60) return minutes + " min";
        return (minutes / 60) + " h " + String.format(Locale.ROOT, "%02d", minutes % 60);
    }

    private static String decimal(double value) {
        return String.format(Locale.FRANCE, "%.1f", value);
    }

    private static String plural(int count) {
        return count > 1 ? "s" : "";
    }

    private static boolean notBlank(String value) {
        return value != null && !value.isBlank();
    }

    private static String safe(String value, String fallback) {
        return notBlank(value) ? value.trim() : fallback;
    }

    private static String shorten(String value, int max) {
        if (value == null) return null;
        String clean = value.replaceAll("\\s+", " ").trim();
        return clean.length() <= max ? clean : clean.substring(0, max - 1).trim() + "…";
    }

    private static String capitalize(String value) {
        if (!notBlank(value)) return "—";
        String v = value.trim();
        return v.substring(0, 1).toUpperCase(Locale.FRANCE) + v.substring(1);
    }
}
