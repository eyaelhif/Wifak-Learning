package wifak.bank.backend.Services;

import java.util.ArrayList;
import java.util.List;

/**
 * Règles de mot de passe des comptes Wifak Learning :
 * au moins 6 caractères, une lettre minuscule, une lettre majuscule et un chiffre.
 * Les mêmes règles sont vérifiées dans le backoffice (formulaire utilisateur,
 * inscription) ; elles sont revérifiées ici pour qu'aucun appel direct à l'API
 * ne puisse créer un compte avec un mot de passe faible.
 */
public final class PasswordPolicy {

    public static final int MIN_LENGTH = 6;

    private PasswordPolicy() {
    }

    /** Liste des règles non respectées (vide si le mot de passe est valide). */
    public static List<String> problems(String password) {
        String value = password == null ? "" : password;
        List<String> missing = new ArrayList<>();
        if (value.length() < MIN_LENGTH) missing.add("au moins " + MIN_LENGTH + " caractères");
        if (!value.chars().anyMatch(Character::isLowerCase)) missing.add("une lettre minuscule");
        if (!value.chars().anyMatch(Character::isUpperCase)) missing.add("une lettre majuscule");
        if (!value.chars().anyMatch(Character::isDigit)) missing.add("un chiffre");
        return missing;
    }

    /** Lève une IllegalArgumentException (réponse 400) si le mot de passe est trop faible. */
    public static void check(String password) {
        List<String> missing = problems(password);
        if (!missing.isEmpty()) {
            throw new IllegalArgumentException("Mot de passe trop faible : il doit contenir "
                    + String.join(", ", missing) + ".");
        }
    }
}
