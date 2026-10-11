import { Component, OnInit } from '@angular/core';
import { ActivatedRoute } from '@angular/router';

import { CourseInsights, CourseInsightsLearner, CourseService, PublicationStatus } from '../../../services/course.service';
import { Course } from '../../../models/course.model';

type LearnerFilter = 'all' | 'completed' | 'in-progress' | 'rated';
type DetailsTab = 'learners' | 'reviews' | 'quiz' | 'manual';
type LearnerSort = 'recent' | 'progress' | 'time' | 'name';

/**
 * Détails d'un cours (bouton « Détails » de la liste des cours) :
 * qui a consulté le cours, l'avancement de chaque apprenant, la note
 * donnée par chacun et le détail des quiz.
 */
@Component({
  selector: 'app-course-details',
  templateUrl: './course-details.component.html',
  styleUrls: ['./course-details.component.scss']
})
export class CourseDetailsComponent implements OnInit {
  courseId!: number;
  insights?: CourseInsights;
  loading = false;
  error = '';
  search = '';
  /** Pages affichées dans les listes paginées (apprenants, commentaires). */
  learnerPage = 1;
  reviewPage = 1;
  filter: LearnerFilter = 'all';
  expandedQuizId: number | null = null;
  exporting = false;
  // Cours (type, vidéo) et statut de publication
  course?: Course;
  publication?: PublicationStatus;
  submitting = false;
  publishMessage = '';
  tab: DetailsTab = 'learners';
  sort: LearnerSort = 'recent';
  readonly starValues = [1, 2, 3, 4, 5];
  // Circonférence des anneaux de progression (r = 26).
  readonly ringLength = 2 * Math.PI * 26;

  constructor(private route: ActivatedRoute, private courseService: CourseService) {}

  ngOnInit(): void {
    this.courseId = Number(this.route.snapshot.paramMap.get('id'));
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = '';
    this.courseService.getCourse(this.courseId).subscribe({ next: (course) => (this.course = course), error: () => undefined });
    this.loadPublication();
    this.courseService.getCourseInsights(this.courseId).subscribe({
      next: (insights) => {
        this.insights = insights;
        this.loading = false;
      },
      error: (err) => {
        this.error = err?.error?.message || 'Impossible de charger les détails du cours.';
        this.loading = false;
      }
    });
  }

  loadPublication(): void {
    this.courseService.getPublication(this.courseId).subscribe({
      next: (status) => (this.publication = status),
      error: () => (this.publication = undefined)
    });
  }

  get videoSrc(): string {
    return this.courseService.videoUrl(this.courseId, this.course?.videoSize);
  }

  get publicationLabel(): string {
    switch (this.publication?.status) {
      case 'PENDING_REVIEW': return 'En attente de validation';
      case 'PUBLISHED': return 'Publié';
      case 'CHANGES_REQUESTED': return 'Modifications demandées';
      case 'REJECTED': return 'Refusé';
      default: return 'Brouillon';
    }
  }

  /** Demande de publication (cours vidéo ou cours analysé par l'IA). */
  submitPublication(): void {
    this.submitting = true;
    this.publishMessage = '';
    this.courseService.submitForPublication(this.courseId).subscribe({
      next: (status) => {
        this.publication = status;
        this.submitting = false;
        this.publishMessage = 'Demande envoyée : un administrateur va valider le cours.';
      },
      error: (err) => {
        this.submitting = false;
        this.publishMessage = err?.error?.message || 'Impossible de demander la publication.';
      }
    });
  }

