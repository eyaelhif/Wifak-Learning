import { Component, HostListener, OnDestroy } from '@angular/core';
import { Router } from '@angular/router';
import { Subscription, timer } from 'rxjs';
import { AppNotification, NotificationList, NotificationService } from '../../services/notification.service';
import { BACKOFFICE_BASE_URL } from '../../services/api.config';
import { AuthService } from '../../services/auth.service';
import { PointsService, PointsSummary } from '../../services/points.service';
import { User } from '../../models/user.model';

@Component({
  selector: 'app-navbar',
  templateUrl: './navbar.component.html',
  styleUrls: ['./navbar.component.scss']
})
export class NavbarComponent implements OnDestroy {
  currentUser: User | null = null;
  // Cloche : rappels des cours à terminer (dates limites, cours obligatoires) et autres notifications.
  notifications: NotificationList = { unreadCount: 0, items: [] };
  notifOpen = false;
  // Menu du profil (avatar) : espace de gestion et déconnexion.
  userMenuOpen = false;
  private notifPoll?: Subscription;
  points: PointsSummary | null = null;
  gain: { points: number; label: string } | null = null;

  navItems = [
    { path: '/frontoffice/home', label: 'Accueil', icon: 'Home' },
    { path: '/frontoffice/courses', label: 'Cours', icon: 'Courses' },
    { path: '/frontoffice/videos', label: 'Vidéos', icon: 'Videos' },
    { path: '/frontoffice/progress', label: 'Progression', icon: 'Progress' },
    { path: '/frontoffice/community', label: 'Communauté', icon: 'Community' },
    { path: '/frontoffice/profile', label: 'Profil', icon: 'Profile' },
  ];

  constructor(public router: Router, private authService: AuthService, private pointsService: PointsService,
              private notificationService: NotificationService) {
    this.notificationService.list$.subscribe((l) => (this.notifications = l));
    this.authService.currentUser$.subscribe(user => (this.currentUser = user));
    this.pointsService.summary$.subscribe(summary => (this.points = summary));
    this.pointsService.gain$.subscribe(gain => (this.gain = gain));
    // Chaque entrée sur le site rapporte des points (une fois par jour).
    if (this.authService.isLoggedIn()) {
      this.pointsService.recordDailyVisit();
      // Toutes les 2 minutes : nouveaux rappels éventuels.
      this.notifPoll = timer(0, 120000).subscribe(() =>
        this.notificationService.refresh().subscribe({ error: () => undefined }));
    }
  }

  ngOnDestroy(): void {
    this.notifPoll?.unsubscribe();
  }

  toggleNotifications(event: Event): void {
    event.stopPropagation();
    this.notifOpen = !this.notifOpen;
    this.userMenuOpen = false;
  }

  toggleUserMenu(event: Event): void {
    event.stopPropagation();
    this.userMenuOpen = !this.userMenuOpen;
    this.notifOpen = false;
  }

  @HostListener('document:click')
  closeNotifications(): void {
    this.notifOpen = false;
    this.userMenuOpen = false;
  }

  @HostListener('document:keydown.escape')
  closeMenus(): void {
    this.notifOpen = false;
    this.userMenuOpen = false;
  }

  /** Initiales de l'utilisateur connecté (« Eya Ben Ali » → « EB »). */
  get initials(): string {
    const parts = (this.currentUser?.fullName || '').trim().split(/\s+/).filter(Boolean);
    if (!parts.length) { return 'WL'; }
    return (parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : parts[0].slice(0, 2)).toUpperCase();
  }

  /** Profil affiché sous le nom dans le menu (premier profil, sinon le rôle). */
  get roleLabel(): string {
    const label = (this.currentUser?.profils || [])[0] || this.currentUser?.role || 'Collaborateur';
    return label.charAt(0).toUpperCase() + label.slice(1).toLowerCase();
  }

  openNotification(n: AppNotification, event: Event): void {
    event.stopPropagation();
    this.notifOpen = false;
    const go = () => {
      // Seuls les liens du frontoffice ont une page ici (les autres concernent le backoffice).
      if (n.link && n.link.startsWith('/frontoffice')) {
        this.router.navigateByUrl(n.link);
      }
    };
    if (n.read) {
      go();
      return;
    }
    this.notificationService.markRead(n.id).subscribe({ next: go, error: go });
  }

  markAllRead(event: Event): void {
    event.stopPropagation();
    this.notificationService.markAllRead().subscribe({ error: () => undefined });
  }

  /** « il y a 5 min », « hier »… */
  ago(value?: string | null): string {
    if (!value) { return ''; }
    const minutes = Math.round((Date.now() - new Date(value).getTime()) / 60000);
    if (minutes < 1) { return "à l'instant"; }
    if (minutes < 60) { return `il y a ${minutes} min`; }
    const hours = Math.round(minutes / 60);
    if (hours < 24) { return `il y a ${hours} h`; }
    const days = Math.round(hours / 24);
    return days === 1 ? 'hier' : `il y a ${days} jours`;
  }

  /** Couleur de l'icône selon le type de rappel. */
  notifKind(n: AppNotification): string {
    if (n.type === 'DEADLINE_LATE') { return 'late'; }
    if (n.type === 'DEADLINE_SOON' || n.type === 'DEADLINE_LAST_DAY') { return 'soon'; }
    if (n.type === 'MANDATORY_ASSIGNED') { return 'mandatory'; }
    return 'info';
  }

  /** Le bouton Backoffice n'apparaît que pour les comptes qui y ont accès. */
  get canOpenBackoffice(): boolean {
    return this.authService.hasBackofficeAccess();
  }

  isActive(path: string): boolean {
    // Le lecteur d'un cours vidéo (/frontoffice/courses/12/video) appartient à l'onglet « Vidéos ».
    const watchingVideo = /^\/frontoffice\/courses\/\d+\/video/.test(this.router.url);
    if (path === '/frontoffice/videos') {
      return this.router.url.startsWith(path) || watchingVideo;
    }
    return this.router.url.startsWith(path) && !(path === '/frontoffice/courses' && watchingVideo);
  }

  openBackoffice(): void {
    this.userMenuOpen = false;
    window.location.href = this.authService.buildBackofficeSessionUrl(BACKOFFICE_BASE_URL);
  }

  logout(): void {
    this.userMenuOpen = false;
    this.authService.logout();
  }
}
