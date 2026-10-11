package wifak.bank.backend.Services;

import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;
import wifak.bank.backend.entities.User;
import wifak.bank.backend.Repositories.UserRepository;

@Service
@RequiredArgsConstructor
public class CurrentUserService {

    private final UserRepository userRepository;

    public User getCurrentUser() {
        String email = SecurityContextHolder.getContext().getAuthentication().getName();

        return userRepository.findByEmail(email)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.UNAUTHORIZED, "Utilisateur introuvable."));
    }

    /**
     * Administrateur = rôle ADMIN ou profil « ADMIN » / « ADMINISTRATEUR ».
     * Un non-administrateur ne voit que ses propres cours dans le backoffice.
     */
    public boolean isAdmin(User user) {
        if (user == null) {
            return false;
        }
        if (user.getRole() != null && "ADMIN".equals(user.getRole().name())) {
            return true;
        }
        return user.getProfils() != null && user.getProfils().stream()
                .map(profil -> profil.getName() == null ? "" : profil.getName().trim().toUpperCase())
                .anyMatch(name -> name.equals("ADMIN") || name.equals("ADMINISTRATEUR"));
    }

    /** L'utilisateur possède-t-il l'une de ces permissions (via ses profils) ? */
    public boolean hasAnyPermission(User user, String... permissions) {
        if (user == null || user.getProfils() == null) {
            return false;
        }
        java.util.Set<String> wanted = java.util.Set.of(permissions);
        return user.getProfils().stream()
                .flatMap(profil -> profil.getPermissions().stream())
                .anyMatch(permission -> wanted.contains(permission.getName()));
    }
}