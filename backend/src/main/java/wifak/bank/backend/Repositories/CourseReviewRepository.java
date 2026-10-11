package wifak.bank.backend.Repositories;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import wifak.bank.backend.entities.CourseReview;

import java.util.List;
import java.util.Optional;

public interface CourseReviewRepository extends JpaRepository<CourseReview, Long> {

    List<CourseReview> findByCourseIdOrderByUpdatedAtDesc(Long courseId);

    Optional<CourseReview> findByCourseIdAndUserId(Long courseId, Long userId);

    long countByCourseId(Long courseId);

    @Query("select avg(r.rating) from CourseReview r where r.course.id = :courseId")
    Double averageRating(@Param("courseId") Long courseId);

    /** Une ligne par cours noté : [courseId, moyenne, nombre d'avis]. */
    @Query("select r.course.id, avg(r.rating), count(r) from CourseReview r group by r.course.id")
    List<Object[]> ratingStatsByCourse();

    List<CourseReview> findByUserId(Long userId);
}
