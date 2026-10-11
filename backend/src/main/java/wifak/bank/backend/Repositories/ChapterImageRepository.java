package wifak.bank.backend.Repositories;

import org.springframework.data.jpa.repository.JpaRepository;
import wifak.bank.backend.entities.ChapterImage;

import java.util.List;

public interface ChapterImageRepository extends JpaRepository<ChapterImage, Long> {

    List<ChapterImage> findByChapterIdOrderByIdAsc(Long chapterId);

    List<ChapterImage> findByChapterCourseIdOrderByIdAsc(Long courseId);

    long countByChapterId(Long chapterId);
}
