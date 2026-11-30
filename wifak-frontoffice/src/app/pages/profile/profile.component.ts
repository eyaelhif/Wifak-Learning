import { Component, OnInit } from '@angular/core';
import { forkJoin, of } from 'rxjs';
import { catchError } from 'rxjs/operators';

import { AuthService } from '../../services/auth.service';
import { User } from '../../models/user.model';
import { PointEntry, PointsService, PointsSummary } from '../../services/points.service';
import { PROFILE_PHOTO } from '../../services/course-photo';
import { CourseProgress, LearningProgressService } from '../../services/learning-progress.service';
import { MyProfile, ProfileService } from '../../services/profile.service';

/** Badge calculé à partir de l'activité réelle de l'apprenant. */
interface Badge {
  icon: string;
  name: string;
  description: string;
  unlocked: boolean;
  progressLabel: string;
  progress: number;   // 0 à 100
}

interface StatCard {
  label: string;
  value: string;
  hint: string;
  icon: string;
  accent: string;
}

/**
 * Page « Mon profil » du frontoffice : identité, niveau et points, statistiques
 * d'apprentissage, cours en cours, domaines étudiés, badges et activité
 * récente — uniquement à partir des données réelles de l'utilisateur.
 */
@Component({
  selector: 'app-profile',
  templateUrl: './profile.component.html',
  styleUrls: ['./profile.component.scss']
})
export class ProfileComponent implements OnInit {
  currentUser: User | null = null;
  profile: MyProfile | null = null;
  points: PointsSummary | null = null;
  progress: CourseProgress[] = [];
  loading = true;

  editingName = false;
  nameDraft = '';
  savingName = false;
  uploadingAvatar = false;
  message = '';
  error = '';

  stats: StatCard[] = [];

  /** Filtre de l'historique des activités. */
  historyFilter: 'all' | 'course' | 'quiz' | 'community' = 'all';
  readonly historyFilters: { key: 'all' | 'course' | 'quiz' | 'community'; label: string }[] = [
    { key: 'all', label: 'Tout' }, { key: 'course', label: 'Cours' },
    { key: 'quiz', label: 'Quiz' }, { key: 'community', label: 'Communauté' }
  ];
  badges: Badge[] = [];
  domains: { name: string; count: number; completed: number }[] = [];

  constructor(
    private authService: AuthService,
    private profileService: ProfileService,
    private pointsService: PointsService,
    private learningProgressService: LearningProgressService
  ) {}

  ngOnInit(): void {
    this.authService.currentUser$.subscribe((user) => (this.currentUser = user));
    this.pointsService.summary$.subscribe((summary) => {
      if (summary) {
        this.points = summary;
        this.compute();
      }
    });

    forkJoin({
      profile: this.profileService.getMyProfile().pipe(catchError(() => of(null))),
      points: this.pointsService.refresh().pipe(catchError(() => of(null))),
      progress: this.learningProgressService.getMyProgress().pipe(catchError(() => of([] as CourseProgress[])))
    }).subscribe(({ profile, points, progress }) => {
      this.profile = profile;
      this.points = points || this.points;
      this.progress = progress || [];
      this.loading = false;
      this.compute();
    });
  }

  // ── Identité ─────────────────────────────────────────────────────────
  get fullName(): string {
    return this.profile?.fullName || this.currentUser?.fullName || 'Apprenant Wifak';
  }

