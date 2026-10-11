import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { BehaviorSubject, Observable, tap } from 'rxjs';
import { API_BASE_URL } from './api.config';

export interface PointEntry {
  points: number;
  type: string;
  reason: string;
  courseId?: number | null;
  createdAt: string;
}

export interface PointsLevel {
  index: number;
  name: string;
  min: number;
  nextMin?: number | null;
  nextName?: string | null;
  progressToNext: number;
}

export interface PointsRule {
  type: string;
  label: string;
  points: number;
}

/** Badge débloqué à partir d'un certain nombre de points (5 badges). */
export interface PointsBadge {
  index: number;
  code: string;
  name: string;
  description: string;
  icon: string;    // classe Font Awesome (ex. « fa-gem »)
  color: string;   // couleur de la charte Wifak Bank
  min: number;     // points nécessaires
  unlocked: boolean;
}

export interface PointsSummary {
  total: number;
  today: number;
  thisMonth: number;
  streakDays: number;
  level: PointsLevel;
  byType: { [type: string]: number };
  recent: PointEntry[];
  rules: PointsRule[];
  earnedNow: number;
  /** Badge actuel (null avant le premier), prochain badge et liste des 5 badges. */
  badge?: PointsBadge | null;
  nextBadge?: PointsBadge | null;
  badges?: PointsBadge[];
}

/**
 * Points de l'apprenant connecté. Le résumé est partagé (barre de
 * navigation, page d'accueil) et rafraîchi après chaque gain.
 */
@Injectable({
  providedIn: 'root'
})
export class PointsService {
  private readonly url = `${API_BASE_URL}/points`;
  private readonly summarySubject = new BehaviorSubject<PointsSummary | null>(null);
  readonly summary$ = this.summarySubject.asObservable();

  // Dernier gain à afficher en notification (« +10 points »).
  private readonly gainSubject = new BehaviorSubject<{ points: number; label: string } | null>(null);
  readonly gain$ = this.gainSubject.asObservable();

  private dailyVisitDone = false;

  constructor(private http: HttpClient) {}

  /** Points de la visite du jour : appelé une fois à l'ouverture du site. */
  recordDailyVisit(): void {
    if (this.dailyVisitDone) {
      return;
    }
    this.dailyVisitDone = true;
    this.http.post<PointsSummary>(`${this.url}/daily-visit`, {}).subscribe({
      next: (summary) => {
        this.summarySubject.next(summary);
        if (summary.earnedNow > 0) {
          this.showGain(summary.earnedNow, 'Visite du jour');
        }
      },
      error: () => (this.dailyVisitDone = false)
    });
  }

  refresh(): Observable<PointsSummary> {
    return this.http.get<PointsSummary>(`${this.url}/me`).pipe(
      tap((summary) => this.summarySubject.next(summary))
    );
  }

  /** Affiche un gain puis rafraîchit le total. */
  showGain(points: number, label: string): void {
    if (points <= 0) {
      return;
    }
    this.gainSubject.next({ points, label });
    setTimeout(() => this.gainSubject.next(null), 3500);
    this.refresh().subscribe({ error: () => undefined });
  }
}
