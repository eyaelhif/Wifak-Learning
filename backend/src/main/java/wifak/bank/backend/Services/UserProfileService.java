package wifak.bank.backend.Services;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;
import wifak.bank.backend.Repositories.*;
import wifak.bank.backend.entities.*;

import java.io.IOException;
import java.time.LocalDateTime;
import java.util.*;

/**
 * Page « Mon profil » du backoffice : informations du compte, photo de
 * profil, cours créés (avec leurs apprenants et leur note) et cours suivis.
 */
@Service
@Transactional
public class UserProfileService {

    public record CreatedCourse(Long id, String title, String category, LocalDateTime createdAt,
                                int learners, int completed, double ratingAverage, long ratingCount,
                                boolean hasAiAnalysis) {}

    public record FollowedCourse(Long courseId, String title, int progress, boolean completed,
                                 LocalDateTime lastAccessedAt, LocalDateTime completedAt) {}

    public record ProfileStats(int createdCourses, int learners, double averageRating, long reviews,
                               int followedCourses, int completedCourses) {}

    public record MyProfile(Long id, String fullName, String email, String role, Boolean active,
                            LocalDateTime createdAt, LocalDateTime updatedAt, LocalDateTime lastLoginAt,
                            List<String> profils, List<String> permissions,
                            boolean hasAvatar, LocalDateTime avatarUpdatedAt,
                            List<CreatedCourse> createdCourses, List<FollowedCourse> followedCourses,
                            ProfileStats stats) {}

    public record ProfileUpdate(String fullName) {}

    public record AvatarImage(byte[] data, String contentType, LocalDateTime updatedAt) {}

    private static final long MAX_AVATAR_BYTES = 2L * 1024 * 1024;
    private static final Set<String> ALLOWED_TYPES = Set.of("image/png", "image/jpeg", "image/webp", "image/gif");

    private final CurrentUserService currentUserService;
    private final UserRepository userRepository;
    private final UserAvatarRepository avatarRepository;
    private final CourseRepository courseRepository;
    private final EnrollmentRepository enrollmentRepository;
    private final CourseReviewRepository reviewRepository;
    private final CourseAiAnalysisRepository analysisRepository;

    public UserProfileService(CurrentUserService currentUserService, UserRepository userRepository,
                              UserAvatarRepository avatarRepository, CourseRepository courseRepository,
                              EnrollmentRepository enrollmentRepository, CourseReviewRepository reviewRepository,
                              CourseAiAnalysisRepository analysisRepository) {
        this.currentUserService = currentUserService;
        this.userRepository = userRepository;
        this.avatarRepository = avatarRepository;
        this.courseRepository = courseRepository;
        this.enrollmentRepository = enrollmentRepository;
        this.reviewRepository = reviewRepository;
        this.analysisRepository = analysisRepository;
    }

