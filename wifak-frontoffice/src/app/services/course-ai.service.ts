import { Injectable } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import { API_BASE_URL } from './api.config';
import { AskResponse, CourseAiAnalysisRecord, SearchResponse } from '../models/course-analysis.model';

@Injectable({
  providedIn: 'root'
})
export class CourseAiService {
  private readonly courseAiUrl = `${API_BASE_URL}/course-ai`;

  constructor(private http: HttpClient) {}

  getCourseAnalysis(courseId: number): Observable<CourseAiAnalysisRecord> {
    return this.http.get<CourseAiAnalysisRecord>(`${this.courseAiUrl}/course/${courseId}`);
  }

  search(courseId: number, query: string, topK = 5): Observable<SearchResponse> {
    const params = new HttpParams()
      .set('query', query)
      .set('topK', String(topK));

    return this.http.get<SearchResponse>(`${this.courseAiUrl}/course/${courseId}/search`, { params });
  }

  /** Statut de publication du cours (seuls les cours PUBLISHED sont ouverts aux apprenants). */
  getPublication(courseId: number): Observable<{ status: string; canReview: boolean; canSubmit: boolean }> {
    return this.http.get<{ status: string; canReview: boolean; canSubmit: boolean }>(
      `${API_BASE_URL}/courses/${courseId}/publication`
    );
  }

  /** Type du cours (EMPTY, DOCUMENT ou VIDEO) : un cours vidéo s'ouvre dans le lecteur vidéo. */
  getCourseType(courseId: number): Observable<{ id: number; contentType?: string; hasVideo?: boolean }> {
    return this.http.get<{ id: number; contentType?: string; hasVideo?: boolean }>(`${API_BASE_URL}/courses/${courseId}`);
  }

  ask(courseId: number, question: string, topK = 5): Observable<AskResponse> {
    return this.http.post<AskResponse>(`${this.courseAiUrl}/course/${courseId}/ask`, {
      question,
      top_k: topK
    });
  }
}
