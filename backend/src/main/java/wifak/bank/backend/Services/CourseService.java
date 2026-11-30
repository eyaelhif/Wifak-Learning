package wifak.bank.backend.Services;

import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import wifak.bank.backend.Repositories.CourseAiAnalysisRepository;
import wifak.bank.backend.Repositories.CourseRepository;
import wifak.bank.backend.Repositories.EnrollmentRepository;
import wifak.bank.backend.Repositories.UserRepository;
import wifak.bank.backend.entities.Course;
import wifak.bank.backend.entities.User;

import java.util.List;

@Service
@Transactional
public class CourseService {

    private final CourseRepository courseRepository;
    private final CurrentUserService currentUserService;
    private final CourseAiAnalysisRepository courseAiAnalysisRepository;
    private final EnrollmentRepository enrollmentRepository;


    public CourseService(CourseRepository courseRepository,
                         CurrentUserService currentUserService,
                         CourseAiAnalysisRepository courseAiAnalysisRepository,
                         EnrollmentRepository enrollmentRepository) {
        this.courseRepository = courseRepository;
        this.currentUserService = currentUserService;
        this.courseAiAnalysisRepository = courseAiAnalysisRepository;
        this.enrollmentRepository = enrollmentRepository;
    }

    // 🔍 GET ALL : un administrateur voit tous les cours, les autres
    // utilisateurs du backoffice uniquement les cours qu'ils ont créés.
    public List<Course> getAllCourses() {
        User currentUser = currentUserService.getCurrentUser();
        if (currentUserService.isAdmin(currentUser)) {
            return courseRepository.findAll();
        }
        return courseRepository.findByCreatorId(currentUser.getId());
    }

    /** Nombre de cours mis en ligne par chaque utilisateur (page Utilisateurs). */
    @Transactional(readOnly = true)
    public java.util.Map<Long, CreatorCourseCount> countByCreator() {
        java.util.Map<Long, CreatorCourseCount> counts = new java.util.HashMap<>();
        for (Course course : courseRepository.findAll()) {
            if (course.getCreator() == null) {
                continue;
            }
            CreatorCourseCount current = counts.getOrDefault(course.getCreator().getId(), new CreatorCourseCount(0, 0, 0));
            String status = course.getPublicationStatus() == null ? "DRAFT" : course.getPublicationStatus();
            counts.put(course.getCreator().getId(), new CreatorCourseCount(
                    current.total() + 1,
                    current.published() + ("PUBLISHED".equals(status) ? 1 : 0),
                    current.pending() + ("PENDING_REVIEW".equals(status) ? 1 : 0)));
        }
        return counts;
    }

    public record CreatorCourseCount(int total, int published, int pending) {}

    // 🔍 GET BY ID
    public Course getCourseById(Long id) {
        return courseRepository.findById(id)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Cours introuvable."));
    }

    // 🔍 GET BY CREATOR
    public List<Course> getCoursesByCreator(Long creatorId) {
        return courseRepository.findByCreatorId(creatorId);
    }

    // ✅ CREATE (JWT user = creator)
    public Course createCourse(Course course) {

        User currentUser = currentUserService.getCurrentUser();

        course.setCreator(currentUser);

        return courseRepository.save(course);
    }

    // ✏️ UPDATE (admin OR creator only)
    public Course updateCourse(Long id, Course updated) {

        Course existing = getCourseById(id);

        User currentUser = currentUserService.getCurrentUser();

        // 🔐 RBAC + ownership check
        assertAdminOrCreator(currentUser, existing, "EDIT_COURSE");

        existing.setTitle(updated.getTitle());
        existing.setDescription(updated.getDescription());
        existing.setImage(updated.getImage());
        existing.setCategory(updated.getCategory());
        existing.setCustomCategory(updated.getCustomCategory());
        existing.setMandatory(updated.isMandatory());
        existing.setDeadline(updated.getDeadline());
        // stars = moyenne des avis apprenants : jamais écrasée par le formulaire.

        // ❌ NEVER change creator
        // existing.setCreator(...);

        return courseRepository.save(existing);
    }

    public List<Course> getMyCourses() {
        User currentUser = currentUserService.getCurrentUser();
        return courseRepository.findByCreatorId(currentUser.getId());
    }


    // ❌ DELETE (admin OR creator only)
    public void deleteCourse(Long id) {

        Course course = getCourseById(id);

        User currentUser = currentUserService.getCurrentUser();

        // 🔐 security check
        assertAdminOrCreator(currentUser, course, "DELETE_COURSE");

        // L'analyse IA référence le cours : on la supprime d'abord, sinon la
        // suppression d'un cours analysé échouait (contrainte de clé étrangère).
        courseAiAnalysisRepository.findByCourseId(id).ifPresent(courseAiAnalysisRepository::delete);
        courseAiAnalysisRepository.flush();

        // Inscriptions des apprenants (progression, réponses au quiz) : elles référencent le cours.
        enrollmentRepository.deleteAll(enrollmentRepository.findByCourseId(id));

        // Le créateur garde ses cours dans une liste en cascade (User.courses) : si le cours y figure
        // encore, Hibernate peut annuler la suppression sans erreur (cause probable du message
        // « supprimé » alors que le cours restait). On le retire donc de cette liste.
        User creator = course.getCreator();
        if (creator != null) {
            creator.getCourses().removeIf(c -> id.equals(c.getId()));
        }

        try {
            courseRepository.delete(course);
            courseRepository.flush();
        } catch (DataIntegrityViolationException ex) {
            throw new ResponseStatusException(HttpStatus.CONFLICT,
                    "Ce cours est encore utilisé ailleurs sur la plateforme : il n'a pas pu être supprimé.");
        }
        // Jamais de faux succès : si le cours existe encore, on le dit.
        if (courseRepository.existsById(id)) {
            throw new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR,
                    "La suppression n'a pas abouti : le cours existe toujours.");
        }
    }

    /** Vérifie que l'utilisateur connecté peut modifier ce cours (auteur, administrateur ou EDIT_COURSE). */
    public Course assertCanEditCourse(Long courseId) {
        Course course = getCourseById(courseId);
        assertAdminOrCreator(currentUserService.getCurrentUser(), course, "EDIT_COURSE");
        return course;
    }

    // 🔐 SECURITY METHOD
    private void assertAdminOrCreator(User currentUser, Course course, String permission) {

        // ADMIN → always allowed
        if (currentUser.getRole().name().equals("ADMIN")) return;

        // Permission dédiée (EDIT_COURSE / DELETE_COURSE) ou gestion globale
        boolean hasPermission = currentUser.getProfils().stream()
                .flatMap(profil -> profil.getPermissions().stream())
                .anyMatch(p -> p.getName().equals(permission) || p.getName().equals("MANAGE_USERS"));
        if (hasPermission) return;

        // CREATOR → allowed
        if (course.getCreator().getId().equals(currentUser.getId())) return;

        // otherwise → forbidden
        throw new ResponseStatusException(HttpStatus.FORBIDDEN, "Seul l'auteur du cours ou un administrateur peut effectuer cette action.");
    }
}