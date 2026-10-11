package wifak.bank.backend.Controllers;

import org.springframework.http.CacheControl;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;
import wifak.bank.backend.Services.UserProfileService;
import wifak.bank.backend.Services.UserProfileService.MyProfile;
import wifak.bank.backend.Services.UserProfileService.ProfileUpdate;

import java.util.concurrent.TimeUnit;

/**
 * Profil de l'utilisateur connecté (page « Mon profil » du backoffice) et
 * photos de profil.
 *
 * GET    /api/users/me/profile   -> profil complet (cours créés, cours suivis, stats)
 * PUT    /api/users/me/profile   -> modifier son nom
 * POST   /api/users/me/avatar    -> envoyer une photo (multipart, champ "file", 2 Mo max)
 * DELETE /api/users/me/avatar    -> retirer sa photo
 * GET    /api/users/{id}/avatar  -> image (publique, pour les balises <img>)
 */
@RestController
@RequestMapping("/api/users")
public class UserProfileController {

    private final UserProfileService profileService;

    public UserProfileController(UserProfileService profileService) {
        this.profileService = profileService;
    }

    @GetMapping("/me/profile")
    @PreAuthorize("isAuthenticated()")
    public MyProfile getMyProfile() {
        return profileService.getMyProfile();
    }

    @PutMapping("/me/profile")
    @PreAuthorize("isAuthenticated()")
    public MyProfile updateMyProfile(@RequestBody ProfileUpdate update) {
        return profileService.updateMyProfile(update);
    }

    @PostMapping(value = "/me/avatar", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    @PreAuthorize("isAuthenticated()")
    public MyProfile uploadMyAvatar(@RequestPart("file") MultipartFile file) {
        return profileService.uploadMyAvatar(file);
    }

    @DeleteMapping("/me/avatar")
    @PreAuthorize("isAuthenticated()")
    public MyProfile deleteMyAvatar() {
        return profileService.deleteMyAvatar();
    }

    @GetMapping("/{id}/avatar")
    public ResponseEntity<byte[]> getAvatar(@PathVariable Long id) {
        return profileService.getAvatar(id)
                .map(a -> ResponseEntity.ok()
                        .contentType(MediaType.parseMediaType(a.contentType()))
                        .cacheControl(CacheControl.maxAge(1, TimeUnit.HOURS))
                        .body(a.data()))
                .orElseGet(() -> ResponseEntity.notFound().build());
    }
}
