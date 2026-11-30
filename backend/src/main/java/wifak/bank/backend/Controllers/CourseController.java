package wifak.bank.backend.Controllers;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.*;
import wifak.bank.backend.Services.CourseService;
import wifak.bank.backend.entities.Course;
import wifak.bank.backend.entities.User;
import wifak.bank.backend.entities.enums.CourseCategory;
import org.springframework.web.server.ResponseStatusException;

import java.util.List;
import java.util.stream.Collectors;

@RestController
@RequestMapping("/api/courses")
public class CourseController {

    private final CourseService courseService;

    public CourseController(CourseService courseService) {
        this.courseService = courseService;
    }

    // 🔍 GET ALL
    @GetMapping
    public List<CourseView> getAllCourses() {
        return courseService.getAllCourses().stream()
                .map(CourseView::from)
                .collect(Collectors.toList());
    }

    // 🔍 GET BY ID
    @GetMapping("/{id}")
    public ResponseEntity<CourseView> getCourseById(@PathVariable Long id) {
        return ResponseEntity.ok(
                CourseView.from(courseService.getCourseById(id))
        );
    }

    // 🔍 GET BY CREATOR (optionnel, OK de garder)
    @GetMapping("/creator/{creatorId}")
    public List<CourseView> getByCreator(@PathVariable Long creatorId) {
        return courseService.getCoursesByCreator(creatorId).stream()
                .map(CourseView::from)
                .collect(Collectors.toList());
    }

    // ✅ CREATE (creator = JWT user)
    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public CourseView createCourse(@Valid @RequestBody CourseForm dto) {

        Course c = new Course();
        c.setTitle(dto.title);
        c.setDescription(dto.description);
        c.setImage(dto.image);
        c.setCategory(dto.category);
        c.setCustomCategory(customCategoryOf(dto));
        c.setMandatory(Boolean.TRUE.equals(dto.mandatory));
        if (dto.deadline != null && dto.deadline.isBefore(java.time.LocalDate.now())) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "La date limite est déjà passée.");
        }
        c.setDeadline(dto.deadline);
        c.setContentType(contentTypeOf(dto));
        // La note n'est plus saisie dans le backoffice : elle est calculée
        // à partir des avis des apprenants (voir CourseReviewService).

        return CourseView.from(
                courseService.createCourse(c) // ✅ no creatorId
        );
    }

    // ✏️ UPDATE (admin OR creator only)
    @PutMapping("/{id}")
    public ResponseEntity<CourseView> updateCourse(
            @PathVariable Long id,
            @Valid @RequestBody CourseForm dto
    ) {

        Course c = new Course();
        c.setTitle(dto.title);
        c.setDescription(dto.description);
        c.setImage(dto.image);
        c.setCategory(dto.category);
        c.setCustomCategory(customCategoryOf(dto));
        c.setMandatory(Boolean.TRUE.equals(dto.mandatory));
        c.setDeadline(dto.deadline);
        // La note n'est plus saisie dans le backoffice : elle est calculée
        // à partir des avis des apprenants (voir CourseReviewService).

        return ResponseEntity.ok(
                CourseView.from(
                        courseService.updateCourse(id, c) // ✅ no creatorId
                )
        );
    }

    // ❌ DELETE (admin OR creator only)
    @DeleteMapping("/{id}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void deleteCourse(@PathVariable Long id) {
        courseService.deleteCourse(id);
    }

    /** {idUtilisateur: {total, published, pending}} : cours mis par chaque utilisateur. */
    @GetMapping("/count-by-creator")
    public java.util.Map<Long, CourseService.CreatorCourseCount> countByCreator() {
        return courseService.countByCreator();
    }

    @GetMapping("/myCourses")
    public List<CourseView> getMyCourses() {
        return courseService.getMyCourses().stream()
                .map(CourseView::from)
                .collect(Collectors.toList());
    }

    /**
     * Formulaire de cours (création / modification). Remplace CourseRequestDTO
     * dont le champ « stars » était obligatoire alors que la note n'est plus
     * saisie (elle vient des avis des apprenants). Ajoute le nom libre de la
     * catégorie quand « Autre » est choisi.
     */
    public static class CourseForm {
        @NotBlank(message = "le titre est obligatoire")
        @Size(min = 3, max = 150, message = "le titre doit contenir entre 3 et 150 caractères")
        public String title;

        @NotBlank(message = "la description est obligatoire")
        @Size(min = 10, max = 3000, message = "la description doit contenir entre 10 et 3000 caractères")
        public String description;

        @Size(max = 500, message = "l'URL de l'image ne doit pas dépasser 500 caractères")
        public String image;

        @NotNull(message = "la catégorie est obligatoire")
        public CourseCategory category;

        public String customCategory;

        /** Type de cours : EMPTY (vide), DOCUMENT (PDF + IA) ou VIDEO. */
        public String contentType;

        /** Cours obligatoire pour les collaborateurs (faux si absent). */
        public Boolean mandatory;

        /** Date limite pour terminer le cours (facultative), au format AAAA-MM-JJ. */
        public java.time.LocalDate deadline;
    }

    private static String contentTypeOf(CourseForm dto) {
        String type = dto.contentType == null ? "" : dto.contentType.trim().toUpperCase();
        return switch (type) {
            case "DOCUMENT", "VIDEO" -> type;
            default -> "EMPTY";
        };
    }

    /** « Autre » oblige à préciser la catégorie ; sinon le nom libre est ignoré. */
    private static String customCategoryOf(CourseForm dto) {
        if (dto.category != CourseCategory.OTHER) {
            return null;
        }
        String value = dto.customCategory == null ? "" : dto.customCategory.trim();
        if (value.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,
                    "Vous avez choisi « Autre » : précisez la catégorie du cours.");
        }
        if (value.length() > 80) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,
                    "La catégorie ne doit pas dépasser 80 caractères.");
        }
        return value;
    }
}