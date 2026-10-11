import { Component, OnInit } from '@angular/core';
import { FormBuilder, FormGroup, Validators } from '@angular/forms';
import { Router } from '@angular/router';
import { finalize } from 'rxjs';

import { AuthService } from '../../services/auth.service';
import { PASSWORD_RULES, PasswordRule, passwordAlertMessage, strongPasswordValidator } from '../../validators/password.validator';

@Component({
  selector: 'app-register',
  templateUrl: './register.component.html',
  styleUrls: ['./register.component.scss']
})
export class RegisterComponent implements OnInit {
  form: FormGroup;
  loading = false;
  error = '';
  readonly passwordRules = PASSWORD_RULES;

  constructor(
    private fb: FormBuilder,
    private authService: AuthService,
    private router: Router
  ) {
    this.form = this.fb.group({
      fullName: ['', Validators.required],
      email: ['', [Validators.required, Validators.email]],
      password: ['', [Validators.required, strongPasswordValidator()]],
      terms: [false, Validators.requiredTrue]
    });
  }

  ngOnInit() {
  }

  ruleOk(rule: PasswordRule): boolean {
    return rule.test(this.form.get('password')?.value || '');
  }

  register(): void {
    const typedPassword = this.form.get('password')?.value || '';
    const passwordError = typedPassword ? passwordAlertMessage(typedPassword) : 'Le mot de passe est obligatoire.';
    if (passwordError) {
      this.error = passwordError;
      this.form.markAllAsTouched();
      return;
    }
    if (this.form.get('terms')?.invalid) {
      this.error = 'Vous devez accepter la politique de confidentialité.';
      this.form.markAllAsTouched();
      return;
    }
    if (this.form.invalid) {
      this.error = 'Veuillez renseigner un nom et une adresse e-mail valide.';
      this.form.markAllAsTouched();
      return;
    }

    this.loading = true;
    this.error = '';
    const { fullName, email, password } = this.form.value;

    this.authService.register(fullName, email, password, true).pipe(
      finalize(() => (this.loading = false))
    ).subscribe({
      next: () => this.router.navigate(['/dashboard']),
      error: (err) => {
        if (err?.status === 0) {
          this.error = 'Le serveur ne répond pas. Démarrez Spring Boot sur http://localhost:8089.';
          return;
        }

        if (err?.status === 400) {
          this.error = err?.error?.message || err?.error?.error || 'Cet e-mail est déjà utilisé ou les informations sont invalides.';
          return;
        }

        if (err?.status === 500) {
          this.error = err?.error?.message || 'Erreur du serveur lors de la création du compte.';
          return;
        }

        this.error = 'Impossible de créer le compte. Vérifiez vos informations.';
      }
    });
  }
}
