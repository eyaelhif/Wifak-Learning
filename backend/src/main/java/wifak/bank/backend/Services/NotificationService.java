package wifak.bank.backend.Services;

import org.springframework.data.domain.PageRequest;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import wifak.bank.backend.Repositories.NotificationRepository;
import wifak.bank.backend.entities.Notification;
import wifak.bank.backend.entities.User;

import java.time.LocalDateTime;
import java.util.List;

/** Notifications du backoffice (cloche de la barre du haut). */
@Service
@Transactional
public class NotificationService {

    public record NotificationView(Long id, String type, String title, String message, String link,
                                   Long courseId, boolean read, LocalDateTime createdAt) {}

    public record NotificationList(long unreadCount, List<NotificationView> items) {}

    private final NotificationRepository repository;
    private final CurrentUserService currentUserService;

    public NotificationService(NotificationRepository repository, CurrentUserService currentUserService) {
        this.repository = repository;
        this.currentUserService = currentUserService;
    }

    public void notify(User recipient, String type, String title, String message, String link, Long courseId) {
        if (recipient == null) {
            return;
        }
        Notification n = new Notification();
        n.setRecipient(recipient);
        n.setType(type);
        n.setTitle(title.length() > 200 ? title.substring(0, 200) : title);
        n.setMessage(message != null && message.length() > 2000 ? message.substring(0, 2000) : message);
        n.setLink(link);
        n.setCourseId(courseId);
        n.setRead(false);
        repository.save(n);
    }

    @Transactional(readOnly = true)
    public NotificationList getMine(int limit) {
        User me = currentUserService.getCurrentUser();
        int size = Math.max(1, Math.min(limit, 100));
        List<NotificationView> items = repository
                .findByRecipientIdOrderByCreatedAtDesc(me.getId(), PageRequest.of(0, size))
                .stream().map(NotificationService::toView).toList();
        return new NotificationList(repository.countByRecipientIdAndReadFalse(me.getId()), items);
    }

    public NotificationList markRead(Long id) {
        User me = currentUserService.getCurrentUser();
        Notification n = repository.findById(id)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Notification introuvable."));
        if (!n.getRecipient().getId().equals(me.getId())) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "Cette notification ne vous appartient pas.");
        }
        n.setRead(true);
        repository.save(n);
        return getMine(20);
    }

    public NotificationList markAllRead() {
        User me = currentUserService.getCurrentUser();
        repository.markAllRead(me.getId());
        return getMine(20);
    }

    private static NotificationView toView(Notification n) {
        return new NotificationView(n.getId(), n.getType(), n.getTitle(), n.getMessage(), n.getLink(),
                n.getCourseId(), Boolean.TRUE.equals(n.getRead()), n.getCreatedAt());
    }
}
