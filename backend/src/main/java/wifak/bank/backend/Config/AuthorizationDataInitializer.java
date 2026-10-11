package wifak.bank.backend.Config;

import lombok.RequiredArgsConstructor;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;
import wifak.bank.backend.Repositories.PermissionRepository;
import wifak.bank.backend.Repositories.ProfilRepository;
import wifak.bank.backend.Repositories.UserRepository;
import wifak.bank.backend.entities.Permission;
import wifak.bank.backend.entities.Profil;
import wifak.bank.backend.entities.User;
import wifak.bank.backend.entities.enums.RoleType;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;

@Component
@RequiredArgsConstructor
public class AuthorizationDataInitializer implements ApplicationRunner {

    private static final String ADMIN_PROFIL_NAME = "ADMIN";

    /**
     * Catalogue FIXE des permissions de l'application.
     *
     * Les permissions ne se créent plus depuis le backoffice : elles
     * correspondent aux fonctionnalités réellement protégées dans le code.
     * Un administrateur crée des PROFILS et leur attribue ces permissions.
     * Ce catalogue est (re)synchronisé à chaque démarrage.
     */
    public static final Map<String, String> DEFAULT_PERMISSIONS = new LinkedHashMap<>();

    static {
        // Utilisateurs & accès
        DEFAULT_PERMISSIONS.put("MANAGE_USERS", "Utilisateurs : créer, modifier, désactiver et supprimer des comptes");
        DEFAULT_PERMISSIONS.put("MANAGE_PROFILS", "Profils : créer des profils et leur attribuer des permissions");
        // Cours
        DEFAULT_PERMISSIONS.put("VIEW_COURSES", "Cours : consulter la liste des cours et leur contenu dans le backoffice");
        DEFAULT_PERMISSIONS.put("CREATE_COURSE", "Cours : créer un nouveau cours");
        DEFAULT_PERMISSIONS.put("EDIT_COURSE", "Cours : modifier un cours, ses chapitres et ses leçons");
        DEFAULT_PERMISSIONS.put("DELETE_COURSE", "Cours : supprimer un cours");
        // Contenu IA
        DEFAULT_PERMISSIONS.put("GENERATE_AI_CONTENT", "IA : importer un PDF et lancer l'analyse IA (slides, flashcards, quiz)");
        DEFAULT_PERMISSIONS.put("VALIDATE_CONTENT", "IA : valider et publier le contenu généré dans le frontoffice");
        // Quiz
        DEFAULT_PERMISSIONS.put("CREATE_QUIZ", "Quiz : créer des quiz");
        DEFAULT_PERMISSIONS.put("EDIT_QUIZ", "Quiz : modifier des quiz");
        DEFAULT_PERMISSIONS.put("DELETE_QUIZ", "Quiz : supprimer des quiz");
        // Suivi
        DEFAULT_PERMISSIONS.put("VIEW_STATISTICS", "Suivi : voir les statistiques, la progression des apprenants et les avis");
    }

    private final PermissionRepository permissionRepository;
    private final ProfilRepository profilRepository;
    private final UserRepository userRepository;

    @Override
    @Transactional
    public void run(ApplicationArguments args) {
        Set<Permission> adminPermissions = DEFAULT_PERMISSIONS.entrySet()
                .stream()
                .map(entry -> {
                    Permission permission = permissionRepository.findByName(entry.getKey())
                            .orElseGet(() -> Permission.builder().name(entry.getKey()).build());
                    // Description toujours alignée sur le catalogue.
                    permission.setDescription(entry.getValue());
                    return permissionRepository.save(permission);
                })
                .collect(Collectors.toSet());

        Profil adminProfil = profilRepository.findByName(ADMIN_PROFIL_NAME)
                .orElseGet(() -> profilRepository.save(
                        Profil.builder()
                                .name(ADMIN_PROFIL_NAME)
                                .build()
                ));

        adminProfil.getPermissions().addAll(adminPermissions);
        profilRepository.save(adminProfil);

        userRepository.findAll()
                .stream()
                .filter(user -> user.getRole() == RoleType.ADMIN)
                .forEach(user -> assignAdminProfil(user, adminProfil));
    }

    private void assignAdminProfil(User user, Profil adminProfil) {
        boolean alreadyAssigned = user.getProfils()
                .stream()
                .anyMatch(profil -> ADMIN_PROFIL_NAME.equals(profil.getName()));

        if (alreadyAssigned) {
            return;
        }

        user.getProfils().add(adminProfil);
        userRepository.save(user);
    }
}
