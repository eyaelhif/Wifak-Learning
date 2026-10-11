package wifak.bank.backend.Services;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.FileSystemResource;
import org.springframework.core.io.Resource;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;
import wifak.bank.backend.Repositories.ChapterImageRepository;
import wifak.bank.backend.Repositories.ChapterRepository;
import wifak.bank.backend.entities.Chapter;
import wifak.bank.backend.entities.ChapterImage;
import wifak.bank.backend.entities.Course;
import wifak.bank.backend.entities.User;

import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardCopyOption;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;

/**
 * Images des chapitres d'un « cours vide » : le formateur peut ajouter des
 * images (schémas, captures, photos) à chaque chapitre. Les fichiers sont
 * stockés sur le serveur (dossier app.image-dir, par défaut « uploads/images »).
 */
@Service
@Transactional
public class ChapterImageService {

    private static final Map<String, String> EXTENSIONS = Map.of(
            "image/jpeg", "jpg",
            "image/png", "png",
            "image/webp", "webp",
            "image/gif", "gif");

    public static final long MAX_SIZE = 10L * 1024 * 1024; // 10 Mo
    public static final int MAX_PER_CHAPTER = 20;

    /** Image telle qu'envoyée aux applications (l'URL du fichier est construite côté client). */
    public record ImageView(Long id, Long chapterId, String caption, String originalName, Long size) {
        public static ImageView of(ChapterImage image) {
            return new ImageView(image.getId(), image.getChapter().getId(), image.getCaption(),
                    image.getOriginalName(), image.getSize());
        }
    }

    public record ImageFile(Resource resource, String mime) {}

    private final ChapterImageRepository imageRepository;
    private final ChapterRepository chapterRepository;
    private final CurrentUserService currentUserService;

    @Value("${app.image-dir:uploads/images}")
    private String imageDir;

    public ChapterImageService(ChapterImageRepository imageRepository, ChapterRepository chapterRepository,
                               CurrentUserService currentUserService) {
        this.imageRepository = imageRepository;
        this.chapterRepository = chapterRepository;
        this.currentUserService = currentUserService;
    }

    @Transactional(readOnly = true)
    public List<ImageView> list(Long chapterId) {
        return imageRepository.findByChapterIdOrderByIdAsc(chapterId).stream().map(ImageView::of).toList();
    }

    public ImageView upload(Long chapterId, MultipartFile file, String caption) {
        Chapter chapter = chapterRepository.findById(chapterId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Chapitre introuvable."));
        assertCanEdit(chapter.getCourse());
        if (file == null || file.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Choisissez une image.");
        }
        if (file.getSize() > MAX_SIZE) {
            throw new ResponseStatusException(HttpStatus.PAYLOAD_TOO_LARGE, "Une image ne doit pas dépasser 10 Mo.");
        }
        String mime = file.getContentType() == null ? "" : file.getContentType().toLowerCase(Locale.ROOT);
        String extension = EXTENSIONS.get(mime);
        if (extension == null) {
            throw new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE,
                    "Format non accepté : importez une image JPG, PNG, WebP ou GIF.");
        }
        if (imageRepository.countByChapterId(chapterId) >= MAX_PER_CHAPTER) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,
                    "Un chapitre peut contenir au maximum " + MAX_PER_CHAPTER + " images.");
        }
        try {
            Path dir = directory();
            Files.createDirectories(dir);
            String name = "chapter-" + chapterId + "-" + System.currentTimeMillis() + "-"
                    + Math.abs(System.nanoTime() % 10000) + "." + extension;
            try (InputStream in = file.getInputStream()) {
                Files.copy(in, dir.resolve(name), StandardCopyOption.REPLACE_EXISTING);
            }
            ChapterImage image = new ChapterImage();
            image.setChapter(chapter);
            image.setFileName(name);
            image.setOriginalName(clean(file.getOriginalFilename()));
            image.setMime(mime);
            image.setSize(file.getSize());
            image.setCaption(cleanCaption(caption));
            return ImageView.of(imageRepository.save(image));
        } catch (IOException ex) {
            throw new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR, "Impossible d'enregistrer l'image.");
        }
    }

    public ImageView updateCaption(Long imageId, String caption) {
        ChapterImage image = find(imageId);
        assertCanEdit(image.getChapter().getCourse());
        image.setCaption(cleanCaption(caption));
        return ImageView.of(imageRepository.save(image));
    }

    @Transactional(readOnly = true)
    public ImageFile read(Long imageId) {
        ChapterImage image = find(imageId);
        Path path = directory().resolve(image.getFileName()).normalize();
        if (!path.startsWith(directory()) || !Files.exists(path)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "Fichier image introuvable.");
        }
        return new ImageFile(new FileSystemResource(path), image.getMime());
    }

    public void delete(Long imageId) {
        ChapterImage image = find(imageId);
        assertCanEdit(image.getChapter().getCourse());
        deleteFile(image.getFileName());
        imageRepository.delete(image);
    }

    // ── Outils ──
    private ChapterImage find(Long imageId) {
        return imageRepository.findById(imageId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Image introuvable."));
    }

    private Path directory() {
        return Paths.get(imageDir).toAbsolutePath().normalize();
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
        boolean creator = course != null && course.getCreator() != null
                && Objects.equals(course.getCreator().getId(), me.getId());
        if (!creator && !currentUserService.isAdmin(me)
                && !currentUserService.hasAnyPermission(me, "EDIT_COURSE", "MANAGE_USERS", "VALIDATE_CONTENT")) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN,
                    "Seul l'auteur du cours ou un administrateur peut modifier ses images.");
        }
    }

    private static String clean(String name) {
        if (name == null) {
            return "image";
        }
        String n = name.replaceAll("[\\\\/]", "_").trim();
        return n.length() > 200 ? n.substring(n.length() - 200) : n;
    }

    private static String cleanCaption(String caption) {
        if (caption == null || caption.isBlank()) {
            return null;
        }
        String c = caption.trim();
        return c.length() > 300 ? c.substring(0, 300) : c;
    }
}
