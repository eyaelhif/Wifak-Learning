package wifak.bank.backend.Services;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import wifak.bank.backend.Repositories.ChapterImageRepository;
import wifak.bank.backend.Repositories.ChapterRepository;
import wifak.bank.backend.Repositories.CourseRepository;
import wifak.bank.backend.Repositories.LessonRepository;
import wifak.bank.backend.entities.Chapter;
import wifak.bank.backend.entities.Course;
import wifak.bank.backend.entities.Lesson;
import wifak.bank.backend.entities.User;

import java.util.Comparator;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.stream.Collectors;

/**
 * Contenu complet d'un « cours vide » (rédigé dans le studio) pour le lecteur
 * du frontoffice : chapitres, leçons et images, dans l'ordre.
 */
@Service
@Transactional(readOnly = true)
public class CourseContentService {

    public record LessonContent(Long id, String title, String description, Integer orderIndex, Integer durationMinutes) {}

    public record ChapterContent(Long id, String title, String content, Integer order,
                                 List<LessonContent> lessons, List<ChapterImageService.ImageView> images) {}

    public record CourseContent(Long id, String title, String description, String category, String creatorFullName,
                                String contentType, String publicationStatus, int totalMinutes,
                                List<ChapterContent> chapters) {}

    private final CourseRepository courseRepository;
    private final ChapterRepository chapterRepository;
    private final LessonRepository lessonRepository;
    private final ChapterImageRepository imageRepository;
    private final CurrentUserService currentUserService;

    public CourseContentService(CourseRepository courseRepository, ChapterRepository chapterRepository,
                                LessonRepository lessonRepository, ChapterImageRepository imageRepository,
                                CurrentUserService currentUserService) {
        this.courseRepository = courseRepository;
        this.chapterRepository = chapterRepository;
        this.lessonRepository = lessonRepository;
        this.imageRepository = imageRepository;
        this.currentUserService = currentUserService;
    }

    public CourseContent content(Long courseId) {
        Course course = courseRepository.findById(courseId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Cours introuvable."));
        assertCanRead(course);

        Map<Long, List<ChapterImageService.ImageView>> imagesByChapter = imageRepository
                .findByChapterCourseIdOrderByIdAsc(courseId).stream()
                .map(ChapterImageService.ImageView::of)
                .collect(Collectors.groupingBy(ChapterImageService.ImageView::chapterId));

        List<ChapterContent> chapters = chapterRepository.findByCourseIdOrderByChapterOrderAsc(courseId).stream()
                .map(ch -> new ChapterContent(ch.getId(), ch.getTitle(), ch.getContent(), ch.getChapterOrder(),
                        lessons(ch), imagesByChapter.getOrDefault(ch.getId(), List.of())))
                .toList();

        int minutes = chapters.stream()
                .flatMap(c -> c.lessons().stream())
                .mapToInt(l -> l.durationMinutes() == null ? 0 : l.durationMinutes())
                .sum();

        String creator = course.getCreator() == null ? null : course.getCreator().getFullName();
        return new CourseContent(course.getId(), course.getTitle(), course.getDescription(), course.getCategoryLabel(),
                creator, course.getContentType(), course.getPublicationStatus(), minutes, chapters);
    }

    private List<LessonContent> lessons(Chapter chapter) {
        return lessonRepository.findByChapterIdOrderByOrderIndexAsc(chapter.getId()).stream()
                .sorted(Comparator.comparing((Lesson l) -> l.getOrderIndex() == null ? Integer.MAX_VALUE : l.getOrderIndex()))
                .map(l -> new LessonContent(l.getId(), l.getTitle(), l.getDescription(), l.getOrderIndex(), l.getDurationMinutes()))
                .toList();
    }

    /** Un cours non publié n'est visible que par son auteur et les administrateurs (aperçu). */
    private void assertCanRead(Course course) {
        if (CoursePublicationService.PUBLISHED.equals(course.getPublicationStatus())) {
            return;
        }
        User me = currentUserService.getCurrentUser();
        boolean creator = course.getCreator() != null && Objects.equals(course.getCreator().getId(), me.getId());
        if (!creator && !currentUserService.isAdmin(me)
                && !currentUserService.hasAnyPermission(me, "EDIT_COURSE", "MANAGE_USERS", "VALIDATE_CONTENT")) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "Ce cours n'est pas encore publié.");
        }
    }
}
