import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { API_BASE_URL } from './api.config';

/** Progression de l'apprenant connecté dans un cours. */
export interface CourseProgress {
  courseId: number;
  courseTitle: string;
  courseCategory?: string | null;
  courseImage?: string | null;
  progress: number;            // 0 à 100
  completed: boolean;
  lastSlideIndex?: number | null;
  maxSlideIndex?: number | null;
  totalSlides?: number | null;
  timeSpentSeconds: number;
  enrolledAt?: string | null;
  lastAccessedAt?: string | null;
  completedAt?: string | null;
  myRating?: number | null;
  // Quiz IA du cours : réponses choisies {"index": "option"} et score
  quizTotal?: number | null;
  quizAnswered?: number | null;
  quizCorrect?: number | null;
  quizAnswers?: { [index: string]: string } | null;
  // Points gagnés par la dernière action (0 si aucun)
  pointsEarned?: number;
  // Passage du quiz : début, fin (définitive) et raison de la fin
  quizStartedAt?: string | null;
  quizFinishedAt?: string | null;
  quizEndReason?: QuizEndReason | null;
}

/** État d'une notion (partie de cours) estimé à partir des réponses aux quiz. */
export interface ConceptState {
  concept: string;
  level: 'WEAK' | 'LEARNING' | 'MASTERED' | 'UNKNOWN';
  score: number;               // 0 à 1 : chance de réussir une question moyenne sur cette notion
  answers: number;
  correct: number;
  effectiveAnswers: number;    // réponses pondérées par leur récence
  lastSeen?: string | null;
  trend?: number | null;
  courses: string[];
  courseId?: number | null;    // cours où revoir la notion
  page?: number | null;        // page du cours (PDF) où elle se trouve
}

/** Maîtrise par notion de l'apprenant connecté (GET /api/progress/me/mastery). */
export interface MyMastery {
  available: boolean;          // false : service IA injoignable
  message?: string | null;
  answers: number;
  concepts: ConceptState[];
  weakConcepts: string[];
}

/** TERMINE : quiz fini ou arrêté par l'apprenant ; QUITTE : page quittée ; ONGLET : autre onglet ouvert. */
export type QuizEndReason = 'TERMINE' | 'QUITTE' | 'ONGLET';

@Injectable({
  providedIn: 'root'
})
export class LearningProgressService {
  private readonly url = `${API_BASE_URL}/progress`;

  constructor(private http: HttpClient) {}

  /** Tous les cours ouverts par l'apprenant connecté, le plus récent d'abord. */
  getMyProgress(): Observable<CourseProgress[]> {
    return this.http.get<CourseProgress[]>(`${this.url}/me`);
  }

  /** Maîtrise de chaque notion vue dans les quiz, les notions à revoir d'abord. */
  getMyMastery(): Observable<MyMastery> {
    return this.http.get<MyMastery>(`${this.url}/me/mastery`);
  }

  /** Progression dans un cours (null si le cours n'a jamais été ouvert). */
  getCourseProgress(courseId: number): Observable<CourseProgress | null> {
    return this.http.get<CourseProgress | null>(`${this.url}/courses/${courseId}`);
  }

  /** Enregistre les réponses au quiz IA (le score est calculé par le serveur). */
  saveQuizAnswers(courseId: number, answers: { [index: string]: string }): Observable<CourseProgress> {
    return this.http.put<CourseProgress>(`${this.url}/courses/${courseId}/quiz`, { answers });
  }

  /** Début du quiz (après confirmation dans la fenêtre « Commencer le quiz »). */
  startQuiz(courseId: number): Observable<CourseProgress> {
    return this.http.post<CourseProgress>(`${this.url}/courses/${courseId}/quiz/start`, {});
  }

  /** Fin définitive du quiz : la note est celle obtenue à ce moment-là. */
  finishQuiz(courseId: number, reason: QuizEndReason, answers: { [index: string]: string }): Observable<CourseProgress> {
    return this.http.post<CourseProgress>(`${this.url}/courses/${courseId}/quiz/finish`, { reason, answers });
  }

  /** Même chose quand la page se ferme : fetch « keepalive » (la requête part même si l'onglet se ferme). */
  finishQuizOnUnload(courseId: number, reason: QuizEndReason, answers: { [index: string]: string }, token: string | null): void {
    if (!token || typeof fetch === 'undefined') { return; }
    fetch(`${this.url}/courses/${courseId}/quiz/finish`, {
      method: 'POST',
      keepalive: true,
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify({ reason, answers })
    }).catch(() => undefined);
  }

  /** Enregistre la page consultée et le temps passé depuis le dernier envoi. */
  saveCourseProgress(courseId: number, slideIndex: number, totalSlides: number,
                     secondsSpent: number): Observable<CourseProgress> {
    return this.http.put<CourseProgress>(`${this.url}/courses/${courseId}`, {
      slideIndex, totalSlides, secondsSpent: Math.max(0, Math.round(secondsSpent))
    });
  }
}
