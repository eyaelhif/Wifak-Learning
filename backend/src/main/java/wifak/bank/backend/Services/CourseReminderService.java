package wifak.bank.backend.Services;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import wifak.bank.backend.Repositories.CourseRepository;
import wifak.bank.backend.Repositories.EnrollmentRepository;
import wifak.bank.backend.Repositories.NotificationRepository;
import wifak.bank.backend.Repositories.UserRepository;
import wifak.bank.backend.entities.Course;
import wifak.bank.backend.entities.Enrollment;
import wifak.bank.backend.entities.User;
import wifak.bank.backend.entities.enums.RoleType;

import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.time.temporal.ChronoUnit;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Rappels des cours à terminer, envoyés dans la cloche des notifications.
 *
 * Chaque jour à 8 h (et au démarrage du serveur), pour chaque cours publié :
 *  - cours OBLIGATOIRE : chaque collaborateur actif qui ne l'a pas terminé est prévenu une fois
 *    (« nouveau cours obligatoire »), puis à l'approche de la date limite et en cas de retard ;
 *  - cours facultatif avec une date limite : seuls ceux qui l'ont commencé sont relancés.
 * Un même rappel n'est jamais envoyé deux fois à la même personne pour le même cours.
 */
@Service
public class CourseReminderService {

    private static final Logger log = LoggerFactory.getLogger(CourseReminderService.class);
    private static final DateTimeFormatter FR = DateTimeFormatter.ofPattern("dd/MM/yyyy");
    private static final int SOON_DAYS = 7;

    static final String ASSIGNED = "MANDATORY_ASSIGNED";
    static final String SOON = "DEADLINE_SOON";
    static final String LAST_DAY = "DEADLINE_LAST_DAY";
    static final String LATE = "DEADLINE_LATE";

    private final CourseRepository courseRepository;
    private final EnrollmentRepository enrollmentRepository;
    private final UserRepository userRepository;
    private final NotificationRepository notificationRepository;
    private final NotificationService notificationService;
    private final TransactionTemplate transactionTemplate;

    public CourseReminderService(CourseRepository courseRepository, EnrollmentRepository enrollmentRepository,
                                 UserRepository userRepository, NotificationRepository notificationRepository,
                                 NotificationService notificationService, PlatformTransactionManager transactionManager) {
        this.courseRepository = courseRepository;
        this.enrollmentRepository = enrollmentRepository;
        this.userRepository = userRepository;
        this.notificationRepository = notificationRepository;
        this.notificationService = notificationService;
        this.transactionTemplate = new TransactionTemplate(transactionManager);
    }

    @EventListener(ApplicationReadyEvent.class)
    public void atStartup() {
        sendRemindersSafely();
    }

    @Scheduled(cron = "0 0 8 * * *")
    public void everyMorning() {
        sendRemindersSafely();
    }

    private void sendRemindersSafely() {
        try {
            // Transaction ouverte ici : une erreur est seulement journalisée, elle ne bloque jamais
            // le démarrage du serveur.
            Integer sent = transactionTemplate.execute(status -> sendReminders(LocalDate.now()));
            if (sent != null && sent > 0) {
                log.info("Rappels de cours envoyés : {}", sent);
            }
        } catch (Exception ex) {
            log.warn("Rappels de cours non envoyés : {}", ex.getMessage());
        }
    }

    /** Envoie les rappels dus à la date {@code today} ; renvoie le nombre de rappels envoyés. */
    public int sendReminders(LocalDate today) {
        List<User> learners = userRepository.findAll().stream()
                .filter(u -> !Boolean.FALSE.equals(u.getActive()) && u.getRole() == RoleType.COLLABORATEUR)
                .toList();
        int sent = 0;
        for (Course course : courseRepository.findAll()) {
            if (!CoursePublicationService.PUBLISHED.equals(course.getPublicationStatus())) {
                continue;
            }
            if (!course.isMandatory() && course.getDeadline() == null) {
                continue;
            }
            Map<Long, Enrollment> byUser = new HashMap<>();
            for (Enrollment e : enrollmentRepository.findByCourseId(course.getId())) {
                byUser.put(e.getUser().getId(), e);
            }
            for (User user : learners) {
                if (course.getCreator() != null && user.getId().equals(course.getCreator().getId())) {
                    continue;   // pas de rappel à l'auteur du cours
                }
                Enrollment e = byUser.get(user.getId());
                if (e != null && e.getCompletedAt() != null) {
                    continue;   // déjà terminé
                }
                if (!course.isMandatory() && e == null) {
                    continue;   // cours facultatif jamais commencé : pas de relance
                }
                sent += remind(user, course, today);
            }
        }
        return sent;
    }

    private int remind(User user, Course course, LocalDate today) {
        String title = course.getTitle();
        String link = "/frontoffice/courses/" + course.getId() + "/ai";
        LocalDate deadline = course.getDeadline();
        int sent = 0;
        if (course.isMandatory()) {
            sent += once(user, course, ASSIGNED, "Nouveau cours obligatoire",
                    "« " + title + " » est obligatoire" + (deadline != null ? " : à terminer avant le "
                            + deadline.format(FR) + "." : "."), link);
        }
        if (deadline == null) {
            return sent;
        }
        long days = ChronoUnit.DAYS.between(today, deadline);
        if (days < 0) {
            sent += once(user, course, LATE, "Date limite dépassée",
                    "« " + title + " » devait être terminé le " + deadline.format(FR) + ". Termine-le dès que possible.", link);
        } else if (days <= 1) {
            sent += once(user, course, LAST_DAY, days == 0 ? "Dernier jour" : "À terminer demain",
                    "« " + title + " » est à terminer avant le " + deadline.format(FR) + ".", link);
        } else if (days <= SOON_DAYS) {
            sent += once(user, course, SOON, "Plus que " + days + " jours",
                    "« " + title + " » est à terminer avant le " + deadline.format(FR) + ".", link);
        }
        return sent;
    }

    private int once(User user, Course course, String type, String title, String message, String link) {
        if (notificationRepository.existsByRecipientIdAndCourseIdAndType(user.getId(), course.getId(), type)) {
            return 0;
        }
        notificationService.notify(user, type, title, message, link, course.getId());
        return 1;
    }
}
