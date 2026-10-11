import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

import { User } from '../models/user.model';
import { API_BASE_URL } from './api.config';

/** Profil complet de l'utilisateur connecté (GET /api/users/me/profile). */
export interface MyProfile {
  id: number;
  fullName: string;
  email: string;
  role?: string;
  active: boolean;
  createdAt?: string;
  updatedAt?: string;
  lastLoginAt?: string;
  profils: string[];
  permissions: string[];
  hasAvatar: boolean;
  avatarUpdatedAt?: string | null;
  createdCourses: {
    id: number; title: string; category?: string; createdAt?: string; learners: number; completed: number;
    ratingAverage: number; ratingCount: number; hasAiAnalysis: boolean;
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
export class UserService {
  private readonly baseUrl = `${API_BASE_URL}/users`;

  constructor(private http: HttpClient) {}

  getUsers(): Observable<User[]> {
    return this.http.get<User[]>(this.baseUrl);
  }

  getUser(id: number): Observable<User> {
    return this.http.get<User>(`${this.baseUrl}/${id}`);
  }

  createUser(user: Partial<User>): Observable<User> {
    return this.http.post<User>(`${this.baseUrl}/addUser`, user);
  }

  updateUser(id: number, user: Partial<User>): Observable<User> {
    return this.http.put<User>(`${this.baseUrl}/${id}`, user);
  }

  deleteUser(id: number): Observable<void> {
    return this.http.delete<void>(`${this.baseUrl}/${id}`);
  }

  getMyProfile(): Observable<MyProfile> {
    return this.http.get<MyProfile>(`${this.baseUrl}/me/profile`);
  }

  updateMyProfile(fullName: string): Observable<MyProfile> {
    return this.http.put<MyProfile>(`${this.baseUrl}/me/profile`, { fullName });
  }

  uploadMyAvatar(file: File): Observable<MyProfile> {
    const formData = new FormData();
    formData.append('file', file);
    return this.http.post<MyProfile>(`${this.baseUrl}/me/avatar`, formData);
  }

  deleteMyAvatar(): Observable<MyProfile> {
    return this.http.delete<MyProfile>(`${this.baseUrl}/me/avatar`);
  }

  /** URL de la photo d'un utilisateur ; `version` force le rafraîchissement. */
  avatarUrl(userId: number, version?: string | null): string {
    return `${this.baseUrl}/${userId}/avatar?v=${encodeURIComponent(version || '')}`;
  }

  updateUserProfils(id: number, profilIds: number[]): Observable<void> {
    return this.http.put<void>(`${this.baseUrl}/${id}/profils`, profilIds);
  }
}
