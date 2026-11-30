import { Component, OnInit } from '@angular/core';
import { finalize } from 'rxjs';
import { ConceptState, CourseProgress, LearningProgressService, MyMastery } from '../../services/learning-progress.service';
import { CourseAiService } from '../../services/course-ai.service';

/** Cours obligatoire pas encore terminé (rappel en haut de la page). */
export interface MandatoryTodo {
  id: number;
  title: string;
  progress: number | null;   // null : pas encore commencé
  deadline?: string | null;  // AAAA-MM-JJ
  daysLeft: number | null;   // jours avant la date limite (négatif : en retard)
}

type ProgressFilter = 'all' | 'in-progress' | 'completed';

/**
 * Page « Progress » de l'apprenant connecté : les cours qu'il a ouverts,
 * sa progression dans chacun, les cours terminés et son temps d'étude.
 * Les données viennent du suivi de lecture enregistré pendant la lecture
 * des cours (GET /api/progress/me).
 */
@Component({
  selector: 'app-progress',
  templateUrl: './progress.component.html',
  styleUrls: ['./progress.component.scss']
})
export class ProgressComponent implements OnInit {
  /** Page affichée dans la liste paginée. */
  page = 1;
  items: CourseProgress[] = [];
  loading = false;
  error = '';
  filter: ProgressFilter = 'all';
  readonly starValues = [1, 2, 3, 4, 5];

  // Largeurs des barres, posées après le premier rendu pour les animer.
  animated = false;

  // Maîtrise par notion (réponses aux quiz)
  mastery: MyMastery | null = null;
  masteryLoading = false;
  masteryError = '';
  readonly conceptPageSize = 5;
  weakPage = 1;
  learningPage = 1;

  // Cours obligatoires publiés (pour le rappel « à faire »)
  mandatoryCourses: { id: number; title: string; deadline?: string | null }[] = [];

  /** Ligne du tableau des cours actuellement dépliée. */
  openId: number | null = null;

  constructor(private learningProgressService: LearningProgressService,
              private courseAiService: CourseAiService) {}

  ngOnInit(): void {
    this.load();
    this.loadMastery();
    this.courseAiService.getMandatoryCourses().subscribe({
      next: (courses) => (this.mandatoryCourses = courses),
      error: () => (this.mandatoryCourses = [])
    });
  }

  /** Cours obligatoires pas encore terminés, ceux déjà commencés d'abord. */
  get mandatoryTodo(): MandatoryTodo[] {
    const byId = new Map(this.items.map((i) => [i.courseId, i]));
    return this.mandatoryCourses
      .filter((c) => !byId.get(c.id)?.completed)
      .map((c) => {
        const p = byId.get(c.id);
        return { id: c.id, title: c.title, progress: p ? p.progress : null,
                 deadline: c.deadline || null, daysLeft: this.daysUntil(c.deadline) };
      })
      // Les plus urgents d'abord (date limite la plus proche), puis ceux déjà commencés.
      .sort((a, b) => (a.daysLeft ?? 99999) - (b.daysLeft ?? 99999) || (b.progress ?? -1) - (a.progress ?? -1));
  }

  /** Jours restants avant une date AAAA-MM-JJ (négatif si dépassée), null sans date. */
  daysUntil(iso?: string | null): number | null {
    if (!iso) { return null; }
    const [y, m, d] = iso.slice(0, 10).split('-').map(Number);
    const now = new Date();
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
    return Math.round((new Date(y, m - 1, d).getTime() - today) / 86400000);
  }

  deadlineLabel(m: MandatoryTodo): string {
    if (m.daysLeft === null || !m.deadline) { return ''; }
    const date = new Date(m.deadline.slice(0, 10) + 'T00:00:00').toLocaleDateString('fr-FR', { day: 'numeric', month: 'long' });
    if (m.daysLeft < 0) { return `En retard : à terminer avant le ${date}`; }
    if (m.daysLeft === 0) { return `À terminer aujourd'hui (${date})`; }
    return `Avant le ${date} · ${m.daysLeft === 1 ? 'demain' : 'dans ' + m.daysLeft + ' jours'}`;
  }

  trackByMandatory(_: number, m: MandatoryTodo): number {
    return m.id;
  }

  loadMastery(): void {
    this.masteryLoading = true;
    this.masteryError = '';
    this.learningProgressService.getMyMastery().pipe(
      finalize(() => (this.masteryLoading = false))
    ).subscribe({
      next: (m) => {
        this.mastery = m;
        this.weakPage = 1;
        this.learningPage = 1;
      },
      error: () => (this.masteryError = 'Impossible de calculer tes notions pour le moment.')
    });
  }

  conceptsOf(level: ConceptState['level']): ConceptState[] {
    return (this.mastery?.concepts || []).filter((c) => c.level === level);
  }


  /** Paramètres du lien vers la notion : ?src=N ouvre la diapositive qui contient la page N. */
  conceptParams(c: ConceptState): { [key: string]: number } {
    return c.page ? { src: c.page } : {};
  }

  percent(score: number): number {
    return Math.round((score || 0) * 100);
  }

  load(): void {
    this.loading = true;
    this.error = '';
    this.learningProgressService.getMyProgress().pipe(
      finalize(() => (this.loading = false))
    ).subscribe({
      next: (items) => {
        this.items = items;
        // Le cours à reprendre est déplié par défaut dans le tableau.
        this.openId = this.inProgress[0]?.courseId ?? null;
        setTimeout(() => (this.animated = true), 50);
      },
      error: () => (this.error = 'Impossible de charger ta progression pour le moment.')
    });
  }

