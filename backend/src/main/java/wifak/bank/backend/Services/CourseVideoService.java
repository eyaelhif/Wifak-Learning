package wifak.bank.backend.Services;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.FileSystemResource;
import org.springframework.core.io.Resource;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;
import wifak.bank.backend.Repositories.CourseRepository;
import wifak.bank.backend.entities.Course;
import wifak.bank.backend.entities.User;

import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardCopyOption;
import java.time.LocalDateTime;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;

/**
 * Vidéos des cours de type « Vidéo » : le fichier est stocké sur le serveur
 * (dossier app.video-dir, par défaut « uploads/videos ») et lu en streaming
 * par le lecteur du frontoffice.
 */
@Service
@Transactional
public class CourseVideoService {

    /** Formats acceptés (lisibles directement par les navigateurs). */
    private static final Map<String, String> EXTENSIONS = Map.of(
            "video/mp4", "mp4",
            "video/webm", "webm",
            "video/ogg", "ogv",
            "video/quicktime", "mov");

    public static final long MAX_SIZE = 600L * 1024 * 1024; // 600 Mo

    private final CourseRepository courseRepository;
    private final CurrentUserService currentUserService;

    @Value("${app.video-dir:uploads/videos}")
    private String videoDir;

    public CourseVideoService(CourseRepository courseRepository, CurrentUserService currentUserService) {
        this.courseRepository = courseRepository;
        this.currentUserService = currentUserService;
    }

    public Course upload(Long courseId, MultipartFile file) {
        Course course = find(courseId);
        assertCanEdit(course);
        if (file == null || file.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Choisissez un fichier vidéo.");
        }
        if (file.getSize() > MAX_SIZE) {
            throw new ResponseStatusException(HttpStatus.PAYLOAD_TOO_LARGE, "La vidéo ne doit pas dépasser 600 Mo.");
        }
        String mime = file.getContentType() == null ? "" : file.getContentType().toLowerCase(Locale.ROOT);
        String extension = EXTENSIONS.get(mime);
        if (extension == null) {
            throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE,
                    "Format non accepté : importez une vidéo MP4, WebM, OGG ou MOV.");
        }
        try {
            Path dir = directory();
            Files.createDirectories(dir);
            String name = "course-" + courseId + "-" + System.currentTimeMillis() + "." + extension;
            try (InputStream in = file.getInputStream()) {
                Files.copy(in, dir.resolve(name), StandardCopyOption.REPLACE_EXISTING);
            }
            deleteFile(course.getVideoFile()); // ancienne vidéo remplacée
            course.setVideoFile(name);
            course.setVideoOriginalName(clean(file.getOriginalFilename()));
            course.setVideoMime(mime);
            course.setVideoSize(file.getSize());
            course.setVideoUploadedAt(LocalDateTime.now());
            course.setContentType("VIDEO");
            return courseRepository.save(course);
        } catch (IOException ex) {
            throw new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR, "Impossible d'enregistrer la vidéo.");
        }
    }

    @Transactional(readOnly = true)
    public VideoFile read(Long courseId) {
        Course course = find(courseId);
        if (!course.hasVideo()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "Ce cours n'a pas de vidéo.");
        }
        Path path = directory().resolve(course.getVideoFile()).normalize();
        if (!path.startsWith(directory()) || !Files.exists(path)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "Fichier vidéo introuvable.");
        }
        return new VideoFile(new FileSystemResource(path), course.getVideoMime());
    }

    public Course delete(Long courseId) {
        Course course = find(courseId);
        assertCanEdit(course);
        deleteFile(course.getVideoFile());
        course.setVideoFile(null);
        course.setVideoOriginalName(null);
        course.setVideoMime(null);
        course.setVideoSize(null);
        course.setVideoUploadedAt(null);
        return courseRepository.save(course);
    }

    public record VideoFile(Resource resource, String mime) {}

    // ── Outils ──
    private Path directory() {
        return Paths.get(videoDir).toAbsolutePath().normalize();
    }

    private void deleteFile(String name) {
        if (name == null || name.isBlank()) {
            return;
        }
        try {
            Path path = directory().resolve(name).normalize();
            if (path.startsWith(directory())) {
                Files.deleteIfExists(path);
            }
        } catch (IOException ignored) {
            // fichier déjà supprimé : rien à faire
        }
    }

    private void assertCanEdit(Course course) {
        User me = currentUserService.getCurrentUser();
        boolean creator = course.getCreator() != null && Objects.equals(course.getCreator().getId(), me.getId());
        if (!creator && !currentUserService.isAdmin(me)
                && !currentUserService.hasAnyPermission(me, "EDIT_COURSE", "MANAGE_USERS")) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN,
                    "Seul l'auteur du cours ou un administrateur peut modifier sa vidéo.");
        }
    }

    private Course find(Long courseId) {
        return courseRepository.findById(courseId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Cours introuvable."));
    }

    private static String clean(String name) {
        if (name == null) {
            return "video";
        }
        String n = name.replaceAll("[\\\\/]", "_").trim();
        return n.length() > 200 ? n.substring(n.length() - 200) : n;
    }
}
