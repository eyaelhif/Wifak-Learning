package wifak.bank.backend.Controllers;

import wifak.bank.backend.Dtos.Course.CourseResponseDTO;
import wifak.bank.backend.entities.Course;

/**
 * Réponse « cours » enrichie : en plus des champs de CourseResponseDTO, elle
 * donne le nom libre de la catégorie (quand « Autre » est choisi) et le
 * libellé français de la catégorie à afficher.
 */
public class CourseView extends CourseResponseDTO {

    public String customCategory;
    public String categoryLabel;
    public boolean mandatory;
    public java.time.LocalDate deadline;
    // EMPTY, DOCUMENT ou VIDEO ; informations sur la vidéo importée
    public String contentType;
    public boolean hasVideo;
    public String videoOriginalName;
    public Long videoSize;

    public static CourseView from(Course course) {
        CourseResponseDTO base = CourseResponseDTO.fromEntity(course);
        CourseView view = new CourseView();
        view.id = base.id;
        view.title = base.title;
        view.description = base.description;
        view.image = base.image;
        view.category = base.category;
        view.createdAt = base.createdAt;
        view.stars = base.stars;
        view.creatorId = base.creatorId;
        view.creatorFullName = base.creatorFullName;
        view.creatorEmail = base.creatorEmail;
        view.customCategory = course.getCustomCategory();
        view.categoryLabel = course.getCategoryLabel();
        view.mandatory = course.isMandatory();
        view.deadline = course.getDeadline();
        view.contentType = course.getContentType();
        view.hasVideo = course.hasVideo();
        view.videoOriginalName = course.getVideoOriginalName();
        view.videoSize = course.getVideoSize();
        return view;
    }
}
