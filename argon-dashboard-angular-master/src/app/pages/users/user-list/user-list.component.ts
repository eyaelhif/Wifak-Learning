import { Component, OnInit } from '@angular/core';

import { User } from '../../../models/user.model';
import { UserService } from '../../../services/user.service';
import { PointsService } from '../../../services/points.service';
import { CourseService, CreatorCourseCount } from '../../../services/course.service';

/** Famille d'un profil, déduite de son nom (sert uniquement à l'affichage : couleurs, regroupement). */
type ProfileKind = 'admin' | 'validateur' | 'formateur' | 'apprenant' | 'autre';

interface OrbitItem {
  user?: User;
  more?: number;
  style: string;
}

interface FilterItem {
  key: string;
  label: string;
  count: number;
}

@Component({
  selector: 'app-user-list',
  templateUrl: './user-list.component.html',
  styleUrls: ['./user-list.component.scss']
})
export class UserListComponent implements OnInit {
  /** Page affichée dans la liste paginée. */
  page = 1;
  users: User[] = [];
  loading = false;
  message = '';
  error = '';

  // Total de points de chaque utilisateur (gamification).
  points: { [userId: string]: number } = {};

  // Nombre de cours mis en ligne par chaque utilisateur.
  courseCounts: { [userId: string]: CreatorCourseCount } = {};

  // ─── Affichage « Orbite + lignes dépliables » ───
  readonly kinds: ProfileKind[] = ['admin', 'validateur', 'formateur', 'apprenant'];
  readonly kindLabel: { [k in ProfileKind]: string } = {
    admin: 'Administrateurs', validateur: 'Validateurs', formateur: 'Formateurs', apprenant: 'Apprenants', autre: 'Autres'
  };
  readonly kindColor: { [k in ProfileKind]: string } = {
    admin: '#0A1A2F', validateur: '#3B7AC4', formateur: '#CE2A3D', apprenant: '#1C4E8B', autre: '#808C8C'
  };
  private readonly avatarColors = ['#14355E', '#1C4E8B', '#2A62A6', '#7A1E2B', '#0A1A2F'];

  search = '';
  filter = 'all';
  filtered: User[] = [];
  filters: FilterItem[] = [];
  openId: number | null = null;
  brokenAvatars = new Set<number>();

  orbitInner: OrbitItem[] = [];
  orbitOuter: OrbitItem[] = [];
  orbitDust: { style: string }[] = [];
  months: { label: string; count: number; height: number }[] = [];
  connectedToday: User[] = [];
  counts = { total: 0, active: 0, formateurs: 0, never: 0, inactive: 0, sleeping: 0 };

  constructor(private userService: UserService, private pointsService: PointsService,
              private courseService: CourseService) {}

  courseCountOf(user: User): CreatorCourseCount {
    return this.courseCounts[String(user.id)] || { total: 0, published: 0, pending: 0 };
  }

  pointsOf(user: User): number {
    return this.points[String(user.id)] || 0;
  }

  levelOf(user: User): string {
    return this.pointsService.levelName(this.pointsOf(user));
  }

  ngOnInit(): void {
    this.loadUsers();
  }

  loadUsers(): void {
    this.loading = true;
    this.error = '';

    this.userService.getUsers().subscribe({
      next: (users) => {
        this.users = users;
        this.refreshView();
        this.pointsService.getTotalsByUser().subscribe({
          next: (points) => (this.points = points),
          error: () => (this.points = {})
        });
        this.courseService.getCourseCountsByCreator().subscribe({
          next: (counts) => (this.courseCounts = counts || {}),
          error: () => (this.courseCounts = {})
        });
        this.loading = false;
      },
      error: () => {
        this.error = 'Impossible de charger les utilisateurs.';
        this.loading = false;
      }
    });
  }

  deleteUser(user: User): void {
    if (!confirm(`Supprimer le compte de ${user.fullName} ?`)) {
      return;
    }

    this.loading = true;
    this.userService.deleteUser(user.id).subscribe({
      next: () => {
        this.message = 'Utilisateur supprimé.';
        this.loadUsers();
      },
      error: (err) => {
        this.error = err?.error?.message || 'Impossible de supprimer l\'utilisateur.';
        this.loading = false;
      }
    });
  }

  formatDate(value?: string): string {
    if (!value) {
      return '-';
    }

    return new Date(value).toLocaleString('fr-FR', {
      day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit'
    });
  }

