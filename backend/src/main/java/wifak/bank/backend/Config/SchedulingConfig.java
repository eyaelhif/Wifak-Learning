package wifak.bank.backend.Config;

import org.springframework.context.annotation.Configuration;
import org.springframework.scheduling.annotation.EnableScheduling;

/** Active les tâches planifiées (rappels quotidiens des cours à terminer, CourseReminderService). */
@Configuration
@EnableScheduling
public class SchedulingConfig {
}
