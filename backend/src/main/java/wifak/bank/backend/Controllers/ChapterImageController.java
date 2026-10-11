package wifak.bank.backend.Controllers;

import org.springframework.core.io.Resource;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;
import wifak.bank.backend.Services.ChapterImageService;

import java.util.List;
import java.util.Map;
import java.util.concurrent.TimeUnit;

/**
 * Images des chapitres (cours vides).
 *
 * GET    /api/chapters/{chapterId}/images        liste des images du chapitre
 * POST   /api/chapters/{chapterId}/images        ajouter une image (multipart « file », « caption » facultatif)
 * PUT    /api/chapter-images/{imageId}           modifier la légende ({ "caption": "..." })
 * GET    /api/chapter-images/{imageId}/file      le fichier image (public : une balise <img> n'envoie pas le jeton)
 * DELETE /api/chapter-images/{imageId}           supprimer l'image
 */
@RestController
@RequestMapping("/api")
public class ChapterImageController {

    private final ChapterImageService imageService;

    public ChapterImageController(ChapterImageService imageService) {
        this.imageService = imageService;
    }

    @GetMapping("/chapters/{chapterId}/images")
    public List<ChapterImageService.ImageView> list(@PathVariable Long chapterId) {
        return imageService.list(chapterId);
    }

    @PostMapping(value = "/chapters/{chapterId}/images", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    @ResponseStatus(HttpStatus.CREATED)
    public ChapterImageService.ImageView upload(@PathVariable Long chapterId,
                                                @RequestParam("file") MultipartFile file,
                                                @RequestParam(value = "caption", required = false) String caption) {
        return imageService.upload(chapterId, file, caption);
    }

    @PutMapping("/chapter-images/{imageId}")
    public ChapterImageService.ImageView updateCaption(@PathVariable Long imageId, @RequestBody Map<String, String> body) {
        return imageService.updateCaption(imageId, body == null ? null : body.get("caption"));
    }

    @GetMapping("/chapter-images/{imageId}/file")
    public ResponseEntity<Resource> file(@PathVariable Long imageId) {
        ChapterImageService.ImageFile image = imageService.read(imageId);
        MediaType type = image.mime() == null ? MediaType.APPLICATION_OCTET_STREAM : MediaType.parseMediaType(image.mime());
        return ResponseEntity.ok()
                .contentType(type)
                .cacheControl(CacheControl.maxAge(7, TimeUnit.DAYS))
                .body(image.resource());
    }

    @DeleteMapping("/chapter-images/{imageId}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void delete(@PathVariable Long imageId) {
        imageService.delete(imageId);
    }
}
