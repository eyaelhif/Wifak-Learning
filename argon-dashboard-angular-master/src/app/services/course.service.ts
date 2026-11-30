import { Injectable } from '@angular/core';
import { HttpClient, HttpEvent, HttpHeaders, HttpRequest } from '@angular/common/http';
import { Observable } from 'rxjs';

import { Chapter, ChapterImage, Course, Lesson } from '../models/course.model';
import { AskResponse, CourseAiAnalysisRecord, SearchResponse } from '../models/course-analysis.model';
import { API_BASE_URL } from './api.config';
import { AuthService } from './auth.service';

/** Progression d'une analyse IA en cours (renvoyée par le service OCR). */
export interface AnalysisProgress {
  job_id: string;
  status: 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'UNKNOWN';
  stage?: string;
  stage_index?: number;
  percent?: number;
  message?: string;
  page?: number;
  pages?: number;
  elapsed_seconds?: number;
  remaining_seconds?: number | null;
  error?: string | null;
}

/** Type d'une question de quiz (énumération QuestionType côté Spring). */
export type QuestionType = 'SINGLE_CHOICE' | 'MULTIPLE_CHOICE' | 'TRUE_FALSE';

/** Quiz saisi à la main par le formateur (POST /api/quizzes). */
export interface ManualQuizPayload {
  title: string;
  description?: string;
  courseId: number;
  passingScore: number;
  timeLimitMinutes?: number | null;
  active: boolean;
  questions: { text: string; type: QuestionType; points: number; orderIndex: number;
               options: { text: string; correct: boolean }[] }[];
}

/** Note moyenne d'un cours, calculée à partir des avis des apprenants. */
export interface CourseRating {
  courseId: number;
  average: number;
  count: number;
}

export interface CourseReview {
  id: number;
  userId: number;
  userFullName: string;
  rating: number;
  comment?: string | null;
  createdAt: string;
  updatedAt: string;
}

/** Détails d'un cours pour le backoffice (GET /api/courses/{id}/insights). */
export interface CourseInsightsLearner {
  userId: number;
  fullName: string;
  email: string;
  enrolledAt?: string | null;
  lastAccessedAt?: string | null;
  completedAt?: string | null;
  progress: number;
  completed: boolean;
  pagesReached?: number | null;
  totalPages?: number | null;
  timeSpentSeconds: number;
  rating?: number | null;
  comment?: string | null;
  reviewedAt?: string | null;
  quizAnswered?: number | null;
  quizCorrect?: number | null;
  quizTotal?: number | null;
  quizScore?: number | null;
}

export interface CourseInsights {
  course: { id: number; title: string; category?: string; createdAt?: string; creatorFullName?: string; hasAiAnalysis: boolean };
  summary: {
    visitors: number; completed: number; inProgress: number; averageProgress: number; completionRate: number;
    totalStudySeconds: number; ratingAverage: number; ratingCount: number; ratingDistribution: number[];
    quizParticipants: number; quizAverageScore?: number | null;
  };
  learners: CourseInsightsLearner[];
  aiQuiz?: {
    questionCount: number;
    difficulties: { [difficulty: string]: number };
    participants: number;
    averageScore?: number | null;
    questions: { index: number; question: string; difficulty: string; correctAnswer: string;
                 answeredCount: number; correctCount: number; successRate?: number | null }[];
  } | null;
  quizzes: {
    id: number; title: string; passingScore: number; questionCount: number; active: boolean; attempts: number;
    participants: number; averageScore?: number | null; passRate?: number | null;
    recentAttempts: { userFullName: string; score?: number | null; passed?: boolean | null; status?: string; submittedAt?: string | null }[];
  }[];
}

/** Statut de publication d'un cours (validation par un administrateur). */
export interface PublicationStatus {
  courseId: number;
  status: 'DRAFT' | 'PENDING_REVIEW' | 'PUBLISHED' | 'CHANGES_REQUESTED' | 'REJECTED';
  comment?: string | null;
  submittedAt?: string | null;
  reviewedAt?: string | null;
  reviewedByName?: string | null;
  publishedAt?: string | null;
  hasAiAnalysis: boolean;
  canSubmit: boolean;
  canReview: boolean;
}

/** Demande de publication, telle qu'affichée dans la page « Validations ». */
export interface PublicationSubmission {
  courseId: number;
  title: string;
  description?: string;
  category?: string;
  creatorFullName?: string;
  creatorEmail?: string;
  status: PublicationStatus['status'];
  comment?: string | null;
  submittedAt?: string | null;
  reviewedAt?: string | null;
  reviewedByName?: string | null;
  aiTitle?: string | null;
  aiSummary?: string | null;
  language?: string | null;
  confidence?: number | null;
  pages?: number | null;
  chapters?: number | null;
  quizQuestions?: number | null;
}

export interface CourseReviewSummary {
  courseId: number;
  average: number;
  count: number;
  myReview: CourseReview | null;
  reviews: CourseReview[];
}

export interface CreatorCourseCount {
  total: number;
  published: number;
  pending: number;
}

