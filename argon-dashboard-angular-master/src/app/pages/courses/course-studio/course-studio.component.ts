import { Component, OnDestroy, OnInit } from '@angular/core';
import { HttpEventType } from '@angular/common/http';
import { ActivatedRoute } from '@angular/router';
import { forkJoin, of, Subscription } from 'rxjs';
import { catchError } from 'rxjs/operators';

import { Chapter, ChapterImage, Course, CourseContentType, Lesson } from '../../../models/course.model';
import { CourseAiAnalysisRecord } from '../../../models/course-analysis.model';
import { AnalysisProgress, CourseReviewSummary, CourseService, PublicationStatus } from '../../../services/course.service';

/** État affiché par l'indicateur de progression de l'analyse IA. */
interface AiProgressView {
  state: 'idle' | 'running' | 'done' | 'failed';
  stageIndex: number;
  percent: number;
  message: string;
  page: number;
  pages: number;
  elapsedSeconds: number;
  remainingSeconds: number | null;
}

@Component({
  selector: 'app-course-studio',
  templateUrl: './course-studio.component.html',
  styleUrls: ['./course-studio.component.scss']
})
export class CourseStudioComponent implements OnInit, OnDestroy {
  courseId!: number;
  course?: Course;
  /** Type demandé à la création (?import=pdf) tant que le cours n'est pas chargé. */
  private requestedType: CourseContentType = 'EMPTY';
  chapters: Chapter[] = [];
  lessonsByChapter: { [chapterId: number]: Lesson[] } = {};
  loading = false;
  saving = false;
  error = '';
  success = '';
  openChapterId?: number;
  selectedAiFile: File | null = null;
  aiAnalysis?: CourseAiAnalysisRecord;
  aiLoading = false;
  aiUploading = false;

  // Indicateur de progression de l'analyse (étapes + barre + temps restant).
  readonly analysisSteps = [
    { key: 'upload', label: 'Envoi' },
    { key: 'ocr', label: 'Lecture OCR' },
    { key: 'analysis', label: 'Analyse IA' },
    { key: 'publish', label: 'Enregistrement' }
  ];
  aiProgress: AiProgressView = this.emptyProgress();
  private progressTimer?: ReturnType<typeof setInterval>;
  private progressRequest?: Subscription;
  private uploadSubscription?: Subscription;
  private analysisStartedAt = 0;

  // Avis des apprenants sur ce cours (note moyenne + derniers commentaires).
  reviewSummary?: CourseReviewSummary;

  // Publication avec validation par un administrateur.
  publication?: PublicationStatus;
  publicationBusy = false;
  reviewComment = '';
  readonly starValues = [1, 2, 3, 4, 5];

  // Images des chapitres (cours vide).
  imagesByChapter: { [chapterId: number]: ChapterImage[] } = {};
  imageCaption: { [chapterId: number]: string } = {};
  imageUploads: { [chapterId: number]: number } = {};
  imageDragOver: number | null = null;
  readonly imageTypes = ['image/jpeg', 'image/png', 'image/webp', 'image/gif'];
  readonly maxImageSize = 10 * 1024 * 1024;

  // Import du document (cours importé).
  docDragOver = false;

  chapterForm: Partial<Chapter> = {
    title: '',
    content: '',
    chapterOrder: 1
  };

  lessonForm: Partial<Lesson> = {
    title: '',
    description: '',
    orderIndex: 1,
    durationMinutes: 15,
    published: false
  };

  constructor(private route: ActivatedRoute, private courseService: CourseService) {}

  ngOnInit(): void {
    this.courseId = Number(this.route.snapshot.paramMap.get('id'));
    if (this.route.snapshot.queryParamMap.get('import') === 'pdf') {
      this.requestedType = 'DOCUMENT';
    }
    this.loadStudio();
    this.loadAiAnalysis();
    this.loadReviews();
    this.loadPublication();
  }

  // ── Publication ────────────────────────────────────────────────────
  loadPublication(): void {
    this.courseService.getPublication(this.courseId).subscribe({
      next: (p) => (this.publication = p),
      error: () => (this.publication = undefined)
    });
  }

  /** Le formateur demande la publication : l'administrateur est notifié. */
  submitPublication(): void {
    this.publicationBusy = true;
    this.error = '';
    this.courseService.submitForPublication(this.courseId).subscribe({
      next: (p) => {
        this.publication = p;
        this.publicationBusy = false;
        this.success = 'Demande de publication envoyée. Un administrateur va valider le cours.';
      },
      error: (err) => {
        this.publicationBusy = false;
        this.error = err?.error?.message || 'Impossible d\'envoyer la demande de publication.';
      }
    });
  }

