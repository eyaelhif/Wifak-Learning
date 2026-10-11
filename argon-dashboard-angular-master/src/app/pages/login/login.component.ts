import { Component, OnDestroy, OnInit } from '@angular/core';
import { FormBuilder, FormGroup, Validators } from '@angular/forms';
import { Router } from '@angular/router';
import { finalize } from 'rxjs';

import { AuthService } from '../../services/auth.service';
import { PASSWORD_RULES, PasswordRule, passwordAlertMessage, strongPasswordValidator } from '../../validators/password.validator';

@Component({
  selector: 'app-login',
  templateUrl: './login.component.html',
  styleUrls: ['./login.component.scss']
})
export class LoginComponent implements OnInit, OnDestroy {
  form: FormGroup;
  registerForm: FormGroup;
  loading = false;
  error = '';
  showRegister = false;
  readonly passwordRules = PASSWORD_RULES;

  constructor(
    private fb: FormBuilder,
    private authService: AuthService,
    private router: Router
  ) {
    this.form = this.fb.group({
      email: ['', [Validators.required, Validators.email]],
      password: ['', Validators.required],
      remember: [false]
    });

    this.registerForm = this.fb.group({
      fullName: ['', [Validators.required, Validators.minLength(2)]],
      email: ['', [Validators.required, Validators.email]],
      password: ['', [Validators.required, strongPasswordValidator()]],
      terms: [false, Validators.requiredTrue]
    });
  }

  ngOnInit(): void {
    if (window.location.href.includes('logout=true')) {
      this.authService.clearSession();
      this.router.navigate(['/login'], { replaceUrl: true });
      return;
    }

    if (this.authService.isAuthenticated()) {
      this.redirectAfterLogin();
    }
  }

  ngOnDestroy(): void {}

  toggleRegister(): void {
    this.showRegister = !this.showRegister;
    this.error = '';
  }

  ruleOk(rule: PasswordRule): boolean {
    return rule.test(this.registerForm.get('password')?.value || '');
  }

  login(): void {
    if (this.form.invalid) {
      this.error = 'Saisissez votre adresse e-mail et votre mot de passe.';
      this.form.markAllAsTouched();
      return;
    }

    this.loading = true;
    this.error = '';
    const { email, password, remember } = this.form.value;

    this.authService.login(email, password, remember).pipe(
      finalize(() => (this.loading = false))
    ).subscribe({
      next: () => this.redirectAfterLogin(),
      error: (err) => {
        this.error = err?.status === 0
          ? 'Le serveur ne répond pas. Démarrez Spring Boot sur http://localhost:8089.'
          : (err?.error?.message || 'E-mail ou mot de passe incorrect.');
      }
    });
  }

  register(): void {
    const typedPassword = this.registerForm.get('password')?.value || '';
    const passwordError = typedPassword ? passwordAlertMessage(typedPassword) : 'Le mot de passe est obligatoire.';
    if (passwordError) {
      this.error = passwordError;
      this.registerForm.markAllAsTouched();
      return;
    }
    if (this.registerForm.get('terms')?.invalid) {
      this.error = 'Vous devez accepter la politique de confidentialité.';
      this.registerForm.markAllAsTouched();
      return;
    }
    if (this.registerForm.invalid) {
      this.error = 'Veuillez renseigner un nom et une adresse e-mail valide.';
      this.registerForm.markAllAsTouched();
      return;
    }

    this.loading = true;
    this.error = '';
    const { fullName, email, password } = this.registerForm.value;

    this.authService.register(fullName, email, password).pipe(
      finalize(() => (this.loading = false))
    ).subscribe({
      next: () => {
        this.showRegister = false;
        this.form.patchValue({ email, password });
      },
      error: (err) => {
        this.error = err?.status === 0
          ? 'Le serveur ne répond pas. Démarrez Spring Boot sur http://localhost:8089.'
          : (err?.error?.message || 'L\'inscription a échoué. Veuillez réessayer.');
      }
    });
  }

  redirectAfterLogin(): void {
    if (this.authService.hasBackofficeAccess()) {
      this.router.navigate(['/admin/dashboard']);
      return;
    }

    window.location.href = this.authService.buildFrontofficeSessionUrl();
  }
}
