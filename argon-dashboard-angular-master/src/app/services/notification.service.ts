import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { BehaviorSubject, Observable, tap } from 'rxjs';

import { API_BASE_URL } from './api.config';

export interface AppNotification {
  id: number;
  type: string;
  title: string;
  message?: string;
  link?: string;
  courseId?: number;
  read: boolean;
  createdAt: string;
}

export interface NotificationList {
  unreadCount: number;
  items: AppNotification[];
}

/** Notifications du backoffice (cloche de la barre du haut). */
@Injectable({
  providedIn: 'root'
})
export class NotificationService {
  private readonly url = `${API_BASE_URL}/notifications`;
  private readonly listSubject = new BehaviorSubject<NotificationList>({ unreadCount: 0, items: [] });
  readonly list$ = this.listSubject.asObservable();

  constructor(private http: HttpClient) {}

  refresh(): Observable<NotificationList> {
    return this.http.get<NotificationList>(`${this.url}/me`, { params: { limit: 20 } }).pipe(
      tap((list) => this.listSubject.next(list))
    );
  }

  markRead(id: number): Observable<NotificationList> {
    return this.http.post<NotificationList>(`${this.url}/${id}/read`, {}).pipe(
      tap((list) => this.listSubject.next(list))
    );
  }

  markAllRead(): Observable<NotificationList> {
    return this.http.post<NotificationList>(`${this.url}/read-all`, {}).pipe(
      tap((list) => this.listSubject.next(list))
    );
  }
}
