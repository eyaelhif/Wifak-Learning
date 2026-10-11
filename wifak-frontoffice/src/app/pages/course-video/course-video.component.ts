import { Component, ElementRef, OnDestroy, OnInit, ViewChild } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { ActivatedRoute } from '@angular/router';

import { API_BASE_URL } from '../../services/api.config';
import { CourseProgress, LearningProgressService } from '../../services/learning-progress.service';
import { CourseReviewService, CourseReviewSummary } from '../../services/course-review.service';
import { PointsService } from '../../services/points.service';
import { coursePhoto } from '../../services/course-photo';

interface VideoCourse {
  id: number;
  title: string;
  description?: string;
  categoryLabel?: string | null;
  category?: string | null;
  creatorFullName?: string | null;
  contentType?: string;
  hasVideo?: boolean;
  image?: string | null;
}

/** Envoi de la progression toutes les 15 secondes de lecture. */
const SAVE_EVERY_SECONDS = 15;

/**
 * Cours « Vidéo » du frontoffice : lecteur, reprise là où l'apprenant s'est
 * arrêté, progression enregistrée (points à la fin), et avis sur le cours.
 */
@Component({
  selector: 'app-course-video',
  templateUrl: './course-video.component.html',
  styleUrls: ['./course-video.component.scss']
})
export class CourseVideoComponent implements OnInit, OnDestroy {
  @ViewChild('player') player?: ElementRef<HTMLVideoElement>;

  courseId = 0;
  course: VideoCourse | null = null;
  progress: CourseProgress | null = null;
  reviews: CourseReviewSummary | null = null;
  loading = true;
  error = '';

  videoSrc = '';
  maxPercent = 0;
  resumeAt: number | null = null;
  private watchedSinceSave = 0;
  private lastTime = 0;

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
    this.videoSrc = `${API_BASE_URL}/courses/${this.courseId}/video`;
    this.http.get<VideoCourse>(`${API_BASE_URL}/courses/${this.courseId}`).subscribe({
      next: (course) => {
        this.course = course;
        this.loading = false;
        if (!course.hasVideo) {
          this.error = 'La vidéo de ce cours n\'est pas encore disponible.';
        }
      },
      error: () => {
        this.loading = false;
        this.error = 'Impossible de charger ce cours.';
      }
    });
    this.learningProgressService.getCourseProgress(this.courseId).subscribe({
      next: (progress) => {
        this.progress = progress;
        this.maxPercent = progress ? (progress.completed ? 100 : progress.progress) : 0;
      },
      error: () => undefined
    });
    this.loadReviews();
  }

  ngOnDestroy(): void {
    this.save();
  }

  get cover(): string {
    return coursePhoto(this.course?.categoryLabel || this.course?.category, this.courseId, this.course?.image);
  }

  get completed(): boolean {
    return !!this.progress?.completed || this.maxPercent >= 100;
  }

  // ── Lecteur ──
  onLoaded(): void {
    const video = this.player?.nativeElement;
    const last = this.progress?.lastSlideIndex;
    if (video && video.duration && last && last > 1 && last < 99 && !this.progress?.completed) {
      this.resumeAt = Math.floor((last / 100) * video.duration);
    }
  }

  resume(): void {
    const video = this.player?.nativeElement;
    if (video && this.resumeAt !== null) {
      video.currentTime = this.resumeAt;
      video.play().catch(() => undefined);
    }
    this.resumeAt = null;
  }

  onTimeUpdate(): void {
    const video = this.player?.nativeElement;
    if (!video || !video.duration) {
      return;
    }
    const delta = video.currentTime - this.lastTime;
    // Seul le temps réellement regardé compte (pas les sauts dans la vidéo) :
    // avancer directement à la fin ne termine pas le cours.
    if (delta > 0 && delta < 2) {
      this.watchedSinceSave += delta;
      const percent = Math.floor((video.currentTime / video.duration) * 100);
      if (percent > this.maxPercent && this.maxPercent < 100) {
        this.maxPercent = Math.min(99, percent);
      }
    }
    this.lastTime = video.currentTime;
    if (this.watchedSinceSave >= SAVE_EVERY_SECONDS) {
      this.save();
    }
  }

  onSeeked(): void {
    this.lastTime = this.player?.nativeElement.currentTime || 0;
  }

  onEnded(): void {
    // Fin de la vidéo : le cours est terminé si l'apprenant l'a réellement suivie.
    if (this.maxPercent >= 90) {
      this.maxPercent = 100;
      this.save(true);
    } else {
      this.save();
    }
  }

  /** Enregistre l'avancement : 100 « pages » = 100 % de la vidéo. */
  save(finished = false): void {
    if (!this.courseId || (!finished && this.watchedSinceSave < 1)) {
      return;
    }
    const index = Math.max(0, Math.min(99, finished ? 99 : Math.min(98, this.maxPercent)));
    const seconds = this.watchedSinceSave;
    this.watchedSinceSave = 0;
    this.learningProgressService.saveCourseProgress(this.courseId, index, 100, seconds).subscribe({
      next: (progress) => {
        this.progress = progress;
        if (progress.completed) {
          this.maxPercent = 100;
        }
        const earned = progress.pointsEarned || 0;
        if (earned > 0) {
          this.pointsService.showGain(earned, progress.completed ? 'Cours terminé, bravo !' : 'Nouveau cours commencé');
        }
      },
      error: () => (this.watchedSinceSave += seconds)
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

  formatTime(seconds: number | null): string {
    const s = Math.max(0, Math.round(seconds || 0));
    return `${Math.floor(s / 60)}:${(s % 60).toString().padStart(2, '0')}`;
  }
}
