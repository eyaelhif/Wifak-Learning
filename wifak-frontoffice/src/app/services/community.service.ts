import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { API_BASE_URL } from './api.config';

import { PointsBadge } from './points.service';

export interface CommunityAuthor {
  id: number;
  fullName: string;
  role: string;
  level: string;
  points: number;
  avatarVersion?: string | null;
  badge?: PointsBadge | null;
}

export interface CommunityPost {
  id: number;
  title?: string | null;
  tag?: string | null;
  content: string;
  createdAt: string;
  author: CommunityAuthor;
  likes: number;
  likedByMe: boolean;
  canDelete: boolean;
  parentId?: number | null;
  replyToName?: string | null;
  replyCount: number;
  replies: CommunityPost[];
}

export interface LearnerRank {
  rank: number; id: number; fullName: string; points: number; level: string; levelIndex: number;
  coursesCompleted: number; coursesStarted: number; avatarVersion?: string | null; me: boolean;
  badge?: PointsBadge | null;
}

export interface TeacherRank {
  rank: number; id: number; fullName: string; publishedCourses: number; learners: number;
  completions: number; averageRating: number | null; reviews: number; avatarVersion?: string | null;
}

export interface Leaderboard {
  learners: LearnerRank[];
  teachers: TeacherRank[];
  myRank: LearnerRank | null;
  activeLearnersThisWeek: number;
  postsThisWeek: number;
  tags: string[];
}

export interface HighlightCourse {
  id: number; title: string; category?: string | null; image?: string | null; summary?: string | null;
  creatorFullName?: string | null; averageRating: number | null; ratingCount: number; learners: number;
  completionRate: number; publishedAt?: string | null; isNew: boolean;
}

export interface NewsItem {
  type: 'RESUME' | 'NEW_COURSE' | 'LEVEL' | 'DISCUSSION' | string;
  icon: string;
  title: string;
  detail: string;
  link?: string | null;
  date?: string | null;
}

export interface Highlights {
  news: NewsItem[];
  topCourses: HighlightCourse[];
  newCoursesThisMonth: number;
  publishedCourses: number;
}

/** Communauté : classement, discussions et « À la une » (GET/POST /api/community/...). */
@Injectable({
  providedIn: 'root'
})
export class CommunityService {
  private readonly url = `${API_BASE_URL}/community`;

  constructor(private http: HttpClient) {}

  getLeaderboard(): Observable<Leaderboard> {
    return this.http.get<Leaderboard>(`${this.url}/leaderboard`);
  }

  getHighlights(): Observable<Highlights> {
    return this.http.get<Highlights>(`${this.url}/highlights`);
  }

  getPosts(tag?: string | null): Observable<CommunityPost[]> {
    const query = tag ? `?tag=${encodeURIComponent(tag)}` : '';
    return this.http.get<CommunityPost[]>(`${this.url}/posts${query}`);
  }

  createPost(title: string, tag: string, content: string): Observable<CommunityPost> {
    return this.http.post<CommunityPost>(`${this.url}/posts`, { title, tag, content });
  }

  reply(postId: number, content: string): Observable<CommunityPost> {
    return this.http.post<CommunityPost>(`${this.url}/posts/${postId}/replies`, { content });
  }

  toggleLike(postId: number): Observable<{ postId: number; likes: number; liked: boolean }> {
    return this.http.post<{ postId: number; likes: number; liked: boolean }>(`${this.url}/posts/${postId}/like`, {});
  }

  deletePost(postId: number): Observable<void> {
    return this.http.delete<void>(`${this.url}/posts/${postId}`);
  }

  /** Photo de profil d'un utilisateur (null s'il n'en a pas). */
  avatarUrl(userId: number, version?: string | null): string | null {
    return version ? `${API_BASE_URL}/users/${userId}/avatar?v=${encodeURIComponent(version)}` : null;
  }
}
