import { AfterViewInit, Component, ElementRef, NgZone, OnDestroy, OnInit, ViewChild } from '@angular/core';
import { FormBuilder, FormGroup, Validators } from '@angular/forms';
import { Router } from '@angular/router';
import { finalize } from 'rxjs';

import { AuthService } from '../../services/auth.service';
import { PASSWORD_RULES, PasswordRule, passwordAlertMessage, strongPasswordValidator } from '../../validators/password.validator';
import { WIFAK_FEATHERS, WIFAK_WORD_AR, WIFAK_WORD_LAT } from './wifak-logo.paths';

interface Facet { d: string; fill: string; }

@Component({
  selector: 'app-login',
  templateUrl: './login.component.html',
  styleUrls: ['./login.component.scss']
})
export class LoginComponent implements OnInit, AfterViewInit, OnDestroy {
  form: FormGroup;
  registerForm: FormGroup;
  loading = false;
  error = '';
  showRegister = false;
  showPassword = false;
  readonly passwordRules = PASSWORD_RULES;

  // Scène Origami
  readonly feathers = WIFAK_FEATHERS;
  readonly wordAr = WIFAK_WORD_AR;
  readonly wordLat = WIFAK_WORD_LAT;
  readonly facets: Facet[] = LoginComponent.buildFacets();

  @ViewChild('stage') stageRef?: ElementRef<HTMLElement>;
  @ViewChild('logo') logoRef?: ElementRef<HTMLElement>;
  private frame = 0;
  private detachTilt?: () => void;

  constructor(
    private fb: FormBuilder,
    private authService: AuthService,
    private router: Router,
    private zone: NgZone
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

  ngAfterViewInit(): void {
    this.startTilt();
  }

  ngOnDestroy(): void {
    cancelAnimationFrame(this.frame);
    this.detachTilt?.();
  }

  toggleRegister(): void {
    this.showRegister = !this.showRegister;
    this.showPassword = false;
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

  /** Inclinaison 3D du logo qui suit la souris (hors zone Angular : aucune détection de changements). */
  private startTilt(): void {
    const stage = this.stageRef?.nativeElement;
    const logo = this.logoRef?.nativeElement;
    if (!stage || !logo || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      return;
    }

    this.zone.runOutsideAngular(() => {
      let tx = 0, ty = 0, x = 0, y = 0, hovering = false;
      const start = performance.now();
      const move = (e: PointerEvent) => {
        const r = stage.getBoundingClientRect();
        tx = (e.clientX - r.left) / r.width - 0.5;
        ty = (e.clientY - r.top) / r.height - 0.5;
        hovering = true;
      };
      const leave = () => { tx = 0; ty = 0; hovering = false; };
      stage.addEventListener('pointermove', move);
      stage.addEventListener('pointerleave', leave);
      this.detachTilt = () => {
        stage.removeEventListener('pointermove', move);
        stage.removeEventListener('pointerleave', leave);
      };

      const tick = (now: number) => {
        const idle = hovering ? 0 : Math.sin((now - start) / 2200) * 0.18;
        x += (tx + idle - x) * 0.06;
        y += (ty - y) * 0.06;
        logo.style.setProperty('--rx', `${(-y * 22).toFixed(2)}deg`);
        logo.style.setProperty('--ry', `${(x * 30).toFixed(2)}deg`);
        this.frame = requestAnimationFrame(tick);
      };
      this.frame = requestAnimationFrame(tick);
    });
  }

  /** Fond « papier plié » : grille de triangles aux gris très légers. */
  private static buildFacets(): Facet[] {
    let seed = 3;
    const rnd = () => (seed = (seed * 9301 + 49297) % 233280) / 233280;
    const cols = 9, rows = 7, pts: number[][][] = [], out: Facet[] = [];
    for (let y = 0; y <= rows; y++) {
      pts[y] = [];
      for (let x = 0; x <= cols; x++) {
        pts[y][x] = [
          x * 800 / cols + (x && x < cols ? (rnd() - 0.5) * 60 : 0),
          y * 600 / rows + (y && y < rows ? (rnd() - 0.5) * 60 : 0)
        ];
      }
    }
    const shade = (l: number) => `rgb(${l},${l + 1},${Math.min(255, l + 5)})`;
    for (let y = 0; y < rows; y++) {
      for (let x = 0; x < cols; x++) {
        const a = pts[y][x], b = pts[y][x + 1], c = pts[y + 1][x + 1], d = pts[y + 1][x];
        out.push({ d: `M${a}L${b}L${c}Z`, fill: shade(244 + Math.round(rnd() * 10)) });
        out.push({ d: `M${a}L${c}L${d}Z`, fill: shade(238 + Math.round(rnd() * 14)) });
      }
    }
    return out;
  }
}