@Injectable({ providedIn: 'root' })
export class CourseService {
  private readonly coursesUrl = `${API_BASE_URL}/courses`;
  private readonly chaptersUrl = `${API_BASE_URL}/chapters`;
  private readonly lessonsUrl = `${API_BASE_URL}/lessons`;
  private readonly courseAiUrl = `${API_BASE_URL}/course-ai`;
  private readonly quizzesUrl = `${API_BASE_URL}/quizzes`;

  constructor(private http: HttpClient, private authService: AuthService) {}

  /** Crée un quiz manuel (questions et options comprises). */
  createManualQuiz(payload: ManualQuizPayload): Observable<unknown> {
    return this.http.post(this.quizzesUrl, payload);
  }

  getCourses(): Observable<Course[]> {
    return this.http.get<Course[]>(this.coursesUrl);
  }

  /** Nombre de cours mis par chaque utilisateur : {idUtilisateur: {total, published, pending}}. */
  getCourseCountsByCreator(): Observable<{ [userId: string]: CreatorCourseCount }> {
    return this.http.get<{ [userId: string]: CreatorCourseCount }>(`${this.coursesUrl}/count-by-creator`);
  }

  /** Rapport PDF du cours pour les RH (chapitres, résumé, statistiques, participants). */
  downloadCourseReport(courseId: number): Observable<Blob> {
    return this.http.get(`${this.coursesUrl}/${courseId}/report.pdf`, { responseType: 'blob' });
  }

  getMyCourses(): Observable<Course[]> {
    return this.http.get<Course[]>(`${this.coursesUrl}/myCourses`);
  }

  getCourse(id: number): Observable<Course> {
    return this.http.get<Course>(`${this.coursesUrl}/${id}`);
  }

  createCourse(course: Partial<Course>): Observable<Course> {
    return this.http.post<Course>(this.coursesUrl, this.toCoursePayload(course));
  }

  updateCourse(id: number, course: Partial<Course>): Observable<Course> {
    return this.http.put<Course>(`${this.coursesUrl}/${id}`, this.toCoursePayload(course));
  }

  deleteCourse(id: number): Observable<void> {
    return this.http.delete<void>(`${this.coursesUrl}/${id}`);
  }

  getChapters(courseId: number): Observable<Chapter[]> {
    return this.http.get<Chapter[]>(`${this.chaptersUrl}/course/${courseId}`);
  }

  createChapter(chapter: Partial<Chapter>): Observable<Chapter> {
    return this.http.post<Chapter>(this.chaptersUrl, chapter);
  }

  updateChapter(id: number, chapter: Partial<Chapter>): Observable<Chapter> {
    return this.http.put<Chapter>(`${this.chaptersUrl}/${id}`, chapter);
  }

  deleteChapter(id: number): Observable<void> {
    return this.http.delete<void>(`${this.chaptersUrl}/${id}`);
  }

  getLessons(chapterId: number): Observable<Lesson[]> {
    return this.http.get<Lesson[]>(`${this.lessonsUrl}/chapter/${chapterId}`);
  }

  createLesson(chapterId: number, lesson: Partial<Lesson>): Observable<Lesson> {
    return this.http.post<Lesson>(`${this.lessonsUrl}/chapter/${chapterId}`, lesson);
  }

  updateLesson(id: number, lesson: Partial<Lesson>): Observable<Lesson> {
    return this.http.put<Lesson>(`${this.lessonsUrl}/${id}`, lesson);
  }

  deleteLesson(id: number): Observable<void> {
    return this.http.delete<void>(`${this.lessonsUrl}/${id}`);
  }

  // ── Images des chapitres (cours vide) ───────────────────────────────
  getChapterImages(chapterId: number): Observable<ChapterImage[]> {
    return this.http.get<ChapterImage[]>(`${this.chaptersUrl}/${chapterId}/images`);
  }

  uploadChapterImage(chapterId: number, file: File, caption?: string): Observable<ChapterImage> {
    const formData = new FormData();
    formData.append('file', file);
    if (caption && caption.trim()) {
      formData.append('caption', caption.trim());
    }
    return this.http.post<ChapterImage>(`${this.chaptersUrl}/${chapterId}/images`, formData);
  }

  updateChapterImageCaption(imageId: number, caption: string): Observable<ChapterImage> {
    return this.http.put<ChapterImage>(`${API_BASE_URL}/chapter-images/${imageId}`, { caption });
  }

  deleteChapterImage(imageId: number): Observable<void> {
    return this.http.delete<void>(`${API_BASE_URL}/chapter-images/${imageId}`);
  }

  /** Adresse du fichier image (balise <img>, sans jeton). */
  chapterImageUrl(imageId: number): string {
    return `${API_BASE_URL}/chapter-images/${imageId}/file`;
  }

  analyzeCoursePdf(courseId: number, file: File): Observable<CourseAiAnalysisRecord> {
    const formData = new FormData();
    formData.append('file', file);
    const token = this.authService.getToken();
    const options = token
      ? { headers: new HttpHeaders({ Authorization: `Bearer ${token}` }) }
      : {};

    return this.http.post<CourseAiAnalysisRecord>(`${this.courseAiUrl}/course/${courseId}/analyze`, formData, options);
  }

