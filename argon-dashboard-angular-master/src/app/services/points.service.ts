import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

import { API_BASE_URL } from './api.config';

export interface PointsSummary {
  total: number;
  today: number;
  thisMonth: number;
  streakDays: number;
  level: { index: number; name: string; min: number; nextMin?: number | null; nextName?: string | null; progressToNext: number };
  byType: { [type: string]: number };
  recent: { points: number; type: string; reason: string; courseId?: number | null; createdAt: string }[];
  rules: { type: string; label: string; points: number }[];
  earnedNow: number;
}

/** Points des utilisateurs (gamification). */
@Injectable({
  providedIn: 'root'
})
export class PointsService {
  private readonly url = `${API_BASE_URL}/points`;

  constructor(private http: HttpClient) {}

  getMine(): Observable<PointsSummary> {
    return this.http.get<PointsSummary>(`${this.url}/me`);
  }

  /** {userId: total} pour la liste des utilisateurs. */
  getTotalsByUser(): Observable<{ [userId: string]: number }> {
    return this.http.get<{ [userId: string]: number }>(`${this.url}/users`);
  }

  getUserPoints(userId: number): Observable<PointsSummary> {
    return this.http.get<PointsSummary>(`${this.url}/users/${userId}`);
  }

  /** Niveau correspondant à un total (mêmes seuils que le serveur). */
  levelName(total: number): string {
    const thresholds = [0, 100, 300, 700, 1500];
    const names = ['Débutant', 'Apprenant', 'Confirmé', 'Expert', 'Maître'];
    let index = 0;
    thresholds.forEach((min, i) => { if (total >= min) { index = i; } });
    return names[index];
  }
}