  get initials(): string {
    return this.fullName.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]).join('').toUpperCase();
  }

  get avatarUrl(): string | null {
    if (!this.profile?.hasAvatar) {
      return null;
    }
    return this.profileService.avatarUrl(this.profile.id, this.profile.avatarUpdatedAt);
  }

  get roleLabel(): string {
    const profils = this.profile?.profils || this.currentUser?.profils || [];
    if (profils.length) {
      return profils.map((p) => p.charAt(0) + p.slice(1).toLowerCase()).join(' · ');
    }
    return (this.profile?.role || this.currentUser?.role) === 'ADMIN' ? 'Administrateur' : 'Apprenant';
  }

  get memberSince(): string {
    const date = this.profile?.createdAt;
    if (!date) {
      return '';
    }
    return new Date(date).toLocaleDateString('fr-FR', { month: 'long', year: 'numeric' });
  }

  // ── Niveau ───────────────────────────────────────────────────────────
  get levelProgress(): number {
    // progressToNext est déjà un pourcentage (0 à 100) calculé par le serveur.
    return Math.round(Math.max(0, Math.min(100, this.points?.level.progressToNext || 0)));
  }

  get pointsToNext(): number | null {
    const level = this.points?.level;
    if (!level || level.nextMin === null || level.nextMin === undefined) {
      return null;
    }
    return Math.max(0, level.nextMin - (this.points?.total || 0));
  }

  /** Anneau autour de la photo : rempli selon la progression vers le niveau suivant. */
  get ringStyle(): string {
    const pct = this.pointsToNext === null ? 100 : this.levelProgress;
    return `conic-gradient(#CF293E ${pct * 3.6}deg, rgba(255, 255, 255, 0.14) 0deg)`;
  }

  // ── Cours ────────────────────────────────────────────────────────────
  get inProgress(): CourseProgress[] {
    return this.progress.filter((p) => !p.completed).slice(0, 4);
  }

  get completedCourses(): CourseProgress[] {
    return this.progress.filter((p) => p.completed);
  }

  get recentActivity(): PointEntry[] {
    return (this.points?.recent || []).slice(0, 6);
  }

  // ── Calculs ──────────────────────────────────────────────────────────
  private compute(): void {
    const completed = this.completedCourses.length;
    const started = this.progress.length;
    const seconds = this.progress.reduce((sum, p) => sum + (p.timeSpentSeconds || 0), 0);
    const answered = this.progress.reduce((sum, p) => sum + (p.quizAnswered || 0), 0);
    const correct = this.progress.reduce((sum, p) => sum + (p.quizCorrect || 0), 0);
    const quizRate = answered ? Math.round((correct / answered) * 100) : null;
    const streak = this.points?.streakDays || 0;
    const total = this.points?.total || 0;
    const reviews = this.progress.filter((p) => p.myRating !== null && p.myRating !== undefined).length;
    const levelIndex = this.points?.level.index || 0;

    this.stats = [
      { label: 'Points', value: this.formatNumber(total), hint: `+${this.points?.thisMonth || 0} ce mois-ci`, icon: 'fa-star', accent: '#CF293E' },
      { label: 'Cours terminés', value: `${completed}`, hint: `${started} cours commencé${started > 1 ? 's' : ''}`, icon: 'fa-graduation-cap', accent: '#16a34a' },
      { label: 'Temps de formation', value: this.formatDuration(seconds), hint: 'temps passé sur les cours', icon: 'fa-clock', accent: '#2563eb' },
      { label: 'Réussite aux quiz', value: quizRate === null ? '—' : `${quizRate} %`, hint: answered ? `${correct}/${answered} bonnes réponses` : 'aucun quiz répondu', icon: 'fa-bullseye', accent: '#c0392b' },
      { label: 'Série', value: `${streak} j`, hint: streak > 1 ? 'jours de suite, continuez !' : 'revenez demain pour la prolonger', icon: 'fa-fire', accent: '#1C4E8B' }
    ];

    const byCategory = new Map<string, { count: number; completed: number }>();
    for (const p of this.progress) {
      const name = (p.courseCategory || 'Autre').trim();
      const entry = byCategory.get(name) || { count: 0, completed: 0 };
      entry.count += 1;
      entry.completed += p.completed ? 1 : 0;
      byCategory.set(name, entry);
    }
    this.domains = Array.from(byCategory.entries())
      .map(([name, v]) => ({ name, ...v }))
      .sort((a, b) => b.completed - a.completed || b.count - a.count)
      .slice(0, 6);

    const created = this.profile?.stats.createdCourses || 0;
    this.badges = [
      this.badge('fa-seedling', 'Premiers pas', 'Ouvrir un premier cours', started, 1, 'cours'),
      this.badge('fa-flag-checkered', 'Premier cours terminé', 'Terminer un cours en entier', completed, 1, 'cours'),
      this.badge('fa-book-reader', 'Apprenant assidu', 'Terminer 3 cours', completed, 3, 'cours'),
      this.badge('fa-fire-alt', 'Série de 7 jours', 'Se former 7 jours de suite', streak, 7, 'jours'),
      this.badge('fa-brain', 'As du quiz', '80 % de bonnes réponses (10 questions min.)',
        answered >= 10 && quizRate !== null && quizRate >= 80 ? 1 : 0, 1, '',
        answered < 10 ? `${answered}/10 questions` : `${quizRate ?? 0} % / 80 %`),
      this.badge('fa-comment-dots', 'Contributeur', 'Donner son avis sur un cours', reviews, 1, 'avis'),
      this.badge('fa-medal', 'Expert', 'Atteindre le niveau Expert', levelIndex, 3, '',
        `niveau ${levelIndex + 1} sur 5`),
      this.badge('fa-chalkboard-teacher', 'Formateur', 'Créer un cours sur la plateforme', created, 1, 'cours')
    ];
  }

  private badge(icon: string, name: string, description: string, value: number, goal: number,
                unit: string, customLabel?: string): Badge {
    const unlocked = value >= goal;
    return {
      icon, name, description, unlocked,
      progress: Math.round(Math.min(1, goal ? value / goal : 0) * 100),
      progressLabel: unlocked ? 'Obtenu' : (customLabel || `${Math.min(value, goal)}/${goal} ${unit}`.trim())
    };
  }

  readonly heroPhoto = PROFILE_PHOTO;

  /** Nombre de badges de points obtenus (sur 5). */
  get unlockedPointBadges(): number {
    return (this.points?.badges || []).filter((b) => b.unlocked).length;
  }

  /** Avancement vers le prochain badge de points. */
  get nextBadgeProgress(): number {
    const next = this.points?.nextBadge;
    if (!next || !this.points) {
      return 100;
    }
    const current = this.points.badge?.min || 0;
    return Math.max(0, Math.min(100, Math.round(((this.points.total - current) / Math.max(1, next.min - current)) * 100)));
  }

  get unlockedBadges(): number {
    return this.badges.filter((b) => b.unlocked).length;
  }

  // ── Carte « Badge + chiffres » ───────────────────────────────────────

  /** Chiffres clés affichés sous la carte de niveau (sans les points, déjà en grand). */
  get keyStats(): StatCard[] {
    return this.stats.filter((s) => s.label !== 'Points');
  }

  /** Anneau autour de la photo (charte : rouge Wifak sur bleu très clair). */
  get badgeRingStyle(): string {
    const pct = this.pointsToNext === null ? 100 : this.levelProgress;
    return `conic-gradient(#CE2A3D ${pct * 3.6}deg, rgba(28, 78, 139, 0.12) 0deg)`;
  }

  // ── Historique des activités (à partir des derniers points gagnés) ───

  private historyKind(type: string): 'course' | 'quiz' | 'community' | 'other' {
    const t = (type || '').toUpperCase();
    if (t.startsWith('QUIZ')) { return 'quiz'; }
    if (t.startsWith('COMMUNITY')) { return 'community'; }
    if (t.startsWith('COURSE') || t.startsWith('REVIEW')) { return 'course'; }
    return 'other';
  }

  historyIcon(type: string): string {
    const t = (type || '').toUpperCase();
    if (t === 'COURSE_COMPLETED') { return 'fa-flag-checkered'; }
    if (t === 'COURSE_STARTED') { return 'fa-book-open'; }
    if (t.startsWith('COURSE')) { return 'fa-chalkboard-teacher'; }
    if (t === 'QUIZ_PERFECT') { return 'fa-trophy'; }
    if (t.startsWith('QUIZ')) { return 'fa-check'; }
    if (t === 'COMMUNITY_POST') { return 'fa-pen'; }
    if (t === 'COMMUNITY_REPLY') { return 'fa-comment'; }
    if (t.startsWith('REVIEW')) { return 'fa-star'; }
    if (t === 'STREAK') { return 'fa-fire'; }
    return 'fa-sun';
  }

  historyTone(type: string): string {
    const k = this.historyKind(type);
    return k === 'quiz' ? 'ok' : k === 'community' ? 'red' : k === 'course' ? 'navy' : 'mut';
  }

  /** Titre du cours concerné, retrouvé dans la progression de l'apprenant. */
  historyCourse(entry: PointEntry): string {
    if (!entry.courseId) { return ''; }
    return this.progress.find((p) => p.courseId === entry.courseId)?.courseTitle || '';
  }

  /** Derniers gains regroupés par jour (Aujourd'hui, Hier, puis la date). */
  get historyGroups(): { day: string; items: PointEntry[] }[] {
    const entries = (this.points?.recent || [])
      .filter((e) => this.historyFilter === 'all' || this.historyKind(e.type) === this.historyFilter);
    const groups: { day: string; items: PointEntry[] }[] = [];
    for (const e of entries) {
      const day = this.dayLabel(e.createdAt);
      const last = groups[groups.length - 1];
      if (last && last.day === day) { last.items.push(e); } else { groups.push({ day, items: [e] }); }
    }
    return groups;
  }

  private dayLabel(value: string): string {
    const d = new Date(value);
    if (isNaN(d.getTime())) { return ''; }
    const start = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
    const diff = Math.round((start(new Date()) - start(d)) / 86400000);
    if (diff <= 0) { return "Aujourd'hui"; }
    if (diff === 1) { return 'Hier'; }
    const label = d.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' });
    return label.charAt(0).toUpperCase() + label.slice(1);
  }

  timeOf(value: string): string {
    const d = new Date(value);
    return isNaN(d.getTime()) ? '' : d.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
  }

  // ── Actions ──────────────────────────────────────────────────────────
  startEditName(): void {
    this.nameDraft = this.fullName;
    this.editingName = true;
    this.message = '';
    this.error = '';
  }

  saveName(): void {
    const name = this.nameDraft.trim();
    if (name.length < 3) {
      this.error = 'Le nom doit contenir au moins 3 caractères.';
      return;
    }
    this.savingName = true;
    this.profileService.updateMyName(name).subscribe({
      next: (profile) => {
        this.profile = profile;
        this.editingName = false;
        this.savingName = false;
        this.message = 'Votre nom a été mis à jour.';
        this.authService.refreshCurrentUser().subscribe({ error: () => undefined });
      },
      error: (err) => {
        this.savingName = false;
        this.error = err?.error?.message || 'Impossible de modifier le nom.';
      }
    });
  }

  onAvatarSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    if (!file) {
      return;
    }
    if (!['image/png', 'image/jpeg', 'image/webp', 'image/gif'].includes(file.type)) {
      this.error = 'Formats acceptés : PNG, JPEG, WEBP ou GIF.';
      return;
    }
    if (file.size > 2 * 1024 * 1024) {
      this.error = 'La photo ne doit pas dépasser 2 Mo.';
      return;
    }
    this.error = '';
    this.uploadingAvatar = true;
    this.profileService.uploadAvatar(file).subscribe({
      next: (profile) => {
        this.profile = profile;
        this.uploadingAvatar = false;
        this.message = 'Photo de profil mise à jour.';
      },
      error: (err) => {
        this.uploadingAvatar = false;
        this.error = err?.error?.message || 'Impossible d\'envoyer la photo.';
      }
    });
  }

  // ── Affichage ────────────────────────────────────────────────────────
  relativeDate(value?: string | null): string {
    if (!value) {
      return '';
    }
    const diff = Date.now() - new Date(value).getTime();
    const minutes = Math.round(diff / 60000);
    if (minutes < 1) { return 'à l\'instant'; }
    if (minutes < 60) { return `il y a ${minutes} min`; }
    const hours = Math.round(minutes / 60);
    if (hours < 24) { return `il y a ${hours} h`; }
    const days = Math.round(hours / 24);
    if (days === 1) { return 'hier'; }
    if (days < 30) { return `il y a ${days} jours`; }
    return new Date(value).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' });
  }

  private formatDuration(seconds: number): string {
    if (!seconds) {
      return '0 min';
    }
    const minutes = Math.round(seconds / 60);
    if (minutes < 60) {
      return `${minutes} min`;
    }
    const h = Math.floor(minutes / 60);
    const m = minutes % 60;
    return m ? `${h} h ${m.toString().padStart(2, '0')}` : `${h} h`;
  }

  formatNumber(value: number): string {
    return value.toLocaleString('fr-FR');
  }
}
