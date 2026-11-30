import { Component, OnInit } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';

import { AuthService } from '../../services/auth.service';
import {
  CalendarEvent, formatDuration, relativeDate, StatisticsService, StatsCourseRow, StatsKpis, StatsOverview, StatsUserRow
} from '../../services/statistics.service';

/**
 * Tableau de bord du backoffice : uniquement des données RÉELLES de la plateforme
 * (GET /api/statistics/overview) — cours à valider, chiffres clés, cours les plus suivis,
 * meilleurs apprenants (points) et activité récente.
 * Sans la permission de voir les statistiques, la page affiche seulement les raccourcis.
 */
@Component({
  selector: 'app-dashboard',
  templateUrl: './dashboard.component.html',
  styleUrls: ['./dashboard.component.scss']
})
export class DashboardComponent implements OnInit {
  /** Date du jour en français, ex. « Lundi 5 octobre 2026 ». */
  readonly today: string;
  readonly firstName: string;

  overview: StatsOverview | null = null;
  loading = true;
  /** Statistiques non accessibles (permission) ou serveur indisponible. */
  statsError = '';

  readonly formatDuration = formatDuration;
  readonly relativeDate = relativeDate;

  private readonly avatarColors = [
    'linear-gradient(135deg, #1b2b5e, #c0392b)', 'linear-gradient(135deg, #c0392b, #c9a84c)',
    'linear-gradient(135deg, #c9a84c, #9f7f25)', 'linear-gradient(135deg, #1b2b5e, #2f7d78)',
    'linear-gradient(135deg, #171b2a, #777985)'
  ];

  constructor(private authService: AuthService, private statistics: StatisticsService) {
    const date = new Date().toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
    this.today = date.charAt(0).toUpperCase() + date.slice(1);
    const fullName = this.authService.getCurrentUser()?.fullName || '';
    this.firstName = fullName.trim().split(/\s+/)[0] || '';
  }

  ngOnInit(): void {
    this.statistics.getOverview().subscribe({
      next: (o) => {
        this.overview = o;
        this.loading = false;
      },
      error: (err: HttpErrorResponse) => {
        this.loading = false;
        this.statsError = err.status === 403
          ? 'Les statistiques de la plateforme sont réservées aux administrateurs.'
          : 'Les statistiques ne sont pas disponibles pour le moment.';
      }
    });
  }

  get kpis(): StatsKpis | null {
    return this.overview?.kpis || null;
  }

  /** Cours publiés les plus suivis (5 au plus). */
  get topCourses(): StatsCourseRow[] {
    return (this.overview?.courses || [])
      .filter((c) => c.status === 'PUBLISHED' && c.learners > 0)
      .sort((a, b) => b.learners - a.learners || b.completionRate - a.completionRate)
      .slice(0, 5);
  }

  /** Apprenants qui ont gagné le plus de points (5 au plus). */
  get topLearners(): StatsUserRow[] {
    return (this.overview?.users || [])
      .filter((u) => u.points > 0)
      .sort((a, b) => b.points - a.points)
      .slice(0, 5);
  }

  /** Les 6 derniers événements de la plateforme (inscriptions, cours, avis…). */
  get recentEvents(): CalendarEvent[] {
    return [...(this.overview?.events || [])]
      .sort((a, b) => new Date(b.date).getTime() - new Date(a.date).getTime())
      .slice(0, 6);
  }

  initials(name: string): string {
    return (name || '?').trim().split(/\s+/).slice(0, 2).map((w) => w.charAt(0).toUpperCase()).join('');
  }

  avatarBg(id: number): string {
    return this.avatarColors[Math.abs(id || 0) % this.avatarColors.length];
  }

  eventIcon(type: string): string {
    return ({
      USER_CREATED: 'fas fa-user-plus',
      COURSE_CREATED: 'fas fa-book',
      COURSE_SUBMITTED: 'fas fa-paper-plane',
      COURSE_PUBLISHED: 'fas fa-check-circle',
      COURSE_COMPLETED: 'fas fa-graduation-cap',
      REVIEW: 'fas fa-star'
    } as { [t: string]: string })[type] || 'fas fa-circle';
  }

  formatNumber(num: number | null | undefined): string {
    return (num || 0).toLocaleString('fr-FR');
  }

  percent(v: number | null | undefined): string {
    return v === null || v === undefined ? '—' : `${v} %`;
  }
}