  get inProgress(): CourseProgress[] {
    return this.items.filter((i) => !i.completed);
  }

  get completed(): CourseProgress[] {
    return this.items.filter((i) => i.completed);
  }

  get visibleItems(): CourseProgress[] {
    if (this.filter === 'in-progress') { return this.inProgress; }
    if (this.filter === 'completed') { return this.completed; }
    return this.items;
  }

  /** Moyenne de progression sur tous les cours ouverts. */
  get averageProgress(): number {
    if (!this.items.length) { return 0; }
    const total = this.items.reduce((sum, i) => sum + (i.completed ? 100 : i.progress), 0);
    return Math.round(total / this.items.length);
  }

  get totalStudySeconds(): number {
    return this.items.reduce((sum, i) => sum + (i.timeSpentSeconds || 0), 0);
  }

  /** Cours terminés qui n'ont pas encore reçu d'avis de l'apprenant. */
  get toReview(): number {
    return this.completed.filter((i) => !i.myRating).length;
  }

  /** Dernier cours consulté et non terminé : proposé en « Continuer ». */
  get resumeCourse(): CourseProgress | null {
    return this.inProgress[0] || null;
  }

  progressOf(item: CourseProgress): number {
    return item.completed ? 100 : item.progress;
  }

  pageLabel(item: CourseProgress): string {
    if (!item.totalSlides) { return ''; }
    const reached = (item.maxSlideIndex ?? item.lastSlideIndex ?? 0) + 1;
    return `Page ${Math.min(reached, item.totalSlides)} / ${item.totalSlides}`;
  }

  /** Durée lisible : « 12 min », « 1 h 05 ». */
  formatDuration(seconds: number): string {
    const minutes = Math.round((seconds || 0) / 60);
    if (minutes < 1) { return seconds > 0 ? '< 1 min' : '0 min'; }
    if (minutes < 60) { return `${minutes} min`; }
    const h = Math.floor(minutes / 60);
    const m = minutes % 60;
    return m ? `${h} h ${m.toString().padStart(2, '0')}` : `${h} h`;
  }

  /** Date relative : « aujourd'hui », « hier », « il y a 3 jours ». */
  relativeDate(value?: string | null): string {
    if (!value) { return ''; }
    const date = new Date(value);
    if (isNaN(date.getTime())) { return ''; }
    const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
    const days = Math.round((startOfDay(new Date()) - startOfDay(date)) / 86400000);
    if (days <= 0) { return "aujourd'hui"; }
    if (days === 1) { return 'hier'; }
    if (days < 30) { return `il y a ${days} jours`; }
    return date.toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' });
  }

  // ── Tableau de bord « carnet » ──

  /** Déplie / replie une ligne du tableau des cours. */
  toggleRow(id: number): void {
    this.openId = this.openId === id ? null : id;
  }

  isMandatory(courseId: number): boolean {
    return this.mandatoryCourses.some((c) => c.id === courseId);
  }

  /** Nombre de cours obligatoires terminés. */
  get mandatoryDone(): number {
    const done = new Set(this.completed.map((i) => i.courseId));
    return this.mandatoryCourses.filter((c) => done.has(c.id)).length;
  }

  get completedPct(): number {
    return this.items.length ? Math.round((this.completed.length / this.items.length) * 100) : 0;
  }

  get mandatoryPct(): number {
    return this.mandatoryCourses.length ? Math.round((this.mandatoryDone / this.mandatoryCourses.length) * 100) : 0;
  }

  get masteredPct(): number {
    const all = this.mastery?.concepts || [];
    return all.length ? Math.round((this.conceptsOf('MASTERED').length / all.length) * 100) : 0;
  }

  /** Notions rattachées à un cours (pour le détail d'une ligne). */
  conceptsOfCourse(courseId: number): ConceptState[] {
    return (this.mastery?.concepts || []).filter((c) => c.courseId === courseId && c.level !== 'UNKNOWN');
  }

  /** Pages atteintes « 12/25 », ou tiret si le cours n'a pas de pages. */
  shortPages(item: CourseProgress): string {
    if (!item.totalSlides) { return '—'; }
    const reached = (item.maxSlideIndex ?? item.lastSlideIndex ?? 0) + 1;
    return `${Math.min(reached, item.totalSlides)}/${item.totalSlides}`;
  }

  /** Abréviation de la catégorie affichée sur la mini-couverture. */
  coverTag(item: CourseProgress): string {
    const c = (item.courseCategory || 'Cours').trim();
    return c.split(/[\s/]+/)[0].slice(0, 3).toUpperCase();
  }

  /** Étiquette courte de la date limite d'un obligatoire. */
  deadlineChip(m: MandatoryTodo): string {
    if (m.daysLeft === null || !m.deadline) { return ''; }
    if (m.daysLeft < 0) { return `En retard · ${-m.daysLeft} j`; }
    if (m.daysLeft === 0) { return "Aujourd'hui"; }
    if (m.daysLeft <= 7) { return m.daysLeft === 1 ? 'Demain' : `Dans ${m.daysLeft} jours`; }
    return 'Le ' + new Date(m.deadline.slice(0, 10) + 'T00:00:00').toLocaleDateString('fr-FR', { day: '2-digit', month: '2-digit' });
  }

  /** Décalage du trait d'un anneau (pathLength = 100). */
  ringOffset(value: number): number {
    return 100 - Math.max(0, Math.min(100, value || 0));
  }

  trackByConcept(_: number, c: ConceptState): string {
    return c.concept;
  }

  trackByCourse(_: number, item: CourseProgress): number {
    return item.courseId;
  }
}
