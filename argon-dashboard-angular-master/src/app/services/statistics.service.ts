import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

import { API_BASE_URL } from './api.config';

export interface DayValue { date: string; value: number; }

export interface StatsKpis {
  totalUsers: number; activeAccounts: number; learners: number; activeUsers7d: number; activeUsers30d: number;
  loginsToday: number; logins30d: number; totalCourses: number; publishedCourses: number; pendingCourses: number;
  enrollments: number; completions: number; completionRate: number; learningSeconds: number;
  avgLearningSecondsPerLearner: number; quizAnswered: number; quizCorrect: number; quizSuccessRate: number | null;
  reviews: number; averageRating: number | null; totalPoints: number;
}

export interface StatsCourseRow {
  id: number; title: string; category?: string | null; status: string; creatorFullName?: string | null;
  learners: number; completed: number; completionRate: number; timeSpentSeconds: number;
  averageProgress: number | null; averageRating: number | null; ratingCount: number; quizSuccessRate: number | null;
}

export interface StatsCategoryRow { name: string; courses: number; learners: number; completed: number; }

export interface StatsUserRow {
  id: number; fullName: string; email: string; active: boolean; profils: string;
  lastLoginAt?: string | null; loginCount: number; logins30d: number; timeSpentSeconds: number;
  coursesStarted: number; coursesCompleted: number; averageProgress: number | null; quizSuccessRate: number | null;
  points: number; lastActivityAt?: string | null;
}

export interface StatsOverview {
  kpis: StatsKpis;
  daily: { [series: string]: DayValue[] };
  courses: StatsCourseRow[];
  categories: StatsCategoryRow[];
  users: StatsUserRow[];
  publication: { [status: string]: number };
  generatedAt: string;
  /** Événements datés (12 derniers mois) pour le calendrier. */
  events?: CalendarEvent[];
  /** Nombre de connexions par jour (« 2026-10-06 » -> 12). */
  loginsByDay?: { [day: string]: number };
  /** Avancement (apprenant × cours publié) : pas commencé, en cours, terminé. */
  courseProgress?: { notStarted: number; inProgress: number; completed: number; learners: number; publishedCourses: number };
}

export interface CalendarEvent {
  date: string;
  type: 'USER_CREATED' | 'COURSE_CREATED' | 'COURSE_SUBMITTED' | 'COURSE_PUBLISHED' | 'COURSE_COMPLETED' | 'REVIEW' | string;
  title: string;
  detail: string;
  courseId?: number | null;
  userId?: number | null;
}

export interface UserStatsKpis {
  loginCount: number; logins30d: number; activeDays30d: number; timeSpentSeconds: number;
  avgTimePerCourseSeconds: number; coursesStarted: number; coursesCompleted: number; coursesInProgress: number;
  averageProgress: number | null; quizAnswered: number; quizCorrect: number; quizSuccessRate: number | null;
  reviews: number; averageRatingGiven: number | null; points: number; pointsThisMonth: number; streakDays: number;
  coursesCreated: number; learnersOnMyCourses: number; lastActivityAt?: string | null;
}

export interface UserStatsCourseRow {
  courseId: number; title: string; category?: string | null; progress: number; completed: boolean;
  timeSpentSeconds: number; quizAnswered?: number | null; quizCorrect?: number | null; quizTotal?: number | null;
  quizScore?: number | null; myRating?: number | null; enrolledAt?: string | null;
  lastAccessedAt?: string | null; completedAt?: string | null;
}

export interface UserStatistics {
  user: {
    id: number; fullName: string; email: string; role?: string | null; profils: string[]; active: boolean;
    createdAt?: string | null; lastLoginAt?: string | null;
  };
  kpis: UserStatsKpis;
  daily: { [series: string]: DayValue[] };
  courses: UserStatsCourseRow[];
  recentLogins: string[];
  recentActivity: { points: number; type: string; reason: string; courseId?: number | null; createdAt: string }[];
  reviews: { courseId?: number | null; courseTitle: string; rating?: number | null; comment?: string | null; date?: string | null }[];
  createdCourses: StatsCourseRow[];
  level: { index: number; name: string; min: number; nextMin?: number | null; nextName?: string | null; progressToNext: number };
  pointsByType: { [type: string]: number };
}

/** Statistiques du backoffice (GET /api/statistics/...). */
@Injectable({
  providedIn: 'root'
})
export class StatisticsService {
  private readonly url = `${API_BASE_URL}/statistics`;

  constructor(private http: HttpClient) {}

  getOverview(): Observable<StatsOverview> {
    return this.http.get<StatsOverview>(`${this.url}/overview`);
  }

  getUserStatistics(userId: number): Observable<UserStatistics> {
    return this.http.get<UserStatistics>(`${this.url}/users/${userId}`);
  }
}

/** « 3 h 25 », « 12 min », « 0 min ». */
export function formatDuration(seconds: number | null | undefined): string {
  const s = seconds || 0;
  if (s < 60) {
    return s > 0 ? '< 1 min' : '0 min';
  }
  const minutes = Math.round(s / 60);
  if (minutes < 60) {
    return `${minutes} min`;
  }
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m ? `${h} h ${m.toString().padStart(2, '0')}` : `${h} h`;
}

/** Date relative en français : « il y a 3 h », « hier », « il y a 5 jours ». */
export function relativeDate(value?: string | null): string {
  if (!value) {
    return '—';
  }
  const diff = Date.now() - new Date(value).getTime();
  const minutes = Math.round(diff / 60000);
  if (minutes < 1) { return 'à l\'instant'; }
  if (minutes < 60) { return `il y a ${minutes} min`; }
  const hours = Math.round(minutes / 60);
  if (hours < 24) { return `il y a ${hours} h`; }
  const days = Math.round(hours / 24);
  if (days === 1) { return 'hier'; }
  if (days < 30) { return `il y a ${days} jours`; }
  return new Date(value).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' });
}

export const PUBLICATION_LABELS: { [status: string]: string } = {
  DRAFT: 'Brouillon',
  PENDING_REVIEW: 'En attente',
  PUBLISHED: 'Publié',
  CHANGES_REQUESTED: 'À modifier',
  REJECTED: 'Refusé'
};

export const POINT_TYPE_LABELS: { [type: string]: string } = {
  DAILY_VISIT: 'Visites quotidiennes',
  STREAK_7_DAYS: 'Séries de 7 jours',
  COURSE_STARTED: 'Cours commencés',
  QUIZ_CORRECT: 'Bonnes réponses aux quiz',
  QUIZ_PERFECT: 'Quiz parfaits',
  COURSE_COMPLETED: 'Cours terminés',
  REVIEW_POSTED: 'Avis publiés',
  COURSE_PUBLISHED: 'Cours publiés'
};
