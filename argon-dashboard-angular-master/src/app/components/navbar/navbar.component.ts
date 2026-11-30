import { Component, OnInit, OnDestroy, ElementRef } from '@angular/core';
import { ROUTES } from '../sidebar/sidebar.component';
import { Location, LocationStrategy, PathLocationStrategy } from '@angular/common';
import { Router } from '@angular/router';
import { AuthService } from '../../services/auth.service';
import { User } from '../../models/user.model';
import { AppNotification, NotificationList, NotificationService } from '../../services/notification.service';
import { PointsService, PointsSummary } from '../../services/points.service';

@Component({
  selector: 'app-navbar',
  templateUrl: './navbar.component.html',
  styleUrls: ['./navbar.component.scss']
})
export class NavbarComponent implements OnInit, OnDestroy {
  public focus;
  public listTitles: any[];
  public location: Location;
  currentUser: User | null = null;
  notifications: NotificationList = { unreadCount: 0, items: [] };
  points: PointsSummary | null = null;
  private pollTimer?: ReturnType<typeof setInterval>;

  constructor(
    location: Location,
    private element: ElementRef,
    private router: Router,
    public authService: AuthService,
    private notificationService: NotificationService,
    private pointsService: PointsService
  ) {
    this.location = location;
  }

  ngOnInit() {
    this.listTitles = ROUTES.filter(listTitle => listTitle);
    this.authService.currentUser$.subscribe((user) => (this.currentUser = user));
    this.notificationService.list$.subscribe((list) => (this.notifications = list));
    this.loadNotifications();
    // Nouvelles notifications (demandes de validation, réponses de l'admin…)
    this.pollTimer = setInterval(() => this.loadNotifications(), 30000);
    this.pointsService.getMine().subscribe({ next: (p) => (this.points = p), error: () => undefined });
  }

  ngOnDestroy(): void {
    if (this.pollTimer) {
      clearInterval(this.pollTimer);
    }
  }

  loadNotifications(): void {
    if (!this.authService.isAuthenticated()) {
      return;
    }
    this.notificationService.refresh().subscribe({ error: () => undefined });
  }

  openNotification(n: AppNotification): void {
    const go = () => {
      // Les rappels de cours mènent au frontoffice : pas de page correspondante ici.
      if (n.link && !n.link.startsWith('/frontoffice')) {
        this.router.navigateByUrl(n.link);
      }
    };
    if (n.read) {
      go();
      return;
    }
    this.notificationService.markRead(n.id).subscribe({ next: go, error: go });
  }

  markAllRead(): void {
    this.notificationService.markAllRead().subscribe({ error: () => undefined });
  }

  notificationIcon(type: string): string {
    switch (type) {
      case 'COURSE_SUBMITTED': return 'ni-send';
      case 'COURSE_APPROVED': return 'ni-check-bold';
      case 'COURSE_CHANGES_REQUESTED': return 'ni-ruler-pencil';
      case 'COURSE_REJECTED': return 'ni-fat-remove';
      default: return 'ni-bell-55';
    }
  }

  timeAgo(value: string): string {
    const minutes = Math.round((Date.now() - new Date(value).getTime()) / 60000);
    if (minutes < 1) { return "à l'instant"; }
    if (minutes < 60) { return `il y a ${minutes} min`; }
    const hours = Math.round(minutes / 60);
    if (hours < 24) { return `il y a ${hours} h`; }
    return `il y a ${Math.round(hours / 24)} j`;
  }
  getTitle(){
    var titlee = this.location.prepareExternalUrl(this.location.path());
    if(titlee.charAt(0) === '#'){
        titlee = titlee.slice( 1 );
    }

    for(var item = 0; item < this.listTitles.length; item++){
        if(this.listTitles[item].path === titlee){
            return this.listTitles[item].title;
        }
    }
    return 'Wifak Learning';
  }

  get initials(): string {
    const name = (this.currentUser?.fullName || 'Wifak Learning').trim();
    return name.split(/\s+/).slice(0, 2).map((part) => part.charAt(0)).join('').toUpperCase();
  }

  logout(): void {
    this.authService.logout();
  }

}
