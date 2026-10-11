import { Component, HostListener, OnDestroy, OnInit } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { ActivatedRoute } from '@angular/router';

import { API_BASE_URL } from '../../services/api.config';
import { CourseProgress, LearningProgressService } from '../../services/learning-progress.service';
import { CourseReviewService, CourseReviewSummary } from '../../services/course-review.service';
import { PointsService } from '../../services/points.service';
import { coursePhoto } from '../../services/course-photo';

export interface ReadImage {
  id: number;
  chapterId: number;
  caption?: string | null;
  originalName?: string | null;
}

export interface ReadLesson {
  id: number;
  title: string;
  description?: string | null;
  orderIndex?: number | null;
  durationMinutes?: number | null;
}

export interface ReadChapter {
  id: number;
  title: string;
  content?: string | null;
  order?: number | null;
  lessons: ReadLesson[];
  images: ReadImage[];
}

export interface ReadCourse {
  id: number;
  title: string;
  description?: string | null;
  category?: string | null;
  creatorFullName?: string | null;
  contentType?: string;
  publicationStatus?: string;
  totalMinutes: number;
  chapters: ReadChapter[];
}

/** Enregistrement du temps passé toutes les 60 secondes. */
const HEARTBEAT_MS = 60000;

/**
 * Lecteur d'un « cours vide » (rédigé dans le studio du backoffice) :
 * un chapitre par page avec ses images et ses leçons, progression enregistrée
 * (points à la fin) et avis sur le cours.
 *
 * Progression : chaque chapitre est une « page », plus une dernière page
 * « Terminer » ; le cours est terminé quand l'apprenant clique sur « Terminer le cours ».
 */
@Component({
  selector: 'app-course-read',
  templateUrl: './course-read.component.html',
  styleUrls: ['./course-read.component.scss']
})
export class CourseReadComponent implements OnInit, OnDestroy {
  courseId = 0;
  course: ReadCourse | null = null;
  progress: CourseProgress | null = null;
  reviews: CourseReviewSummary | null = null;
  loading = true;
  error = '';

  current = 0;
  maxReached = 0;
  finished = false;
  lightbox: ReadImage | null = null;

  private lastSaveAt = Date.now();
  private heartbeat?: ReturnType<typeof setInterval>;

  // Avis
  myRating = 0;
  myComment = '';
  savingReview = false;
  reviewMessage = '';
  readonly stars = [1, 2, 3, 4, 5];

  constructor(
    private route: ActivatedRoute,
    private http: HttpClient,
    private learningProgressService: LearningProgressService,
    private courseReviewService: CourseReviewService,
    private pointsService: PointsService
  ) {}

  ngOnInit(): void {
    this.courseId = Number(this.route.snapshot.paramMap.get('id'));
    this.http.get<ReadCourse>(`${API_BASE_URL}/courses/${this.courseId}/content`).subscribe({
      next: (course) => {
        this.course = course;
        this.loading = false;
        if (!course.chapters.length) {
          this.error = 'Ce cours ne contient encore aucun chapitre.';
          return;
        }
        this.loadProgress();
      },
      error: (err) => {
        this.loading = false;
        this.error = err?.error?.message || 'Impossible de charger ce cours.';
      }
    });
    this.loadReviews();
    this.heartbeat = setInterval(() => this.save(), HEARTBEAT_MS);
  }

  ngOnDestroy(): void {
    if (this.heartbeat) {
      clearInterval(this.heartbeat);
    }
    this.save();
  }

  @HostListener('document:keydown.escape')
  closeLightbox(): void {
    this.lightbox = null;
  }

  // ── Affichage ──
  get chapters(): ReadChapter[] {
    return this.course?.chapters || [];
  }

  get chapter(): ReadChapter | null {
    return this.chapters[this.current] || null;
  }

  get isLast(): boolean {
    return this.current === this.chapters.length - 1;
  }

  get completed(): boolean {
    return this.finished || !!this.progress?.completed;
  }

