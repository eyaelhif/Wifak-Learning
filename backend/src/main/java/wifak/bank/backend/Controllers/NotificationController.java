package wifak.bank.backend.Controllers;

import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;
import wifak.bank.backend.Services.NotificationService;
import wifak.bank.backend.Services.NotificationService.NotificationList;

/**
 * GET  /api/notifications/me?limit=20  -> {unreadCount, items}
 * POST /api/notifications/{id}/read    -> marque une notification comme lue
 * POST /api/notifications/read-all     -> marque tout comme lu
 */
@RestController
@RequestMapping("/api/notifications")
@PreAuthorize("isAuthenticated()")
public class NotificationController {

    private final NotificationService notificationService;

    public NotificationController(NotificationService notificationService) {
        this.notificationService = notificationService;
    }

    @GetMapping("/me")
    public NotificationList getMine(@RequestParam(defaultValue = "20") int limit) {
        return notificationService.getMine(limit);
    }

    @PostMapping("/{id}/read")
    public NotificationList markRead(@PathVariable Long id) {
        return notificationService.markRead(id);
    }

    @PostMapping("/read-all")
    public NotificationList markAllRead() {
        return notificationService.markAllRead();
    }
}
