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
}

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

  /** Progression dans un cours (null si le cours n'a jamais été ouvert). */
  getCourseProgress(courseId: number): Observable<CourseProgress | null> {
    return this.http.get<CourseProgress | null>(`${this.url}/courses/${courseId}`);
  }

  /** Enregistre les réponses au quiz IA (le score est calculé par le serveur). */
  saveQuizAnswers(courseId: number, answers: { [index: string]: string }): Observable<CourseProgress> {
    return this.http.put<CourseProgress>(`${this.url}/courses/${courseId}/quiz`, { answers });
  }

  /** Enregistre la page consultée et le temps passé depuis le dernier envoi. */
  saveCourseProgress(courseId: number, slideIndex: number, totalSlides: number,
                     secondsSpent: number): Observable<CourseProgress> {
    return this.http.put<CourseProgress>(`${this.url}/courses/${courseId}`, {
      slideIndex, totalSlides, secondsSpent: Math.max(0, Math.round(secondsSpent))
    });
  }
}