  reviewPublication(decision: 'APPROVE' | 'CHANGES' | 'REJECT'): void {
    const comment = this.reviewComment.trim();
    if (decision !== 'APPROVE' && !comment) {
      this.error = 'Ajoutez une remarque pour expliquer votre décision au formateur.';
      return;
    }
    this.publicationBusy = true;
    this.error = '';
    this.courseService.reviewPublication(this.courseId, decision, comment).subscribe({
      next: (p) => {
        this.publication = p;
        this.publicationBusy = false;
        this.reviewComment = '';
        this.success = decision === 'APPROVE' ? 'Cours validé et publié.' : 'Votre réponse a été envoyée au formateur.';
      },
      error: (err) => {
        this.publicationBusy = false;
        this.error = err?.error?.message || 'Impossible d\'enregistrer la décision.';
      }
    });
  }

  publicationLabel(status: string): string {
    switch (status) {
      case 'PENDING_REVIEW': return 'En attente de validation';
      case 'PUBLISHED': return 'Publié';
      case 'CHANGES_REQUESTED': return 'Modifications demandées';
      case 'REJECTED': return 'Refusé';
      default: return 'Brouillon (non publié)';
    }
  }

  // ── Type de cours ──────────────────────────────────────────────────
  /**
   * Cours vide : on rédige les chapitres, leçons et images (pas d'import PDF).
   * Cours importé : uniquement l'import du PDF et son analyse IA.
   */
  get mode(): CourseContentType {
    const type = this.course?.contentType;
    return type === 'DOCUMENT' || type === 'VIDEO' || type === 'EMPTY' ? type : this.requestedType;
  }

  get isEmptyCourse(): boolean {
    return this.mode === 'EMPTY';
  }

  get isImportedCourse(): boolean {
    return this.mode === 'DOCUMENT';
  }

  get modeLabel(): string {
    return this.mode === 'DOCUMENT' ? 'Cours importé (PDF)' : this.mode === 'VIDEO' ? 'Cours vidéo' : 'Cours vide';
  }

  /** Ce qu'il manque pour pouvoir demander la publication. */
  get publicationHint(): string {
    if (this.publication?.canSubmit || this.publication?.status === 'PENDING_REVIEW' || this.publication?.status === 'PUBLISHED') {
      return '';
    }
    if (this.isEmptyCourse && !this.chapters.length) {
      return 'Ajoutez au moins un chapitre pour pouvoir publier ce cours.';
    }
    if (this.isImportedCourse && !this.aiAnalysis) {
      return 'Importez et analysez le PDF du cours pour pouvoir le publier.';
    }
    return '';
  }

  get totalImages(): number {
    return Object.values(this.imagesByChapter).reduce((sum, list) => sum + list.length, 0);
  }

  ngOnDestroy(): void {
    this.stopProgressPolling();
    this.uploadSubscription?.unsubscribe();
  }

  loadStudio(): void {
    this.loading = true;
    this.error = '';
    forkJoin({
      course: this.courseService.getCourse(this.courseId),
      chapters: this.courseService.getChapters(this.courseId)
    }).subscribe({
      next: ({ course, chapters }) => {
        this.course = course;
        this.chapters = chapters;
        this.chapterForm.chapterOrder = chapters.length + 1;
        this.openChapterId = chapters[0]?.id;
        this.loadLessons(chapters);
        this.loading = false;
      },
      error: () => {
        this.error = 'Impossible de charger le studio du cours.';
        this.loading = false;
      }
    });
  }

  addChapter(): void {
    this.error = '';
    this.success = '';
    this.saving = true;
    this.courseService.createChapter({ ...this.chapterForm, courseId: this.courseId }).subscribe({
      next: () => {
        this.success = 'Chapitre ajouté.';
        this.chapterForm = { title: '', content: '', chapterOrder: this.chapters.length + 2 };
        this.saving = false;
        this.loadStudio();
        this.loadPublication();
      },
      error: (err) => {
        const details = err?.error?.errors ? Object.values(err.error.errors).join(' ') : '';
        this.error = err?.error?.message || details ||
          'Impossible d\'ajouter le chapitre : vérifiez le titre (3 caractères minimum) et le contenu (10 caractères minimum).';
        this.saving = false;
      }
    });
  }

