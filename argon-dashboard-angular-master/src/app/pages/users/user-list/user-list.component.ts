import { Component, OnInit } from '@angular/core';

import { User } from '../../../models/user.model';
import { UserService } from '../../../services/user.service';
import { PointsService } from '../../../services/points.service';
import { CourseService, CreatorCourseCount } from '../../../services/course.service';

@Component({
  selector: 'app-user-list',
  templateUrl: './user-list.component.html',
  styleUrls: ['./user-list.component.scss']
})
export class UserListComponent implements OnInit {
  /** Page affichée dans la liste paginée. */
  page = 1;
  users: User[] = [];
  loading = false;
  message = '';
  error = '';

  // Total de points de chaque utilisateur (gamification).
  points: { [userId: string]: number } = {};

  // Nombre de cours mis en ligne par chaque utilisateur.
  courseCounts: { [userId: string]: CreatorCourseCount } = {};

  constructor(private userService: UserService, private pointsService: PointsService,
              private courseService: CourseService) {}

  courseCountOf(user: User): CreatorCourseCount {
    return this.courseCounts[String(user.id)] || { total: 0, published: 0, pending: 0 };
  }

  pointsOf(user: User): number {
    return this.points[String(user.id)] || 0;
  }

  levelOf(user: User): string {
    return this.pointsService.levelName(this.pointsOf(user));
  }

  ngOnInit(): void {
    this.loadUsers();
  }

  loadUsers(): void {
    this.loading = true;
    this.error = '';

    this.userService.getUsers().subscribe({
      next: (users) => {
        this.users = users;
        this.pointsService.getTotalsByUser().subscribe({
          next: (points) => (this.points = points),
          error: () => (this.points = {})
        });
        this.courseService.getCourseCountsByCreator().subscribe({
          next: (counts) => (this.courseCounts = counts || {}),
          error: () => (this.courseCounts = {})
        });
        this.loading = false;
      },
      error: () => {
        this.error = 'Impossible de charger les utilisateurs.';
        this.loading = false;
      }
    });
  }

  deleteUser(user: User): void {
    if (!confirm(`Supprimer le compte de ${user.fullName} ?`)) {
      return;
    }

    this.loading = true;
    this.userService.deleteUser(user.id).subscribe({
      next: () => {
        this.message = 'Utilisateur supprimé.';
        this.loadUsers();
      },
      error: (err) => {
        this.error = err?.error?.message || 'Impossible de supprimer l\'utilisateur.';
        this.loading = false;
      }
    });
  }

  formatDate(value?: string): string {
    if (!value) {
      return '-';
    }

    return new Date(value).toLocaleString('fr-FR', {
      day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit'
    });
  }

  /** « aujourd'hui », « hier », « il y a 5 jours »… */
  relativeDate(value?: string): string {
    if (!value) {
      return '';
    }
    const date = new Date(value);
    const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
    const days = Math.round((startOfDay(new Date()) - startOfDay(date)) / 86400000);
    if (days <= 0) { return "aujourd'hui"; }
    if (days === 1) { return 'hier'; }
    return `il y a ${days} jours`;
  }
}
