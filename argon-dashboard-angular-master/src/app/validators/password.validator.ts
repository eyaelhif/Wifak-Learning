import { AbstractControl, ValidationErrors, ValidatorFn } from '@angular/forms';

/** Une règle du mot de passe, affichée sous forme de liste à cocher. */
export interface PasswordRule {
  key: 'length' | 'lower' | 'upper' | 'digit';
  label: string;
  test: (value: string) => boolean;
}

export const PASSWORD_MIN_LENGTH = 6;

/**
 * Règles de mot de passe Wifak Learning (identiques au backend,
 * voir PasswordPolicy.java) : 6 caractères minimum, une minuscule,
 * une majuscule et un chiffre.
 */
export const PASSWORD_RULES: PasswordRule[] = [
  { key: 'length', label: `Au moins ${PASSWORD_MIN_LENGTH} caractères`, test: (v) => v.length >= PASSWORD_MIN_LENGTH },
  { key: 'lower', label: 'Une lettre minuscule (a-z)', test: (v) => /[a-z]/.test(v) },
  { key: 'upper', label: 'Une lettre majuscule (A-Z)', test: (v) => /[A-Z]/.test(v) },
  { key: 'digit', label: 'Un chiffre (0-9)', test: (v) => /\d/.test(v) }
];

/** Règles non respectées par le mot de passe. */
export function missingPasswordRules(value: string | null | undefined): PasswordRule[] {
  const password = value || '';
  return PASSWORD_RULES.filter((rule) => !rule.test(password));
}

/** Message d'alerte listant ce qui manque, ou chaîne vide si le mot de passe est valide. */
export function passwordAlertMessage(value: string | null | undefined): string {
  const missing = missingPasswordRules(value);
  if (!missing.length) {
    return '';
  }
  return 'Mot de passe trop faible. Il doit contenir : '
    + missing.map((rule) => rule.label.charAt(0).toLowerCase() + rule.label.slice(1)).join(', ') + '.';
}

/** Validateur Angular : erreur « weakPassword » tant qu'une règle n'est pas respectée. */
export function strongPasswordValidator(): ValidatorFn {
  return (control: AbstractControl): ValidationErrors | null => {
    const value = control.value || '';
    if (!value) {
      return null; // « required » s'en charge
    }
    const missing = missingPasswordRules(value);
    return missing.length ? { weakPassword: missing.map((rule) => rule.key) } : null;
  };
}
