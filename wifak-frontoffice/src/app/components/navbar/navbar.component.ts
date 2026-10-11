import { Component } from '@angular/core';
import { Router } from '@angular/router';
import { BACKOFFICE_BASE_URL } from '../../services/api.config';
import { AuthService } from '../../services/auth.service';
import { PointsService, PointsSummary } from '../../services/points.service';
import { User } from '../../models/user.model';

@Component({
  selector: 'app-navbar',
  templateUrl: './navbar.component.html',
  styleUrls: ['./navbar.component.scss']
})
export class NavbarComponent {
  currentUser: User | null = null;
  points: PointsSummary | null = null;
  gain: { points: number; label: string } | null = null;

  navItems = [
    { path: '/frontoffice/home', label: 'Accueil', icon: 'Home' },
    { path: '/frontoffice/courses', label: 'Cours', icon: 'Courses' },
    { path: '/frontoffice/progress', label: 'Progression', icon: 'Progress' },
    { path: '/frontoffice/community', label: 'Communauté', icon: 'Community' },
    { path: '/frontoffice/profile', label: 'Profil', icon: 'Profile' },
  ];

  constructor(public router: Router, private authService: AuthService, private pointsService: PointsService) {
    this.authService.currentUser$.subscribe(user => (this.currentUser = user));
    this.pointsService.summary$.subscribe(summary => (this.points = summary));
    this.pointsService.gain$.subscribe(gain => (this.gain = gain));
    // Chaque entrée sur le site rapporte des points (une fois par jour).
    if (this.authService.isLoggedIn()) {
      this.pointsService.recordDailyVisit();
    }
  }

  /** Le bouton Backoffice n'apparaît que pour les comptes qui y ont accès. */
  get canOpenBackoffice(): boolean {
    return this.authService.hasBackofficeAccess();
  }

  isActive(path: string): boolean {
    return this.router.url.startsWith(path);
  }

  openBackoffice(): void {
    window.location.href = this.authService.buildBackofficeSessionUrl(BACKOFFICE_BASE_URL);
  }

  logout(): void {
    this.authService.logout();
  }
}
