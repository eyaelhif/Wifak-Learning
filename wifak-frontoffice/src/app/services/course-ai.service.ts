import { Injectable } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable, map } from 'rxjs';
import { API_BASE_URL } from './api.config';
import {
  AskResponse, ChatStreamEvent, CourseAiAnalysisRecord, PlatformAskResponse, SearchResponse
} from '../models/course-analysis.model';
import { AuthService } from './auth.service';

/** Cours publié, tel que renvoyé par /courses/published (champs utiles au frontoffice). */
export interface PublishedCourseLite {
  id: number;
  title: string;
  category?: string;
  contentType?: string;
  mandatory?: boolean;
  deadline?: string | null;   // AAAA-MM-JJ
}

@Injectable({
  providedIn: 'root'
})
export class CourseAiService {
  private readonly courseAiUrl = `${API_BASE_URL}/course-ai`;

  constructor(private http: HttpClient, private authService: AuthService) {}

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

  /** Cours publiés (catalogue), avec leur caractère obligatoire et leur date limite. */
  getPublishedCourses(): Observable<PublishedCourseLite[]> {
    return this.http.get<PublishedCourseLite[]>(`${API_BASE_URL}/courses/published`)
      .pipe(map((courses) => courses || []));
  }

  /** Cours publiés marqués « obligatoire » par leur formateur. */
  getMandatoryCourses(): Observable<PublishedCourseLite[]> {
    return this.getPublishedCourses().pipe(map((courses) => courses.filter((c) => c.mandatory)));
  }

  /** Type du cours (EMPTY, DOCUMENT ou VIDEO) : un cours vidéo s'ouvre dans le lecteur vidéo. */
  getCourseType(courseId: number): Observable<{ id: number; contentType?: string; hasVideo?: boolean }> {
    return this.http.get<{ id: number; contentType?: string; hasVideo?: boolean }>(`${API_BASE_URL}/courses/${courseId}`);
  }

  /** Assistant du catalogue : question sur l'ensemble des cours publiés de la plateforme. */
  askAll(question: string): Observable<PlatformAskResponse> {
    return this.http.post<PlatformAskResponse>(`${this.courseAiUrl}/ask-all`, { question });
  }

  /**
   * Assistant du catalogue, réponse EN DIRECT : `onEvent` reçoit chaque événement (ligne en cours
   * d'écriture, ligne vérifiée, réponse finale…) dès qu'il arrive. La promesse échoue si le flux
   * n'a pas pu être lu jusqu'à la réponse finale.
   */
  askAllStream(question: string, onEvent: (event: ChatStreamEvent) => void): Promise<void> {
    return this.readStream(`${this.courseAiUrl}/ask-all/stream`, { question }, onEvent);
  }

  /**
   * Agent conversationnel (LangGraph) : mémoire de la conversation (`threadId`), outils (catalogue,
   * progression, recommandation) et réponses vérifiées, en direct. `courseId` : assistant d'un cours
   * (recherche dans ce cours seulement) ; null : tous les cours publiés.
   */
  agentStream(message: string, threadId: string, courseId: number | null,
              onEvent: (event: ChatStreamEvent) => void): Promise<void> {
    return this.readStream(`${this.courseAiUrl}/agent/stream`, { message, threadId, courseId }, onEvent);
  }

  /** Nouvel identifiant de conversation (mémoire de l'agent). */
  static newThreadId(): string {
    const random = Math.random().toString(36).slice(2, 10);
    return `c${Date.now().toString(36)}${random}`;
  }

  /** Assistant d'un cours, réponse en direct (même principe qu'askAllStream). */
  askStream(courseId: number, question: string, onEvent: (event: ChatStreamEvent) => void, topK = 5): Promise<void> {
    return this.readStream(`${this.courseAiUrl}/course/${courseId}/ask/stream`, { question, top_k: topK }, onEvent);
  }

  /**
   * Lit un flux NDJSON avec fetch (HttpClient d'Angular attend la fin de la réponse) : chaque
   * ligne reçue est un événement JSON transmis immédiatement à `onEvent`.
   */
  private async readStream(url: string, body: object, onEvent: (event: ChatStreamEvent) => void): Promise<void> {
    const headers: Record<string, string> = { 'Content-Type': 'application/json', Accept: 'application/x-ndjson' };
    const token = this.authService.getToken();
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
    const response = await fetch(url, { method: 'POST', headers, body: JSON.stringify(body) });
    if (!response.ok || !response.body) {
      throw new Error(`HTTP ${response.status}`);
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let finished = false;
    const handle = (line: string): void => {
      if (!line.trim()) { return; }
      let event: ChatStreamEvent;
      try {
        event = JSON.parse(line) as ChatStreamEvent;
      } catch {
        return;
      }
      if (event.type === 'final' || event.type === 'error') { finished = true; }
      onEvent(event);
    };
    for (;;) {
      const { done, value } = await reader.read();
      if (done) { break; }
      buffer += decoder.decode(value, { stream: true });
      let newline = buffer.indexOf('\n');
      while (newline >= 0) {
        handle(buffer.slice(0, newline));
        buffer = buffer.slice(newline + 1);
        newline = buffer.indexOf('\n');
      }
    }
    handle(buffer);
    if (!finished) {
      throw new Error('Réponse interrompue');
    }
  }

  ask(courseId: number, question: string, topK = 5): Observable<AskResponse> {
    return this.http.post<AskResponse>(`${this.courseAiUrl}/course/${courseId}/ask`, {
      question,
      top_k: topK
    });
  }
}