  deleteChapter(chapter: Chapter): void {
    if (!confirm(`Supprimer le chapitre « ${chapter.title} » ?`)) {
      return;
    }

    this.courseService.deleteChapter(chapter.id).subscribe({
      next: () => {
        this.success = 'Chapitre supprimé.';
        this.loadStudio();
        this.loadPublication();
      },
      error: () => (this.error = 'Impossible de supprimer le chapitre.')
    });
  }

  addLesson(chapterId: number): void {
    this.saving = true;
    this.courseService.createLesson(chapterId, this.lessonForm).subscribe({
      next: () => {
        this.success = 'Leçon ajoutée.';
        this.lessonForm = { title: '', description: '', orderIndex: 1, durationMinutes: 15, published: false };
        this.saving = false;
        this.reloadChapterLessons(chapterId);
      },
      error: () => {
        this.error = 'Impossible d\'ajouter la leçon.';
        this.saving = false;
      }
    });
  }

  deleteLesson(chapterId: number, lesson: Lesson): void {
    if (!confirm(`Supprimer la leçon « ${lesson.title} » ?`)) {
      return;
    }

    this.courseService.deleteLesson(lesson.id).subscribe({
      next: () => this.reloadChapterLessons(chapterId),
      error: () => (this.error = 'Impossible de supprimer la leçon.')
    });
  }

  setOpenChapter(chapterId: number): void {
    this.openChapterId = this.openChapterId === chapterId ? undefined : chapterId;
  }

  onAiFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    this.pickDocument(input.files?.[0] || null);
    input.value = '';
  }

  onDocumentDrop(event: DragEvent): void {
    event.preventDefault();
    this.docDragOver = false;
    if (!this.aiUploading) {
      this.pickDocument(event.dataTransfer?.files?.[0] || null);
    }
  }

  private pickDocument(file: File | null): void {
    this.error = '';
    if (!file) {
      return;
    }
    const ok = /\.(pdf|jpe?g|png)$/i.test(file.name) || ['application/pdf', 'image/jpeg', 'image/png'].includes(file.type);
    if (!ok) {
      this.error = 'Format non accepté : importez un fichier PDF (ou une image JPG / PNG).';
      return;
    }
    this.selectedAiFile = file;
  }

  formatSize(bytes?: number | null): string {
    if (!bytes) {
      return '';
    }
    if (bytes < 1024 * 1024) {
      return `${Math.max(1, Math.round(bytes / 1024))} Ko`;
    }
    return `${(bytes / (1024 * 1024)).toFixed(1).replace('.', ',')} Mo`;
  }

  // ── Images des chapitres ───────────────────────────────────────────
  imageUrl(image: ChapterImage): string {
    return this.courseService.chapterImageUrl(image.id);
  }

  onImagesSelected(chapterId: number, event: Event): void {
    const input = event.target as HTMLInputElement;
    this.uploadImages(chapterId, Array.from(input.files || []));
    input.value = '';
  }

  onImagesDrop(chapterId: number, event: DragEvent): void {
    event.preventDefault();
    this.imageDragOver = null;
    this.uploadImages(chapterId, Array.from(event.dataTransfer?.files || []));
  }

  /** Envoie les images une par une (la légende saisie s'applique à toutes). */
  uploadImages(chapterId: number, files: File[]): void {
    this.error = '';
    const valid = files.filter((f) => this.imageTypes.includes(f.type) && f.size <= this.maxImageSize);
    if (valid.length < files.length) {
      this.error = 'Certaines images ont été ignorées : formats acceptés JPG, PNG, WebP ou GIF, 10 Mo maximum.';
    }
    if (!valid.length) {
      return;
    }
    const caption = (this.imageCaption[chapterId] || '').trim();
    this.imageUploads[chapterId] = (this.imageUploads[chapterId] || 0) + valid.length;
    const next = (index: number): void => {
      if (index >= valid.length) {
        this.imageCaption[chapterId] = '';
        this.success = valid.length > 1 ? `${valid.length} images ajoutées.` : 'Image ajoutée.';
        return;
      }
      this.courseService.uploadChapterImage(chapterId, valid[index], caption).subscribe({
        next: (image) => {
          this.imagesByChapter[chapterId] = [...(this.imagesByChapter[chapterId] || []), image];
          this.imageUploads[chapterId] = Math.max(0, (this.imageUploads[chapterId] || 1) - 1);
          next(index + 1);
        },
        error: (err) => {
          this.imageUploads[chapterId] = 0;
          this.error = err?.error?.message || 'Impossible d\'ajouter l\'image.';
        }
      });
    };
    next(0);
  }

  saveImageCaption(image: ChapterImage, caption: string): void {
    const value = (caption || '').trim();
    if (value === (image.caption || '')) {
      return;
    }
    this.courseService.updateChapterImageCaption(image.id, value).subscribe({
      next: (updated) => (image.caption = updated.caption),
      error: () => (this.error = 'Impossible de modifier la légende.')
    });
  }

  deleteImage(chapterId: number, image: ChapterImage): void {
    if (!confirm('Supprimer cette image ?')) {
      return;
    }
    this.courseService.deleteChapterImage(image.id).subscribe({
      next: () => {
        this.imagesByChapter[chapterId] = (this.imagesByChapter[chapterId] || []).filter((i) => i.id !== image.id);
      },
      error: () => (this.error = 'Impossible de supprimer l\'image.')
    });
  }

  uploadAiCourse(): void {
    if (!this.selectedAiFile) {
      this.error = 'Choisissez un PDF ou une image avant de lancer l\'analyse IA.';
      return;
    }
    this.aiUploading = true;
    this.error = '';
    this.success = '';

    const jobId = this.newJobId();
    this.analysisStartedAt = Date.now();
    this.aiProgress = { ...this.emptyProgress(), state: 'running', message: 'Envoi du fichier...' };
    this.startProgressPolling(jobId);

    this.uploadSubscription?.unsubscribe();
    this.uploadSubscription = this.courseService
      .analyzeCoursePdfWithProgress(this.courseId, this.selectedAiFile, jobId)
      .subscribe({
        next: (event) => {
          if (event.type === HttpEventType.UploadProgress) {
            // Étape 1 : envoi du fichier (0 à 10 % de la barre globale).
            const fraction = event.total ? event.loaded / event.total : 0;
            this.applyProgress(0, fraction * 10,
              fraction < 1 ? `Envoi du fichier... ${Math.round(fraction * 100)} %` : 'Fichier envoyé, démarrage de l\'analyse...');
          } else if (event.type === HttpEventType.Response) {
            this.stopProgressPolling();
            this.aiAnalysis = event.body || undefined;
            this.aiProgress = {
              ...this.aiProgress,
              state: 'done',
              stageIndex: this.analysisSteps.length - 1,
              percent: 100,
              message: 'Analyse terminée. Vérifiez-la puis cliquez sur « Publier ».',
              remainingSeconds: 0,
              elapsedSeconds: this.elapsedSeconds()
            };
            this.success = 'Analyse terminée. Cliquez sur « Publier » pour demander la validation du cours.';
            this.aiUploading = false;
            // Une nouvelle analyse remet le cours en brouillon.
            this.loadPublication();
          }
        },
        error: (error) => {
          this.stopProgressPolling();
          const backendMessage =
            error?.error?.message ||
            error?.error?.detail?.message ||
            error?.error?.detail ||
            error?.message;
          this.error = backendMessage
            ? `L'analyse IA a échoué : ${backendMessage}`
            : 'Impossible d\'analyser ce fichier. Vérifiez que Spring Boot et le service Python d\'OCR sont démarrés.';
          this.aiProgress = { ...this.aiProgress, state: 'failed', message: 'L\'analyse a échoué.', remainingSeconds: null };
          this.aiUploading = false;
        }
      });
  }

  /** Durée lisible : « 45 s », « 2 min 05 s ». */
  formatDuration(seconds: number | null): string {
    if (seconds === null || seconds === undefined || seconds < 0) {
      return '';
    }
    const s = Math.round(seconds);
    if (s < 60) {
      return `${s} s`;
    }
    const minutes = Math.floor(s / 60);
    const rest = s % 60;
    return `${minutes} min ${rest.toString().padStart(2, '0')} s`;
  }

  isStepDone(index: number): boolean {
    return this.aiProgress.state === 'done' || index < this.aiProgress.stageIndex;
  }

  isStepCurrent(index: number): boolean {
    return this.aiProgress.state !== 'done' && index === this.aiProgress.stageIndex;
  }

  /** Interroge le serveur chaque seconde pour connaître l'étape en cours. */
  private startProgressPolling(jobId: string): void {
    this.stopProgressPolling();
    this.progressTimer = setInterval(() => {
      this.aiProgress = { ...this.aiProgress, elapsedSeconds: this.elapsedSeconds() };
      if (this.progressRequest && !this.progressRequest.closed) {
        return; // la requête précédente n'a pas encore répondu
      }
      this.progressRequest = this.courseService.getAnalysisProgress(jobId).subscribe({
        next: (p) => this.onServerProgress(p),
        error: () => { /* on réessaie à la seconde suivante */ }
      });
    }, 1000);
  }

  private stopProgressPolling(): void {
    if (this.progressTimer) {
      clearInterval(this.progressTimer);
      this.progressTimer = undefined;
    }
    this.progressRequest?.unsubscribe();
  }

  private onServerProgress(p: AnalysisProgress): void {
    if (this.aiProgress.state !== 'running') {
      return;
    }
    if (p.status !== 'RUNNING' && p.status !== 'COMPLETED') {
      return; // PENDING (fichier pas encore reçu) ou UNKNOWN : on garde l'état actuel
    }
    this.applyProgress(
      p.stage_index ?? this.aiProgress.stageIndex,
      Math.min(p.percent ?? this.aiProgress.percent, 99),
      p.message || this.aiProgress.message,
      p.page ?? this.aiProgress.page,
      p.pages ?? this.aiProgress.pages,
      p.remaining_seconds ?? null
    );
  }

  private applyProgress(stageIndex: number, percent: number, message: string,
                        page = this.aiProgress.page, pages = this.aiProgress.pages,
                        remainingSeconds: number | null = this.aiProgress.remainingSeconds): void {
    if (this.aiProgress.state !== 'running') {
      return;
    }
    // La barre et l'étape n'avancent que vers l'avant.
    this.aiProgress = {
      ...this.aiProgress,
      stageIndex: Math.max(this.aiProgress.stageIndex, stageIndex),
      percent: Math.max(this.aiProgress.percent, Math.round(percent)),
      message,
      page,
      pages,
      remainingSeconds,
      elapsedSeconds: this.elapsedSeconds()
    };
  }

  private elapsedSeconds(): number {
    return this.analysisStartedAt ? Math.round((Date.now() - this.analysisStartedAt) / 1000) : 0;
  }

  private emptyProgress(): AiProgressView {
    return { state: 'idle', stageIndex: 0, percent: 0, message: '', page: 0, pages: 0, elapsedSeconds: 0, remainingSeconds: null };
  }

  private newJobId(): string {
    const random = Math.random().toString(36).slice(2, 10);
    return `job-${this.courseId}-${Date.now().toString(36)}-${random}`;
  }

  private loadReviews(): void {
    this.courseService.getCourseReviews(this.courseId).subscribe({
      next: (summary) => (this.reviewSummary = summary),
      error: () => (this.reviewSummary = undefined)
    });
  }

  loadAiAnalysis(): void {
    this.aiLoading = true;
    this.courseService.getCourseAnalysis(this.courseId).subscribe({
      next: (analysis) => {
        this.aiAnalysis = analysis;
        this.aiLoading = false;
      },
      error: () => {
        this.aiAnalysis = undefined;
        this.aiLoading = false;
      }
    });
  }
  private loadLessons(chapters: Chapter[]): void {
    if (!chapters.length) {
      this.lessonsByChapter = {};
      this.imagesByChapter = {};
      return;
    }

    const requests = chapters.map((chapter) =>
      this.courseService.getLessons(chapter.id).pipe(catchError(() => of([] as Lesson[])))
    );

    forkJoin(requests).subscribe((lessonsGroups) => {
      this.lessonsByChapter = {};
      chapters.forEach((chapter, index) => {
        this.lessonsByChapter[chapter.id] = lessonsGroups[index];
      });
    });

    // Images de chaque chapitre (cours vide).
    const imageRequests = chapters.map((chapter) =>
      this.courseService.getChapterImages(chapter.id).pipe(catchError(() => of([] as ChapterImage[])))
    );
    forkJoin(imageRequests).subscribe((groups) => {
      this.imagesByChapter = {};
      chapters.forEach((chapter, index) => {
        this.imagesByChapter[chapter.id] = groups[index];
      });
    });
  }

  private reloadChapterLessons(chapterId: number): void {
    this.courseService.getLessons(chapterId).subscribe({
      next: (lessons) => (this.lessonsByChapter[chapterId] = lessons),
      error: () => (this.error = 'Impossible de recharger les leçons.')
    });
  }
}