    @Transactional(readOnly = true)
    public MyProfile getMyProfile() {
        User me = currentUserService.getCurrentUser();

        List<String> profils = me.getProfils().stream().map(Profil::getName).sorted().toList();
        List<String> permissions = me.getProfils().stream()
                .flatMap(p -> p.getPermissions().stream())
                .map(Permission::getName).distinct().sorted().toList();

        // Cours créés par l'utilisateur, avec leurs apprenants et leur note.
        List<CreatedCourse> created = new ArrayList<>();
        int learnersTotal = 0;
        double ratingWeighted = 0;
        long reviewsTotal = 0;
        for (Course c : courseRepository.findByCreatorId(me.getId())) {
            List<Enrollment> enrollments = enrollmentRepository.findByCourseId(c.getId());
            int completed = (int) enrollments.stream()
                    .filter(e -> e.getCompletedAt() != null || (e.getProgress() != null && e.getProgress() >= 100))
                    .count();
            Double avg = reviewRepository.averageRating(c.getId());
            long count = reviewRepository.countByCourseId(c.getId());
            created.add(new CreatedCourse(c.getId(), c.getTitle(),
                    c.getCategoryLabel(), c.getCreatedAt(),
                    enrollments.size(), completed, avg == null ? 0.0 : Math.round(avg * 10.0) / 10.0, count,
                    analysisRepository.findByCourseId(c.getId()).isPresent()));
            learnersTotal += enrollments.size();
            if (avg != null) {
                ratingWeighted += avg * count;
                reviewsTotal += count;
            }
        }
        created.sort(Comparator.comparing(CreatedCourse::createdAt, Comparator.nullsLast(Comparator.reverseOrder())));

        // Cours que l'utilisateur a lui-même suivis dans le frontoffice.
        List<FollowedCourse> followed = enrollmentRepository.findByUserId(me.getId()).stream()
                .map(e -> {
                    int progress = e.getProgress() == null ? 0 : e.getProgress();
                    boolean done = e.getCompletedAt() != null || progress >= 100;
                    return new FollowedCourse(e.getCourse().getId(), e.getCourse().getTitle(), done ? 100 : progress,
                            done, e.getLastAccessedAt(), e.getCompletedAt());
                })
                .sorted(Comparator.comparing(FollowedCourse::lastAccessedAt, Comparator.nullsLast(Comparator.reverseOrder())))
                .toList();

        ProfileStats stats = new ProfileStats(created.size(), learnersTotal,
                reviewsTotal == 0 ? 0.0 : Math.round(ratingWeighted / reviewsTotal * 10.0) / 10.0, reviewsTotal,
                followed.size(), (int) followed.stream().filter(FollowedCourse::completed).count());

        LocalDateTime avatarUpdatedAt = avatarRepository.findUpdatedAt(me.getId());

        return new MyProfile(me.getId(), me.getFullName(), me.getEmail(), me.getRole() == null ? null : me.getRole().name(),
                me.getActive(), me.getCreatedAt(), me.getUpdatedAt(), me.getLastLoginAt(), profils, permissions,
                avatarUpdatedAt != null, avatarUpdatedAt, created, followed, stats);
    }

    public MyProfile updateMyProfile(ProfileUpdate update) {
        String name = update == null || update.fullName() == null ? "" : update.fullName().trim();
        if (name.length() < 3 || name.length() > 100) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Le nom doit contenir entre 3 et 100 caractères.");
        }
        User me = currentUserService.getCurrentUser();
        me.setFullName(name);
        userRepository.save(me);
        return getMyProfile();
    }

    public MyProfile uploadMyAvatar(MultipartFile file) {
        if (file == null || file.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Aucune image reçue.");
        }
        if (file.getSize() > MAX_AVATAR_BYTES) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "L'image ne doit pas dépasser 2 Mo.");
        }
        String type = file.getContentType() == null ? "" : file.getContentType().toLowerCase();
        if (!ALLOWED_TYPES.contains(type)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Formats acceptés : PNG, JPEG, WEBP ou GIF.");
        }
        User me = currentUserService.getCurrentUser();
        UserAvatar avatar = avatarRepository.findById(me.getId()).orElseGet(UserAvatar::new);
        avatar.setUserId(me.getId());
        try {
            avatar.setData(file.getBytes());
        } catch (IOException ex) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Impossible de lire l'image.");
        }
        avatar.setContentType(type);
        avatar.setUpdatedAt(LocalDateTime.now());
        avatarRepository.save(avatar);
        return getMyProfile();
    }

    public MyProfile deleteMyAvatar() {
        User me = currentUserService.getCurrentUser();
        avatarRepository.deleteById(me.getId());
        return getMyProfile();
    }

    @Transactional(readOnly = true)
    public Optional<AvatarImage> getAvatar(Long userId) {
        return avatarRepository.findById(userId)
                .map(a -> new AvatarImage(a.getData(), a.getContentType(), a.getUpdatedAt()));
    }
}
