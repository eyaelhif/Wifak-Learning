import { Component, OnInit } from '@angular/core';
import { ActivatedRoute } from '@angular/router';

import {
  DayValue, POINT_TYPE_LABELS, PUBLICATION_LABELS, StatisticsService, UserStatistics,
  formatDuration, relativeDate
} from '../../../services/statistics.service';

type SeriesKey = 'logins' | 'courseAccess' | 'points';

/**
 * Statistiques détaillées d'un utilisateur (bouton « Statistiques » de la
 * liste des utilisateurs) : connexions, jours actifs, temps de formation,
 * progression cours par cours, quiz, avis, points et cours créés.
 */
@Component({
  selector: 'app-user-statistics',
  templateUrl: './user-statistics.component.html',
  styleUrls: ['../../tables/tables.component.scss', './user-statistics.component.scss']
})
export class UserStatisticsComponent implements OnInit {
  /** Pages des tableaux paginés (cours suivis, avis, cours créés). */
  coursePage = 1;
  reviewPage = 1;
  createdPage = 1;
  stats: UserStatistics | null = null;
  loading = false;
  error = '';

  series: SeriesKey = 'logins';
  readonly seriesTabs: { key: SeriesKey; label: string; unit: string }[] = [
    { key: 'logins', label: 'Connexions', unit: 'connexions' },
    { key: 'courseAccess', label: 'Cours consultés', unit: 'cours consultés' },
    { key: 'points', label: 'Points gagnés', unit: 'points' }
  ];

  readonly duration = formatDuration;
  readonly relative = relativeDate;
  readonly publicationLabels = PUBLICATION_LABELS;

  constructor(private route: ActivatedRoute, private statisticsService: StatisticsService) {}

  ngOnInit(): void {
    const id = Number(this.route.snapshot.paramMap.get('id'));
    this.load(id);
  }

  load(id: number): void {
    this.loading = true;
    this.error = '';
    this.statisticsService.getUserStatistics(id).subscribe({
      next: (stats) => {
        this.stats = stats;
        this.loading = false;
      },
      error: (err) => {
        this.error = err?.status === 404 ? 'Utilisateur introuvable.'
          : err?.status === 403 ? 'Vous n\'avez pas la permission de consulter ces statistiques.'
          : (err?.error?.message || 'Impossible de charger les statistiques.');
        this.loading = false;
      }
    });
  }

  get currentSeries(): DayValue[] {
    return this.stats?.daily?.[this.series] || [];
  }

  get currentUnit(): string {
    return this.seriesTabs.find((t) => t.key === this.series)?.unit || '';
  }

  get initials(): string {
    return (this.stats?.user.fullName || '?').split(/\s+/).filter(Boolean).slice(0, 2)
      .map((p) => p[0]).join('').toUpperCase();
  }

  get maxCourseTime(): number {
    return Math.max(1, ...(this.stats?.courses || []).map((c) => c.timeSpentSeconds));
  }

  /** Répartition des points par type, du plus important au plus faible. */
  get pointsByType(): { label: string; value: number }[] {
    const entries = Object.entries(this.stats?.pointsByType || {});
    return entries
      .map(([type, value]) => ({ label: POINT_TYPE_LABELS[type] || type, value }))
      .sort((a, b) => b.value - a.value);
  }

  get maxPointsType(): number {
    return Math.max(1, ...this.pointsByType.map((p) => p.value));
  }

  stars(rating?: number | null): string {
    const r = Math.max(0, Math.min(5, Math.round(rating || 0)));
    return '★'.repeat(r) + '☆'.repeat(5 - r);
  }

  formatNumber(value: number | null | undefined): string {
    return (value || 0).toLocaleString('fr-FR');
  }

  formatDate(value?: string | null, withTime = false): string {
    if (!value) {
      return '—';
    }
    return new Date(value).toLocaleDateString('fr-FR', withTime
      ? { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }
      : { day: 'numeric', month: 'short', year: 'numeric' });
  }
}
