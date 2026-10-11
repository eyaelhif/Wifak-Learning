import { Component, OnInit } from '@angular/core';
import { Router } from '@angular/router';
import { AuthService } from '../../services/auth.service';
import { API_BASE_URL } from '../../services/api.config';
import { User } from '../../models/user.model';

declare interface RouteInfo {
    path: string;
    title: string;
    icon: string;
    class: string;
    permissions?: string[];
}
/** Permissions qui donnent accès aux pages des cours. */
export const COURSE_PERMISSIONS = [
    'MANAGE_USERS', 'VIEW_COURSES', 'CREATE_COURSE', 'EDIT_COURSE', 'DELETE_COURSE',
    'VALIDATE_CONTENT', 'GENERATE_AI_CONTENT', 'CREATE_QUIZ', 'EDIT_QUIZ', 'VIEW_STATISTICS'
];

export const ROUTES: RouteInfo[] = [
    { path: '/admin/tables', title: 'Tableau de bord',  icon:'ni-tv-2 text-primary', class: '', permissions: ['VIEW_STATISTICS', 'MANAGE_USERS'] },
    { path: '/admin/users', title: 'Utilisateurs',  icon:'ni-single-02 text-blue', class: '', permissions: ['MANAGE_USERS'] },
    // Pas d'entrée « Permissions » : le catalogue est fixe, on attribue les
    // permissions aux profils depuis la page Profils.
    { path: '/admin/profils', title: 'Profils',  icon:'ni-badge text-info', class: '', permissions: ['MANAGE_USERS', 'MANAGE_PROFILS'] },
    { path: '/admin/courses', title: 'Cours',  icon:'ni-books text-primary', class: '', permissions: COURSE_PERMISSIONS },
    { path: '/admin/publications', title: 'Validations',  icon:'ni-check-bold text-success', class: '', permissions: ['VALIDATE_CONTENT', 'MANAGE_USERS'] },
    { path: '/admin/icons', title: 'Génération IA',  icon:'ni-atom text-info', class: '', permissions: ['GENERATE_AI_CONTENT'] },
    { path: '/admin/user-profile', title: 'Mon profil',  icon:'ni-single-02 text-gray', class: '' },
];

@Component({
  selector: 'app-sidebar',
  templateUrl: './sidebar.component.html',
  styleUrls: ['./sidebar.component.scss']
})
export class SidebarComponent implements OnInit {
  public menuItems: any[];
  public isCollapsed = true;
  currentUser: User | null = null;
  avatarFailed = false;

  constructor(private router: Router, private authService: AuthService) { }

  ngOnInit() {
    // « Mon profil » est affiché dans la section Compte, pas dans Workspace.
    this.menuItems = ROUTES.filter(menuItem => menuItem.path !== '/admin/user-profile'
      && this.authService.hasAnyPermission(menuItem.permissions || []));
    this.authService.currentUser$.subscribe((user) => {
      this.currentUser = user;
      this.avatarFailed = false;
    });
    this.router.events.subscribe((event) => {
      this.isCollapsed = true;
   });
  }

  get initials(): string {
    const name = (this.currentUser?.fullName || 'Wifak Learning').trim();
    return name.split(/\s+/).slice(0, 2).map((part) => part.charAt(0)).join('').toUpperCase();
  }

  /** Photo de profil (rafraîchie après un changement grâce au paramètre v). */
  get avatarUrl(): string | null {
    if (!this.currentUser?.id || this.avatarFailed) {
      return null;
    }
    const version = this.currentUser.avatarVersion || '';
    return `${API_BASE_URL}/users/${this.currentUser.id}/avatar?v=${encodeURIComponent(version)}`;
  }

  logout(): void {
    this.authService.logout();
  }

  openFrontoffice(): void {
    window.location.href = this.authService.buildFrontofficeSessionUrl();
  }
}