  /** « aujourd'hui », « hier », « il y a 5 jours »… */
  relativeDate(value?: string): string {
    if (!value) {
      return '';
    }
    const date = new Date(value);
    const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
    const days = Math.round((startOfDay(new Date()) - startOfDay(date)) / 86400000);
    if (days <= 0) { return "aujourd'hui"; }
    if (days === 1) { return 'hier'; }
    return `il y a ${days} jours`;
  }

  // ═════════ Aides d'affichage (aucune logique métier) ═════════

  /** Famille d'un nom de profil (ADMIN, FORMATEUR…). */
  kindOf(profil: string): ProfileKind {
    const p = (profil || '').toUpperCase();
    if (p.includes('ADMIN')) { return 'admin'; }
    if (p.includes('VALID')) { return 'validateur'; }
    if (p.includes('FORMAT') || p.includes('TRAIN')) { return 'formateur'; }
    if (p.includes('APPREN') || p.includes('LEARN')) { return 'apprenant'; }
    return 'autre';
  }

  hasKind(user: User, kind: ProfileKind): boolean {
    return (user.profils || []).some(p => this.kindOf(p) === kind);
  }

  /** Famille principale : sert à la couleur de la ligne et de l'avatar. */
  mainKind(user: User): ProfileKind {
    for (const k of this.kinds) {
      if (this.hasKind(user, k)) { return k; }
    }
    return (user.profils || []).length ? 'autre' : 'apprenant';
  }

  colorOf(user: User): string {
    return this.kindColor[this.mainKind(user)];
  }

  profileColor(profil: string): string {
    return this.kindColor[this.kindOf(profil)];
  }

  /** Comptes de l'équipe (anneau intérieur) : tout profil autre qu'apprenant seul. */
  isStaff(user: User): boolean {
    return (user.profils || []).some(p => {
      const k = this.kindOf(p);
      return k !== 'apprenant' && k !== 'autre';
    });
  }

  initials(name: string): string {
    return (name || '?').split(' ').filter(Boolean).map(w => w[0]).slice(0, 2).join('').toUpperCase();
  }

  avatarBg(user: User): string {
    return this.avatarColors[Math.abs(user.id || 0) % this.avatarColors.length];
  }

  avatarSrc(user: User): string | null {
    if (!user.avatarVersion || this.brokenAvatars.has(user.id)) {
      return null;
    }
    return this.userService.avatarUrl(user.id, user.avatarVersion);
  }

  /** Nombre de jours depuis la dernière connexion (null = jamais connecté). */
  daysSince(value?: string): number | null {
    if (!value) {
      return null;
    }
    const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
    return Math.max(0, Math.round((startOfDay(new Date()) - startOfDay(new Date(value))) / 86400000));
  }

  lastLoginLabel(user: User): string {
    return user.lastLoginAt ? this.relativeDate(user.lastLoginAt) : 'Jamais connecté';
  }

  freshColor(user: User): string {
    const d = this.daysSince(user.lastLoginAt);
    if (d === null) { return '#CE2A3D'; }
    if (d > 30) { return '#E0A030'; }
    if (d > 7) { return '#86AEDD'; }
    return '#1F9D55';
  }

  freshPercent(user: User): number {
    const d = this.daysSince(user.lastLoginAt);
    return d === null ? 0 : Math.max(6, 100 - d * 2.5);
  }

  /** Progression vers le niveau suivant (mêmes seuils que PointsService.levelName). */
  levelProgress(user: User): number {
    const thresholds = [0, 100, 300, 700, 1500];
    const total = this.pointsOf(user);
    let i = 0;
    thresholds.forEach((min, idx) => { if (total >= min) { i = idx; } });
    if (i >= thresholds.length - 1) { return 100; }
    return Math.round((total - thresholds[i]) / (thresholds[i + 1] - thresholds[i]) * 100);
  }

  ringStyle(user: User): string {
    return `background: conic-gradient(#A86A12 ${this.levelProgress(user) * 3.6}deg, rgba(28, 78, 139, 0.1) 0)`;
  }

  get totalCourses(): number {
    return Object.values(this.courseCounts).reduce((a, c) => a + (c?.total || 0), 0);
  }

  get pendingCourses(): number {
    return Object.values(this.courseCounts).reduce((a, c) => a + (c?.pending || 0), 0);
  }

  countKind(kind: ProfileKind): number {
    return this.users.filter(u => this.hasKind(u, kind)).length;
  }

