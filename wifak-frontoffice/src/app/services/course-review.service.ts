import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { API_BASE_URL } from './api.config';

/** Un avis d'apprenant sur un cours. */
export interface CourseReview {
  id: number;
  userId: number;
  userFullName: string;
  rating: number;
  comment?: string | null;
  createdAt: string;
  updatedAt: string;
}

/** Résumé des avis d'un cours, tel que renvoyé par le backend. */
export interface CourseReviewSummary {
  courseId: number;
  average: number;
  count: number;
  myReview: CourseReview | null;
  reviews: CourseReview[];
}

/** Note moyenne d'un cours (calculée à partir des avis des apprenants). */
export interface CourseRating {
  courseId: number;
  average: number;
  count: number;
}

@Injectable({
  providedIn: 'root'
})
export class CourseReviewService {
  constructor(private http: HttpClient) {}

  private url(courseId: number): string {
    return `${API_BASE_URL}/courses/${courseId}/reviews`;
  }

  getReviews(courseId: number): Observable<CourseReviewSummary> {
    return this.http.get<CourseReviewSummary>(this.url(courseId));
  }

  /** Note moyenne de tous les cours. */
  getAllRatings(): Observable<CourseRating[]> {
    return this.http.get<CourseRating[]>(`${API_BASE_URL}/course-ratings`);
  }

  /** Crée l'avis de l'utilisateur connecté, ou le met à jour s'il existe déjà. */
  submitReview(courseId: number, rating: number, comment: string): Observable<CourseReviewSummary> {
    return this.http.post<CourseReviewSummary>(this.url(courseId), { rating, comment });
  }
}