  /** Rapport PDF du cours pour le département RH. */
  downloadReport(): void {
    this.exporting = true;
    this.error = '';
    this.courseService.downloadCourseReport(this.courseId).subscribe({
      next: (blob) => {
        this.exporting = false;
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `rapport-cours-${this.courseId}.pdf`;
        document.body.appendChild(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      },
      error: () => {
        this.exporting = false;
        this.error = 'Impossible de générer le rapport PDF.';
      }
    });
  }

  get learners(): CourseInsightsLearner[] {
    const all = this.insights?.learners || [];
    const query = this.search.trim().toLowerCase();
    return all.filter((l) => {
      const matchesFilter =
        this.filter === 'all' ||
        (this.filter === 'completed' && l.completed) ||
        (this.filter === 'in-progress' && !l.completed && !!l.enrolledAt) ||
        (this.filter === 'rated' && !!l.rating);
      const matchesSearch = !query || `${l.fullName} ${l.email}`.toLowerCase().includes(query);
      return matchesFilter && matchesSearch;
    }).sort(this.sorter());
  }

  private sorter(): (a: CourseInsightsLearner, b: CourseInsightsLearner) => number {
    const time = (v?: string | null) => (v ? new Date(v).getTime() : 0);
    switch (this.sort) {
      case 'progress': return (a, b) => b.progress - a.progress;
      case 'time': return (a, b) => b.timeSpentSeconds - a.timeSpentSeconds;
      case 'name': return (a, b) => a.fullName.localeCompare(b.fullName, 'fr');
      default: return (a, b) => time(b.lastAccessedAt || b.reviewedAt) - time(a.lastAccessedAt || a.reviewedAt);
    }
  }

  /** Avis écrits, du plus récent au plus ancien. */
  get reviews(): CourseInsightsLearner[] {
    return (this.insights?.learners || [])
      .filter((l) => !!l.rating)
      .sort((a, b) => new Date(b.reviewedAt || 0).getTime() - new Date(a.reviewedAt || 0).getTime());
  }

  /** Parcours des apprenants : ouvert → commencé (> 0 %) → à mi-parcours → terminé. */
  get funnel(): { label: string; value: number; percent: number }[] {
    const all = (this.insights?.learners || []).filter((l) => !!l.enrolledAt || !!l.lastAccessedAt);
    const total = Math.max(1, all.length);
    const steps = [
      { label: 'Ont ouvert le cours', value: all.length },
      { label: 'Ont commencé', value: all.filter((l) => l.progress > 0 || l.completed).length },
      { label: 'À mi-parcours', value: all.filter((l) => l.progress >= 50 || l.completed).length },
      { label: 'Ont terminé', value: all.filter((l) => l.completed).length }
    ];
    return steps.map((s) => ({ ...s, percent: Math.round((s.value / total) * 100) }));
  }

  /** Question du quiz la moins réussie (au moins une réponse). */
  get weakestQuestion() {
    const questions = (this.insights?.aiQuiz?.questions || []).filter((q) => q.answeredCount > 0 && q.successRate !== null && q.successRate !== undefined);
    return questions.sort((a, b) => (a.successRate || 0) - (b.successRate || 0))[0] || null;
  }

  /** Longueur du trait d'un anneau de progression pour un pourcentage. */
  ringDash(percent?: number | null): string {
    const value = Math.max(0, Math.min(100, percent || 0));
    return `${(value / 100) * this.ringLength} ${this.ringLength}`;
  }

  relative(value?: string | null): string {
    if (!value) { return '—'; }
    const days = Math.round((Date.now() - new Date(value).getTime()) / 86400000);
    if (days <= 0) { return 'aujourd\'hui'; }
    if (days === 1) { return 'hier'; }
    if (days < 30) { return `il y a ${days} j`; }
    return this.formatDate(value);
  }

  countFor(filter: LearnerFilter): number {
    const all = this.insights?.learners || [];
    switch (filter) {
      case 'completed': return all.filter((l) => l.completed).length;
      case 'in-progress': return all.filter((l) => !l.completed && !!l.enrolledAt).length;
      case 'rated': return all.filter((l) => !!l.rating).length;
      default: return all.length;
    }
  }

  /** Part (en %) des avis ayant la note `stars`, pour l'histogramme. */
  ratingShare(stars: number): number {
    const s = this.insights?.summary;
    if (!s || !s.ratingCount) {
      return 0;
    }
    return Math.round((s.ratingDistribution[stars - 1] / s.ratingCount) * 100);
  }

  difficultyEntries(): { key: string; value: number }[] {
    const d = this.insights?.aiQuiz?.difficulties || {};
    return Object.keys(d).map((key) => ({ key, value: d[key] }));
  }

  /** Couleur de la jauge de réussite d'une question. */
  successClass(rate?: number | null): string {
    if (rate === null || rate === undefined) { return 'is-empty'; }
    if (rate >= 70) { return 'is-good'; }
    if (rate >= 40) { return 'is-medium'; }
    return 'is-low';
  }

  toggleQuiz(id: number): void {
    this.expandedQuizId = this.expandedQuizId === id ? null : id;
  }

  initials(name: string): string {
    return (name || '?').trim().split(/\s+/).slice(0, 2).map((p) => p.charAt(0)).join('').toUpperCase();
  }

  formatDuration(seconds: number): string {
    const minutes = Math.round((seconds || 0) / 60);
    if (minutes < 1) { return seconds > 0 ? '< 1 min' : '0 min'; }
    if (minutes < 60) { return `${minutes} min`; }
    const h = Math.floor(minutes / 60);
    const m = minutes % 60;
    return m ? `${h} h ${m.toString().padStart(2, '0')}` : `${h} h`;
  }

  formatDate(value?: string | null): string {
    if (!value) { return '-'; }
    return new Date(value).toLocaleDateString('fr-FR', { day: '2-digit', month: 'short', year: 'numeric' });
  }
}
