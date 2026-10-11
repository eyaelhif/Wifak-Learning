package wifak.bank.backend.Controllers;

import org.springframework.core.io.Resource;
import org.springframework.http.CacheControl;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;
import wifak.bank.backend.Services.CourseVideoService;

/**
 * Vidéo d'un cours.
 *
 * POST   /api/courses/{courseId}/video   importer / remplacer la vidéo (multipart « file »)
 * GET    /api/courses/{courseId}/video   lecture en streaming (requêtes Range gérées par Spring)
 * DELETE /api/courses/{courseId}/video   supprimer la vidéo
 */
@RestController
@RequestMapping("/api/courses/{courseId}/video")
public class CourseVideoController {

    private final CourseVideoService videoService;

    public CourseVideoController(CourseVideoService videoService) {
        this.videoService = videoService;
    }

    @PostMapping(consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public CourseView upload(@PathVariable Long courseId, @RequestParam("file") MultipartFile file) {
        return CourseView.from(videoService.upload(courseId, file));
    }

    @GetMapping
    public ResponseEntity<Resource> stream(@PathVariable Long courseId) {
        CourseVideoService.VideoFile video = videoService.read(courseId);
        MediaType type = video.mime() == null ? MediaType.APPLICATION_OCTET_STREAM : MediaType.parseMediaType(video.mime());
        return ResponseEntity.ok()
                .contentType(type)
                .cacheControl(CacheControl.noCache())
                .body(video.resource());
    }

    @DeleteMapping
    public CourseView delete(@PathVariable Long courseId) {
        return CourseView.from(videoService.delete(courseId));
    }
}
