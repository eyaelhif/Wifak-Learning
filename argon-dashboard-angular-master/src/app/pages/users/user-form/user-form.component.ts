import { Component, OnInit } from '@angular/core';
import { FormBuilder, FormGroup, Validators } from '@angular/forms';
import { ActivatedRoute, Router } from '@angular/router';
import { finalize } from 'rxjs';

import { UserService } from '../../../services/user.service';
import { PASSWORD_RULES, PasswordRule, passwordAlertMessage, strongPasswordValidator } from '../../../validators/password.validator';

@Component({
  selector: 'app-user-form',
  templateUrl: './user-form.component.html',
  styleUrls: ['./user-form.component.scss']
})
export class UserFormComponent implements OnInit {
  form: FormGroup;
  userId: number | null = null;
  loading = false;
  saving = false;
  error = '';
  readonly passwordRules = PASSWORD_RULES;
  showPassword = false;

  constructor(
    private fb: FormBuilder,
    private route: ActivatedRoute,
    private router: Router,
    private userService: UserService
  ) {
    this.form = this.fb.group({
      fullName: ['', Validators.required],
      email: ['', [Validators.required, Validators.email]],
      password: [''],
      active: [true]
    });
  }

  ngOnInit(): void {
    const id = this.route.snapshot.paramMap.get('id');
    this.userId = id ? Number(id) : null;

    if (this.userId) {
      this.loadUser(this.userId);
    } else {
      // Nouveau compte : mot de passe obligatoire et robuste
      // (6 caractères min., une minuscule, une majuscule et un chiffre).
      this.form.get('password')?.setValidators([Validators.required, strongPasswordValidator()]);
      this.form.get('password')?.updateValueAndValidity();
    }
  }

  get passwordValue(): string {
    return this.form.get('password')?.value || '';
  }

  ruleOk(rule: PasswordRule): boolean {
    return rule.test(this.passwordValue);
  }

  save(): void {
    if (!this.userId) {
      const passwordError = this.passwordValue
        ? passwordAlertMessage(this.passwordValue)
        : 'Le mot de passe est obligatoire.';
      if (passwordError) {
        this.error = passwordError;
        this.form.markAllAsTouched();
        return;
      }
    }
    if (this.form.invalid) {
      this.error = 'Veuillez corriger les champs signalés en rouge.';
      this.form.markAllAsTouched();
      return;
    }

    this.saving = true;
    this.error = '';
    const payload = { ...this.form.value };
    if (this.userId) {
      delete payload.password;
    }

    const request = this.userId
      ? this.userService.updateUser(this.userId, payload)
      : this.userService.createUser(payload);

    request.pipe(finalize(() => (this.saving = false))).subscribe({
      next: () => this.router.navigate(['/admin/users']),
      error: (err) => (this.error = err?.error?.message || 'Impossible d\'enregistrer l\'utilisateur.')
    });
  }

  private loadUser(id: number): void {
    this.loading = true;
    this.userService.getUser(id).pipe(finalize(() => (this.loading = false))).subscribe({
      next: (user) => this.form.patchValue({ ...user, password: '' }),
      error: () => (this.error = 'Impossible de charger l\'utilisateur.')
    });
  }
}
