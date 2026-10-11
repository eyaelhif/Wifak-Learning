import { Injectable } from '@angular/core';
import { CanActivate, Router, UrlTree } from '@angular/router';

import { AuthService } from '../services/auth.service';

/**
 * Page d'accueil du backoffice (/admin/dashboard) : l'ancien tableau de bord
 * est supprimé. On redirige vers le « Tableau de bord » (/admin/tables) si
 * l'utilisateur peut voir les statistiques, sinon vers ses cours, sinon vers
 * son profil.
 */
@Injectable({
  providedIn: 'root'
})
export class HomeGuard implements CanActivate {
  constructor(private authService: AuthService, private router: Router) {}

  canActivate(): UrlTree {
    if (this.authService.hasAnyPermission(['VIEW_STATISTICS', 'MANAGE_USERS'])) {
      return this.router.createUrlTree(['/admin/tables']);
    }
    if (this.authService.hasAnyPermission([
      'VIEW_COURSES', 'CREATE_COURSE', 'EDIT_COURSE', 'DELETE_COURSE', 'VALIDATE_CONTENT', 'GENERATE_AI_CONTENT'
    ])) {
      return this.router.createUrlTree(['/admin/courses']);
    }
    return this.router.createUrlTree(['/admin/user-profile']);
  }
}
