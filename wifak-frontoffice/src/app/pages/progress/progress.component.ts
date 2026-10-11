import { Component, OnInit } from '@angular/core';
import { finalize } from 'rxjs';
import { CourseProgress, LearningProgressService } from '../../services/learning-progress.service';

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

  constructor(private learningProgressService: LearningProgressService) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = '';
    this.learningProgressService.getMyProgress().pipe(
      finalize(() => (this.loading = false))
    ).subscribe({
      next: (items) => {
        this.items = items;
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

  trackByCourse(_: number, item: CourseProgress): number {
    return item.courseId;
  }
}