  /**
   * Lance l'analyse IA en suivant l'envoi du fichier (événements de progression
   * HTTP). `jobId` permet ensuite d'interroger la progression côté serveur.
   */
  analyzeCoursePdfWithProgress(courseId: number, file: File, jobId: string): Observable<HttpEvent<CourseAiAnalysisRecord>> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('jobId', jobId);
    const token = this.authService.getToken();
    const headers = token ? new HttpHeaders({ Authorization: `Bearer ${token}` }) : new HttpHeaders();
    const request = new HttpRequest('POST', `${this.courseAiUrl}/course/${courseId}/analyze`, formData, {
      headers,
      reportProgress: true
    });
    return this.http.request<CourseAiAnalysisRecord>(request);
  }

  getAnalysisProgress(jobId: string): Observable<AnalysisProgress> {
    return this.http.get<AnalysisProgress>(`${this.courseAiUrl}/progress/${jobId}`);
  }

  getCourseRatings(): Observable<CourseRating[]> {
    return this.http.get<CourseRating[]>(`${API_BASE_URL}/course-ratings`);
  }

  // ── Publication avec validation ─────────────────────────────────────
  getPublication(courseId: number): Observable<PublicationStatus> {
    return this.http.get<PublicationStatus>(`${this.coursesUrl}/${courseId}/publication`);
  }

  submitForPublication(courseId: number): Observable<PublicationStatus> {
    return this.http.post<PublicationStatus>(`${this.coursesUrl}/${courseId}/publication/submit`, {});
  }

  reviewPublication(courseId: number, decision: 'APPROVE' | 'CHANGES' | 'REJECT', comment: string): Observable<PublicationStatus> {
    return this.http.post<PublicationStatus>(`${this.coursesUrl}/${courseId}/publication/review`, { decision, comment });
  }

  /** {courseId: statut de publication} pour tous les cours. */
  getPublicationStatuses(): Observable<{ [courseId: string]: string }> {
    return this.http.get<{ [courseId: string]: string }>(`${API_BASE_URL}/course-publications/statuses`);
  }

  getSubmissions(status?: string): Observable<PublicationSubmission[]> {
    const params: { [key: string]: string } = status ? { status } : {};
    return this.http.get<PublicationSubmission[]>(`${API_BASE_URL}/course-publications`, { params });
  }

  // ── Vidéo d'un cours ────────────────────────────────────────────────
  /** Importe la vidéo du cours ; les événements donnent l'avancement de l'envoi. */
  uploadVideo(courseId: number, file: File): Observable<HttpEvent<Course>> {
    const formData = new FormData();
    formData.append('file', file);
    return this.http.post<Course>(`${this.coursesUrl}/${courseId}/video`, formData, {
      reportProgress: true,
      observe: 'events'
    });
  }

  deleteVideo(courseId: number): Observable<Course> {
    return this.http.delete<Course>(`${this.coursesUrl}/${courseId}/video`);
  }

  /** Adresse de lecture de la vidéo (balise <video>). */
  videoUrl(courseId: number, version?: string | number | null): string {
    return `${this.coursesUrl}/${courseId}/video${version ? '?v=' + encodeURIComponent(String(version)) : ''}`;
  }

  getCourseInsights(courseId: number): Observable<CourseInsights> {
    return this.http.get<CourseInsights>(`${this.coursesUrl}/${courseId}/insights`);
  }

  getCourseReviews(courseId: number): Observable<CourseReviewSummary> {
    return this.http.get<CourseReviewSummary>(`${this.coursesUrl}/${courseId}/reviews`);
  }

  /** Diapositives corrigées par le tuteur (contenu structuré de l'analyse). */
  updateStructuredContent(courseId: number, blocks: unknown[]): Observable<CourseAiAnalysisRecord> {
    return this.http.put<CourseAiAnalysisRecord>(`${this.courseAiUrl}/course/${courseId}/structured-content`, blocks);
  }

  getCourseAnalysis(courseId: number): Observable<CourseAiAnalysisRecord> {
    return this.http.get<CourseAiAnalysisRecord>(`${this.courseAiUrl}/course/${courseId}`);
  }

  searchCourseAnalysis(courseId: number, query: string, topK = 5): Observable<SearchResponse> {
    return this.http.get<SearchResponse>(`${this.courseAiUrl}/course/${courseId}/search`, {
      params: { query, topK }
    });
  }

  askCourseAnalysis(courseId: number, question: string, topK = 5): Observable<AskResponse> {
    return this.http.post<AskResponse>(`${this.courseAiUrl}/course/${courseId}/ask`, { question, top_k: topK });
  }

  private toCoursePayload(course: Partial<Course>): Partial<Course> {
    // `stars` n'est plus envoyé : la note est la moyenne des avis apprenants,
    // calculée par le backend.
    const payload: Partial<Course> = { ...course };
    delete payload.stars;
    return {
      ...payload,
      creatorId: this.authService.getCurrentUser()?.id || course.creatorId || 1
    };
  }
}