  /** Pourcentage : chapitres lus + étape finale. */
  get percent(): number {
    if (this.completed) {
      return 100;
    }
    const total = this.chapters.length + 1;
    return Math.min(99, Math.round(((this.maxReached + 1) * 100) / total));
  }

  get cover(): string {
    return coursePhoto(this.course?.category, this.courseId, null);
  }

  get heroBackground(): string {
    return `linear-gradient(110deg, rgba(15,28,63,.95) 0%, rgba(31,67,106,.86) 55%, rgba(159,40,52,.55) 100%), url(${this.cover})`;
  }

  imageUrl(image: ReadImage): string {
    return `${API_BASE_URL}/chapter-images/${image.id}/file`;
  }

  lessonMinutes(chapter: ReadChapter): number {
    return chapter.lessons.reduce((sum, l) => sum + (l.durationMinutes || 0), 0);
  }

  // ── Navigation ──
  goTo(index: number): void {
    if (index < 0 || index >= this.chapters.length || index === this.current) {
      return;
    }
    this.current = index;
    this.maxReached = Math.max(this.maxReached, index);
    this.save(true);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  next(): void {
    this.goTo(this.current + 1);
  }

  previous(): void {
    this.goTo(this.current - 1);
  }

  /** Dernière page : le cours est terminé. */
  finish(): void {
    this.finished = true;
    this.maxReached = this.chapters.length - 1;
    this.saveIndex(this.chapters.length);
  }

  // ── Progression ──
  private loadProgress(): void {
    this.learningProgressService.getCourseProgress(this.courseId).subscribe({
      next: (progress) => {
        this.progress = progress;
        const last = progress?.lastSlideIndex ?? 0;
        const max = progress?.maxSlideIndex ?? last;
        this.maxReached = Math.min(this.chapters.length - 1, Math.max(0, max));
        // Reprise au dernier chapitre consulté.
        this.current = Math.min(this.chapters.length - 1, Math.max(0, last));
        this.save(true);
      },
      error: () => this.save(true)
    });
  }

  private save(force = false): void {
    if (!this.course || !this.chapters.length) {
      return;
    }
    const seconds = (Date.now() - this.lastSaveAt) / 1000;
    if (!force && seconds < 5) {
      return;
    }
    this.saveIndex(this.current);
  }

  private saveIndex(index: number): void {
    const seconds = Math.min(3600, (Date.now() - this.lastSaveAt) / 1000);
    this.lastSaveAt = Date.now();
    const total = this.chapters.length + 1;
    this.learningProgressService.saveCourseProgress(this.courseId, Math.min(index, total - 1), total, seconds).subscribe({
      next: (progress) => {
        this.progress = progress;
        const earned = progress.pointsEarned || 0;
        if (earned > 0) {
          this.pointsService.showGain(earned, progress.completed ? 'Cours terminé, bravo !' : 'Nouveau cours commencé');
        }
      },
      error: () => undefined
    });
  }

  // ── Avis ──
  private loadReviews(): void {
    this.courseReviewService.getReviews(this.courseId).subscribe({
      next: (summary) => {
        this.reviews = summary;
        if (summary.myReview) {
          this.myRating = summary.myReview.rating;
          this.myComment = summary.myReview.comment || '';
        }
      },
      error: () => undefined
    });
  }

  sendReview(): void {
    if (!this.myRating) {
      this.reviewMessage = 'Choisissez une note de 1 à 5 étoiles.';
      return;
    }
    this.savingReview = true;
    this.courseReviewService.submitReview(this.courseId, this.myRating, this.myComment.trim()).subscribe({
      next: (summary) => {
        this.reviews = summary;
        this.savingReview = false;
        this.reviewMessage = 'Merci pour votre avis !';
        this.pointsService.refresh().subscribe({ error: () => undefined });
      },
      error: (err) => {
        this.savingReview = false;
        this.reviewMessage = err?.error?.message || 'Impossible d\'enregistrer votre avis.';
      }
    });
  }
}
