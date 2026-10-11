import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { API_BASE_URL } from './api.config';

/** Profil complet de l'utilisateur connecté (même API que le backoffice). */
export interface MyProfile {
  id: number;
  fullName: string;
  email: string;
  role?: string;
  active: boolean;
  createdAt?: string | null;
  updatedAt?: string | null;
  lastLoginAt?: string | null;
  profils: string[];
  permissions: string[];
  hasAvatar: boolean;
  avatarUpdatedAt?: string | null;
  createdCourses: {
    id: number; title: string; category?: string | null; createdAt?: string | null;
    learners: number; completed: number; ratingAverage: number; ratingCount: number; hasAiAnalysis: boolean;
  }[];
  followedCourses: {
    courseId: number; title: string; progress: number; completed: boolean;
    lastAccessedAt?: string | null; completedAt?: string | null;
  }[];
  stats: {
    createdCourses: number; learners: number; averageRating: number; reviews: number;
    followedCourses: number; completedCourses: number;
  };
}

@Injectable({
  providedIn: 'root'
})
export class ProfileService {
  private readonly url = `${API_BASE_URL}/users`;

  constructor(private http: HttpClient) {}

  getMyProfile(): Observable<MyProfile> {
    return this.http.get<MyProfile>(`${this.url}/me/profile`);
  }

  updateMyName(fullName: string): Observable<MyProfile> {
    return this.http.put<MyProfile>(`${this.url}/me/profile`, { fullName });
  }

  uploadAvatar(file: File): Observable<MyProfile> {
    const form = new FormData();
    form.append('file', file);
    return this.http.post<MyProfile>(`${this.url}/me/avatar`, form);
  }

  /** URL publique de la photo ; `version` force le rafraîchissement du cache. */
  avatarUrl(userId: number, version?: string | null): string {
    return `${this.url}/${userId}/avatar?v=${encodeURIComponent(version || '')}`;
  }
}
