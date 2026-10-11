package wifak.bank.backend.Config;

import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;
import wifak.bank.backend.Repositories.LoginEventRepository;
import wifak.bank.backend.Repositories.UserRepository;
import wifak.bank.backend.entities.LoginEvent;
import wifak.bank.backend.entities.User;

/**
 * L'historique des connexions n'existait pas avant la page Statistiques :
 * au démarrage, chaque utilisateur déjà connecté au moins une fois reçoit
 * une première connexion à la date de sa « dernière connexion » connue.
 * Ne fait rien pour les utilisateurs qui ont déjà un historique.
 */
@Component
public class LoginHistoryInitializer implements ApplicationRunner {

    private final UserRepository userRepository;
    private final LoginEventRepository loginEventRepository;

    public LoginHistoryInitializer(UserRepository userRepository, LoginEventRepository loginEventRepository) {
        this.userRepository = userRepository;
        this.loginEventRepository = loginEventRepository;
    }

    @Override
    @Transactional
    public void run(ApplicationArguments args) {
        for (User user : userRepository.findAll()) {
            if (user.getLastLoginAt() != null && loginEventRepository.countByUserId(user.getId()) == 0) {
                LoginEvent event = new LoginEvent(user);
                event.setCreatedAt(user.getLastLoginAt());
                loginEventRepository.save(event);
            }
        }
    }
}
