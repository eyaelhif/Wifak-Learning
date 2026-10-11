package wifak.bank.backend.Controllers;

import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import wifak.bank.backend.Services.CommunityService;

import java.util.List;

/**
 * Communauté du frontoffice.
 *
 * GET    /api/community/leaderboard          classement des apprenants et des formateurs
 * GET    /api/community/highlights           « À la une » de la page d'accueil (+ 6 meilleurs cours)
 * GET    /api/community/posts?tag=…          sujets de discussion avec leurs réponses
 * POST   /api/community/posts                nouveau sujet {title, tag, content}
 * POST   /api/community/posts/{id}/replies   répondre à un sujet ou à une réponse {content}
 * POST   /api/community/posts/{id}/like      aimer / ne plus aimer
 * DELETE /api/community/posts/{id}           supprimer son message (ou administrateur)
 */
@RestController
@RequestMapping("/api/community")
public class CommunityController {

    private final CommunityService communityService;

    public CommunityController(CommunityService communityService) {
        this.communityService = communityService;
    }

    @GetMapping("/leaderboard")
    public CommunityService.Leaderboard leaderboard() {
        return communityService.leaderboard();
    }

    @GetMapping("/highlights")
    public CommunityService.Highlights highlights() {
        return communityService.highlights();
    }

    @GetMapping("/posts")
    public List<CommunityService.PostView> posts(@RequestParam(required = false) String tag) {
        return communityService.posts(tag);
    }

    @PostMapping("/posts")
    @ResponseStatus(HttpStatus.CREATED)
    public CommunityService.PostView create(@RequestBody CommunityService.NewPost request) {
        return communityService.create(request);
    }

    @PostMapping("/posts/{id}/replies")
    @ResponseStatus(HttpStatus.CREATED)
    public CommunityService.PostView reply(@PathVariable Long id, @RequestBody CommunityService.NewReply request) {
        return communityService.reply(id, request);
    }

    @PostMapping("/posts/{id}/like")
    public CommunityService.LikeResult like(@PathVariable Long id) {
        return communityService.toggleLike(id);
    }

    @DeleteMapping("/posts/{id}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void delete(@PathVariable Long id) {
        communityService.delete(id);
    }
}
