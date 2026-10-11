package wifak.bank.backend.Controllers;

import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import wifak.bank.backend.Services.StatisticsService;

/**
 * Statistiques du backoffice.
 *
 * GET /api/statistics/overview      -> toute l'application (page Statistiques)
 * GET /api/statistics/users/{id}    -> un utilisateur (bouton « Statistiques » des utilisateurs)
 */
@RestController
@RequestMapping("/api/statistics")
@PreAuthorize("hasAnyAuthority('ADMIN', 'MANAGE_USERS', 'VIEW_STATISTICS')")
public class StatisticsController {

    private final StatisticsService statisticsService;

    public StatisticsController(StatisticsService statisticsService) {
        this.statisticsService = statisticsService;
    }

    @GetMapping("/overview")
    public StatisticsService.Overview overview() {
        return statisticsService.overview();
    }

    @GetMapping("/users/{id}")
    public StatisticsService.UserStatistics user(@PathVariable Long id) {
        return statisticsService.forUser(id);
    }
}
