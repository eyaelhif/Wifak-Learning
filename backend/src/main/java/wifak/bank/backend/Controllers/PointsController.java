package wifak.bank.backend.Controllers;

import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;
import wifak.bank.backend.Services.PointsService;
import wifak.bank.backend.Services.PointsService.PointsSummary;
import wifak.bank.backend.Services.UserService;

import java.util.Map;

/**
 * Points des utilisateurs.
 *
 * GET  /api/points/me            -> total, niveau, série de jours, derniers gains, barème
 * POST /api/points/daily-visit   -> points de la visite du jour (une fois par jour)
 * GET  /api/points/users         -> {userId: total} pour la liste des utilisateurs (backoffice)
 * GET  /api/points/users/{id}    -> détail des points d'un utilisateur (backoffice)
 */
@RestController
@RequestMapping("/api/points")
public class PointsController {

    private final PointsService pointsService;
    private final UserService userService;

    public PointsController(PointsService pointsService, UserService userService) {
        this.pointsService = pointsService;
        this.userService = userService;
    }

    @GetMapping("/me")
    @PreAuthorize("isAuthenticated()")
    public PointsSummary getMyPoints() {
        return pointsService.getMySummary();
    }

    @PostMapping("/daily-visit")
    @PreAuthorize("isAuthenticated()")
    public PointsSummary recordDailyVisit() {
        return pointsService.recordDailyVisit();
    }

    @GetMapping("/users")
    @PreAuthorize("hasAnyAuthority('ADMIN', 'MANAGE_USERS', 'VIEW_STATISTICS')")
    public Map<Long, Long> getTotalsByUser() {
        return pointsService.totalsByUser();
    }

    @GetMapping("/users/{id}")
    @PreAuthorize("hasAnyAuthority('ADMIN', 'MANAGE_USERS', 'VIEW_STATISTICS')")
    public PointsSummary getUserPoints(@PathVariable Long id) {
        return pointsService.getSummaryForUser(userService.getUserById(id));
    }
}
