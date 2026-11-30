import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { BehaviorSubject, Observable, tap } from 'rxjs';
import { API_BASE_URL } from './api.config';

/** Notification de l'utilisateur connecté (rappels de cours, validations…). */
export interface AppNotification {
  id: number;
  type: string;
  title: string;
  message?: string | null;
  link?: string | null;
  courseId?: number | null;
  read: boolean;
  createdAt?: string | null;
}

export interface NotificationList {
  unreadCount: number;
  items: AppNotification[];
}

@Injectable({ providedIn: 'root' })
export class NotificationService {
  private readonly url = `${API_BASE_URL}/notifications`;
  private readonly state = new BehaviorSubject<NotificationList>({ unreadCount: 0, items: [] });
  readonly list$ = this.state.asObservable();

  constructor(private http: HttpClient) {}

  refresh(limit = 20): Observable<NotificationList> {
    return this.http.get<NotificationList>(`${this.url}/me`, { params: { limit } })
      .pipe(tap((l) => this.state.next(l)));
  }

  markRead(id: number): Observable<NotificationList> {
    return this.http.post<NotificationList>(`${this.url}/${id}/read`, null).pipe(tap((l) => this.state.next(l)));
  }

  markAllRead(): Observable<NotificationList> {
    return this.http.post<NotificationList>(`${this.url}/read-all`, null).pipe(tap((l) => this.state.next(l)));
  }
}