  toggle(user: User): void {
    this.openId = this.openId === user.id ? null : user.id;
  }

  setFilter(key: string): void {
    this.filter = this.filter === key && key !== 'all' ? 'all' : key;
    this.applyFilters();
  }

  applyFilters(): void {
    const q = this.search.trim().toLowerCase();
    this.filtered = this.users.filter(u => {
      const d = this.daysSince(u.lastLoginAt);
      const okFilter = this.filter === 'all'
        || (this.filter === 'off' && !u.active)
        || (this.filter === 'never' && d === null)
        || (this.filter === 'sleep' && d !== null && d > 30)
        || this.hasKind(u, this.filter as ProfileKind);
      const okSearch = !q || `${u.fullName} ${u.email}`.toLowerCase().includes(q);
      return okFilter && okSearch;
    });
    this.page = 1;
  }

  /** Recalcule tout ce qui est affiché à partir de la liste des utilisateurs. */
  private refreshView(): void {
    const users = this.users;
    const days = (u: User) => this.daysSince(u.lastLoginAt);

    this.counts = {
      total: users.length,
      active: users.filter(u => u.active).length,
      formateurs: users.filter(u => this.hasKind(u, 'formateur')).length,
      never: users.filter(u => days(u) === null).length,
      inactive: users.filter(u => !u.active).length,
      sleeping: users.filter(u => { const d = days(u); return d !== null && d > 30; }).length
    };
    this.connectedToday = users.filter(u => days(u) === 0);

    this.filters = [
      { key: 'all', label: 'Tous', count: users.length },
      ...this.kinds.map(k => ({ key: k as string, label: this.kindLabel[k], count: this.countKind(k) })).filter(f => f.count > 0),
      { key: 'off', label: 'Inactifs', count: this.counts.inactive },
      { key: 'never', label: 'Jamais connectés', count: this.counts.never }
    ];

    this.buildOrbit();
    this.buildMonths();
    this.applyFilters();
  }

  /** Équipe sur l'anneau intérieur, apprenants récents sur l'anneau extérieur, le reste en points. */
  private buildOrbit(): void {
    const MAX_IN = 8, MAX_OUT = 16;
    const recent = (a: User, b: User) => (this.daysSince(a.lastLoginAt) ?? 9999) - (this.daysSince(b.lastLoginAt) ?? 9999);
    const staff = this.users.filter(u => this.isStaff(u)).sort(recent);
    const learners = this.users.filter(u => !this.isStaff(u)).sort(recent);

    const place = (list: User[], max: number, radius: number, offset: number): OrbitItem[] => {
      const shown = list.slice(0, max);
      const rest = list.length - shown.length;
      const n = shown.length + (rest ? 1 : 0);
      const items: OrbitItem[] = shown.map((user, i) => ({
        user, style: `--a:${(i / n) * 360 + offset}deg;--r:${radius}px;--pc:${this.colorOf(user)}`
      }));
      if (rest) {
        items.push({ more: rest, style: `--a:${(shown.length / n) * 360 + offset}deg;--r:${radius}px` });
      }
      return items;
    };

    this.orbitInner = place(staff, MAX_IN, 66, 30);
    this.orbitOuter = place(learners, MAX_OUT, 118, 0);

    const others = learners.slice(MAX_OUT);
    this.orbitDust = others.map((u, i) => ({
      style: `--a:${(i / others.length) * 360}deg;--r:${146 + (i % 3) * 7}px;background:${this.freshColor(u)}`
    }));
  }

  /** Comptes créés sur les 6 derniers mois (d'après createdAt). */
  private buildMonths(): void {
    const now = new Date();
    const list = [];
    for (let i = 5; i >= 0; i--) {
      const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
      const count = this.users.filter(u => {
        if (!u.createdAt) { return false; }
        const c = new Date(u.createdAt);
        return c.getFullYear() === d.getFullYear() && c.getMonth() === d.getMonth();
      }).length;
      const label = d.toLocaleDateString('fr-FR', { month: 'short' });
      list.push({ label: label.charAt(0).toUpperCase() + label.slice(1), count, height: 0 });
    }
    const max = Math.max(1, ...list.map(m => m.count));
    list.forEach(m => (m.height = Math.max(6, (m.count / max) * 100)));
    this.months = list;
  }

  get newAccounts(): number {
    return this.months.reduce((a, m) => a + m.count, 0);
  }

  trackById(_: number, user: User): number {
    return user.id;
  }
}
